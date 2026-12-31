"""One turn of a conversation.

The client sends a new message, or its answer to a confirmation, and nothing else. The history, the
pending actions and their arguments all come from the store, so a client can't invent any of them.
"""

import asyncio
from collections.abc import AsyncIterator
from contextlib import aclosing
from typing import Any

from pydantic_ai import (
    Agent,
    AgentRunResult,
    DeferredToolRequests,
    DeferredToolResults,
    ModelMessage,
    ModelMessagesTypeAdapter,
    ToolDenied,
)
from pydantic_ai.messages import ModelRequest, UserPromptPart
from pydantic_ai.models import Model
from pydantic_ai.tools import DeferredToolApprovalResult
from pydantic_ai.ui.vercel_ai import VercelAIEventStream
from pydantic_ai.ui.vercel_ai.request_types import SubmitMessage
from pydantic_ai.ui.vercel_ai.response_types import BaseChunk, DataChunk

from .agent import LIMITS
from .errors import ApiError
from .logging import log
from .store import Document, Store, requests_adapter
from .tools import Deps

type CineAgent = Agent[Deps, str | DeferredToolRequests]

DECLINED = "The user declined. Nothing was changed."
MOVED_ON = "The user wrote something else instead of confirming. Nothing was changed."
LOST = (
    "The user confirmed, but the connection was lost and the result is unknown. "
    "Check my_bookings before saying anything about it."
)


def is_user_turn(message: ModelMessage) -> bool:
    return isinstance(message, ModelRequest) and any(
        isinstance(p, UserPromptPart) for p in message.parts
    )


def recent(messages: list[ModelMessage], turns: int) -> list[ModelMessage]:
    """The last turns, starting at a user's message so no tool result loses its call."""
    starts = [i for i, m in enumerate(messages) if is_user_turn(m)]
    return messages[starts[-turns] :] if len(starts) > turns else messages


def pending_of(conversation: Document) -> DeferredToolRequests | None:
    raw = conversation["pending"]
    return requests_adapter.validate_json(raw) if raw else None


def approval_cards(pending: DeferredToolRequests | None) -> list[dict[str, Any]]:
    if pending is None:
        return []
    return [
        {"tool_call_id": c.tool_call_id, **pending.metadata.get(c.tool_call_id, {})}
        for c in pending.approvals
    ]


def answer_pending(
    conversation: Document, approvals: dict[str, bool] | None
) -> tuple[DeferredToolResults | None, bool]:
    """What to tell the agent about its open confirmations, and whether something will run."""
    pending = pending_of(conversation)
    if pending is None:
        if approvals:
            raise ApiError(409, "nothing_to_confirm", "There is nothing left to confirm.")
        return None, False
    ids = {c.tool_call_id for c in pending.approvals}
    if approvals is not None and set(approvals) != ids:
        raise ApiError(409, "wrong_confirmation", "Answer the confirmation that is shown.")
    if conversation.get("pending_claimed"):
        return DeferredToolResults(approvals={i: ToolDenied(LOST) for i in ids}), False
    if approvals is None:
        return DeferredToolResults(approvals={i: ToolDenied(MOVED_ON) for i in ids}), False
    results: dict[str, bool | DeferredToolApprovalResult] = {
        i: True if yes else ToolDenied(DECLINED) for i, yes in approvals.items()
    }
    return DeferredToolResults(approvals=results), any(approvals.values())


async def run_turn(
    agent: CineAgent,
    model: Model,
    store: Store,
    deps: Deps,
    conversation: Document,
    message: str | None,
    results: DeferredToolResults | None,
) -> AsyncIterator[str]:
    """Run the agent and stream it in the AI SDK's protocol."""
    history = ModelMessagesTypeAdapter.validate_json(conversation["messages"])
    events = VercelAIEventStream[Deps, Any](
        SubmitMessage(id=conversation["_id"], messages=[]), sdk_version=7
    )

    async def native() -> AsyncIterator[Any]:
        # An error becomes one event for the client. Its details are only for the log.
        try:
            async with agent.run_stream_events(
                message,
                model=model,
                message_history=recent(history, store.settings.history_turns),
                deferred_tool_results=results,
                deps=deps,
                usage_limits=LIMITS,
            ) as stream:
                async for event in stream:
                    yield event
        except Exception as exc:
            log.exception("The agent failed")
            raise RuntimeError("CineAgent couldn't answer. Please try again.") from exc

    async def finished(result: AgentRunResult[Any]) -> AsyncIterator[BaseChunk]:
        pending = result.output if isinstance(result.output, DeferredToolRequests) else None
        await store.save(
            conversation, [*history, *result.new_messages()], pending, message is not None
        )
        usage = result.usage
        fields = {
            "requests": usage.requests,
            "tool_calls": usage.tool_calls,
            "input_tokens": usage.input_tokens,
            "output_tokens": usage.output_tokens,
            "waiting": pending is not None,
        }
        log.info("run", extra={"fields": fields})
        for card in approval_cards(pending):
            yield DataChunk(type="data-approval", id=card["tool_call_id"], data=card)

    try:
        async with aclosing(events.transform_stream(native(), on_complete=finished)) as chunks:  # type: ignore[type-var]
            async for text in events.encode_stream(chunks):
                yield text
    finally:
        await store.release(conversation)


class Runs:
    """Runs each turn in its own task, so it finishes and is saved if the client goes away.

    Otherwise a closed tab could lose the result of an action the user has just confirmed.
    """

    def __init__(self) -> None:
        self._tasks: set[asyncio.Task[None]] = set()

    def start(self, turn: AsyncIterator[str]) -> AsyncIterator[str]:
        queue: asyncio.Queue[str | None] = asyncio.Queue()

        async def work() -> None:
            try:
                async for text in turn:
                    queue.put_nowait(text)
            except Exception:
                log.exception("A turn failed")
            finally:
                queue.put_nowait(None)

        async def read() -> AsyncIterator[str]:
            while (text := await queue.get()) is not None:
                yield text

        task = asyncio.create_task(work())
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return read()

    async def finish(self) -> None:
        """Wait for the running turns before the service stops."""
        if self._tasks:
            await asyncio.wait(self._tasks, timeout=25)

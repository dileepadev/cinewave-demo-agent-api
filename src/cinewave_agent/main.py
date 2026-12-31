"""The app. Run it with `uvicorn cinewave_agent.main:create_app --factory --port 9000`."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Annotated, Any, Self

import httpx
from fastapi import Depends, FastAPI
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator
from pydantic_ai import ModelMessagesTypeAdapter
from pydantic_ai.models import Model
from pydantic_ai.ui.vercel_ai import VercelAIAdapter

from . import __version__
from .agent import agent, build_model
from .auth import Caller, TokenVerifier, unauthorized
from .chat import Runs, answer_pending, approval_cards, pending_of, run_turn
from .config import Settings, get_settings
from .errors import ApiError, install_error_handlers
from .logging import RequestLogMiddleware, log, setup_logging
from .store import Store
from .tools import Deps


class ChatRequest(BaseModel):
    """Either a new message, or an answer to every open confirmation."""

    model_config = ConfigDict(extra="forbid")

    conversation_id: Annotated[str, Field(max_length=64)] | None = None
    message: (
        Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
        | None
    ) = None
    approvals: Annotated[dict[str, bool], Field(min_length=1, max_length=12)] | None = None

    @model_validator(mode="after")
    def check_one(self) -> Self:
        if (self.message is None) == (self.approvals is None):
            raise ValueError("send either message or approvals")
        if self.approvals is not None and self.conversation_id is None:
            raise ValueError("approvals need a conversation_id")
        return self


class ConversationSummary(BaseModel):
    id: str
    title: str
    updated_at: datetime


class ApprovalCard(BaseModel):
    tool_call_id: str
    title: str = "Confirm this action"
    lines: list[str] = []


class ConversationDetail(ConversationSummary):
    # AI SDK `UIMessage`s
    messages: list[dict[str, Any]]
    approvals: list[ApprovalCard]


bearer = HTTPBearer(auto_error=False)


def create_app(
    settings: Settings | None = None,
    model: Model | None = None,
    core: httpx.AsyncClient | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    setup_logging()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        store = Store(settings)
        client = core or httpx.AsyncClient(base_url=settings.core_api_url, timeout=10)
        try:
            await store.prepare()
            app.state.store = store
            app.state.core = client
            app.state.runs = Runs()
            app.state.model = model or build_model(settings)
            app.state.verifier = TokenVerifier(client, settings.jwt_issuer, settings.jwt_audience)
            log.info("started", extra={"fields": {"models": settings.models}})
            yield
            await app.state.runs.finish()
        finally:
            await client.aclose()
            await store.client.close()

    app = FastAPI(
        title="CineWave Agent API",
        description="CineAgent finds movies and holds seats for the signed-in user, and asks "
        "before it changes anything.",
        version=__version__,
        contact={"name": "Dileepa Bandara", "url": "https://dileepa.dev"},
        license_info={
            "name": "MIT License",
            "url": "https://github.com/dileepadev/cinewave-demo-agent-api/blob/main/LICENSE",
        },
        lifespan=lifespan,
    )
    install_error_handlers(app)
    app.add_middleware(RequestLogMiddleware)

    async def get_caller(
        credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    ) -> Caller:
        if credentials is None:
            raise unauthorized()
        return await app.state.verifier.verify(credentials.credentials)

    signed_in = Depends(get_caller)

    @app.get("/health", tags=["Service"])
    async def health() -> dict[str, str]:
        return {"status": "ok", "version": __version__, "model": settings.models[0]}

    @app.post("/v1/chat", tags=["Chat"], response_class=StreamingResponse)
    async def chat(data: ChatRequest, caller: Caller = signed_in) -> StreamingResponse:
        """Streams the answer in the AI SDK's UI message protocol (version 7)."""
        store: Store = app.state.store
        title = (data.message or "")[:80]
        conversation = await store.begin(caller.owner, data.conversation_id, title)
        try:
            if data.message and conversation["turns"] >= settings.max_turns:
                raise ApiError(409, "conversation_full", "Start a new chat to continue.")
            results, will_act = answer_pending(conversation, data.approvals)
            await store.count_run(caller.owner, is_message=data.message is not None)
            if will_act:
                await store.claim_pending(conversation)
        except BaseException:
            if data.conversation_id is None:
                await store.delete(caller.owner, conversation["_id"])
            else:
                await store.release(conversation)
            raise
        stream = run_turn(
            agent,
            app.state.model,
            store,
            Deps(core=app.state.core, token=caller.token),
            conversation,
            data.message,
            results,
        )
        return StreamingResponse(
            app.state.runs.start(stream),
            media_type="text/event-stream",
            headers={
                "x-vercel-ai-ui-message-stream": "v1",
                "x-conversation-id": conversation["_id"],
                "Cache-Control": "no-store",
                "X-Accel-Buffering": "no",
            },
        )

    @app.get("/v1/conversations", tags=["Conversations"])
    async def conversations(caller: Caller = signed_in) -> list[ConversationSummary]:
        return [
            ConversationSummary(id=c["_id"], title=c["title"], updated_at=c["updated_at"])
            for c in await app.state.store.list(caller.owner)
        ]

    @app.delete("/v1/conversations", status_code=204, tags=["Conversations"])
    async def delete_conversations(caller: Caller = signed_in) -> None:
        """For someone who deletes their account."""
        await app.state.store.delete_all(caller.owner)

    @app.get("/v1/conversations/{conversation_id}", tags=["Conversations"])
    async def conversation(conversation_id: str, caller: Caller = signed_in) -> ConversationDetail:
        found = await app.state.store.get(caller.owner, conversation_id)
        messages = ModelMessagesTypeAdapter.validate_json(found["messages"])
        return ConversationDetail(
            id=found["_id"],
            title=found["title"],
            updated_at=found["updated_at"],
            messages=[
                m.model_dump(mode="json", by_alias=True, exclude_none=True)
                for m in VercelAIAdapter.dump_messages(messages, sdk_version=7)
            ],
            approvals=[ApprovalCard(**card) for card in approval_cards(pending_of(found))],
        )

    @app.delete("/v1/conversations/{conversation_id}", status_code=204, tags=["Conversations"])
    async def delete_conversation(conversation_id: str, caller: Caller = signed_in) -> None:
        await app.state.store.delete(caller.owner, conversation_id)

    return app

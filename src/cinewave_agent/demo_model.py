"""A stand-in for a language model, so CineWave runs without an API key.

It matches a few phrases and calls the same tools a real model would. The tools, the approvals and
the streaming are the real ones; only the understanding of language is missing.
"""

import json
import re
from collections.abc import AsyncIterator
from typing import Any

from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.models.function import AgentInfo, DeltaToolCall, FunctionModel

HELP = (
    "I'm CineAgent, running in **demo mode** without a language model, so I only know a few "
    "phrases:\n\n"
    "- What's showing?\n"
    "- Showtimes for Orbit Nine\n"
    "- Hold A1, A2 for Orbit Nine\n"
    "- My bookings\n"
    "- Cancel CW-XXXXXXXX"
)

type Call = tuple[str, dict[str, Any]]


def _turn(messages: list[ModelMessage]) -> tuple[str, list[tuple[str, Any]]]:
    """The user's last message, and every tool result since."""
    text, results = "", []
    for message in messages:
        if not isinstance(message, ModelRequest):
            continue
        for part in message.parts:
            if isinstance(part, UserPromptPart):
                text, results = str(part.content), []
            elif isinstance(part, ToolReturnPart):
                denied = part.outcome == "denied"
                results.append((part.tool_name, None if denied else part.content))
    return text, results


def _movie(text: str, movies: list[dict[str, Any]]) -> dict[str, Any] | None:
    return next((m for m in movies if m["title"].lower() in text.lower()), None)


def _booking(b: dict[str, Any]) -> str:
    return (
        f"- **{b['movie']}**, {b['starts']}, {b['hall']}, seats {', '.join(b['seats'])}: "
        f"{b['status']} ({b['reference']})"
    )


def decide(text: str, results: list[tuple[str, Any]]) -> str | Call:
    """The next tool to call, or the answer."""
    lower = text.lower()
    done = dict(results)
    last = results[-1] if results else ("", None)
    if results and last[1] is None:
        return "All right, I didn't change anything."
    if isinstance(last[1], dict) and "error" in last[1]:
        return f"That didn't work: {last[1]['error']}"

    if "hold_seats" in done:
        b = done["hold_seats"]
        return (
            f"Seats {', '.join(b['seats'])} for **{b['movie']}** are held for ten minutes. "
            f"[Pay {b['total']}]({b['checkout_link']}) to get your tickets."
        )
    if "cancel_booking" in done:
        return f"Booking {done['cancel_booking']['reference']} is cancelled."

    if reference := re.search(r"\bcw-\w{8}\b", lower):
        if "my_bookings" not in done:
            return "my_bookings", {}
        wanted = reference.group().upper()
        booking = next((b for b in done["my_bookings"] if b["reference"] == wanted), None)
        if booking is None:
            return f"You have no booking {wanted}."
        if "cancel" in lower:
            return "cancel_booking", {"booking_id": booking["booking_id"]}
        return _booking(booking)
    if re.search(r"\bmy (bookings?|tickets?)\b", lower):
        if "my_bookings" not in done:
            return "my_bookings", {}
        rows = [_booking(b) for b in done["my_bookings"]]
        return "\n".join(["Your bookings:", "", *rows]) if rows else "You have no bookings yet."

    seats = re.findall(r"\b[A-Z]\d{1,2}\b", text)
    if seats or re.search(r"\b(showtimes?|when|times?)\b", lower):
        if "list_movies" not in done:
            return "list_movies", {}
        movie = _movie(text, done["list_movies"])
        if movie is None:
            return "Which movie? " + ", ".join(m["title"] for m in done["list_movies"])
        if "find_showtimes" not in done:
            return "find_showtimes", {"movie_id": movie["id"]}
        shows = done["find_showtimes"]
        if not shows:
            return f"{movie['title']} has no showtimes at the moment."
        if seats:
            return "hold_seats", {"showtime_id": shows[0]["showtime_id"], "seats": seats}
        rows = [
            f"- {s['starts']}, {s['hall']}, {s['price_per_seat']}, {s['seats_left']} seats left"
            for s in shows[:6]
        ]
        return "\n".join([f"Next showtimes for **{movie['title']}**:", "", *rows])
    if re.search(r"\b(movies?|showing|films?|watch)\b", lower):
        if "list_movies" not in done:
            return "list_movies", {}
        rows = [
            f"- **{m['title']}**: {', '.join(m['genres'])}, {m['language']}, "
            f"{m['duration_minutes']} min"
            for m in done["list_movies"]
        ]
        return "\n".join(["Showing now:", "", *rows])
    return HELP


async def _stream(
    messages: list[ModelMessage], _: AgentInfo
) -> AsyncIterator[str | dict[int, DeltaToolCall]]:
    answer = decide(*_turn(messages))
    if isinstance(answer, str):
        for word in re.findall(r"\S+\s*", answer):
            yield word
        return
    name, args = answer
    calls = sum(isinstance(p, ToolCallPart) for m in messages for p in m.parts)
    call_id = f"demo_{len(messages)}_{calls}"
    yield {0: DeltaToolCall(name=name, json_args=json.dumps(args), tool_call_id=call_id)}


def demo_model() -> FunctionModel:
    return FunctionModel(stream_function=_stream, model_name="demo")

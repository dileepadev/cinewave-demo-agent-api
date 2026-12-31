"""What CineAgent can do. Everything goes through the core API with the user's own token.

No tool takes a user ID, and none can pay. Tools that change something stop and ask first: the
approval carries a summary made here from the core API's data, not from the model's words.
"""

from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Literal
from zoneinfo import ZoneInfo

import httpx
from pydantic_ai import ApprovalRequired, FunctionToolset, RunContext

COLOMBO = ZoneInfo("Asia/Colombo")

type Json = dict[str, Any]


@dataclass
class Deps:
    core: httpx.AsyncClient
    token: str


toolset = FunctionToolset[Deps]()


async def call(ctx: RunContext[Deps], method: str, path: str, **kwargs: Any) -> Any:
    """The core API's answer, or `{"error": ...}` for the model to explain."""
    try:
        response = await ctx.deps.core.request(
            method, path, headers={"Authorization": f"Bearer {ctx.deps.token}"}, **kwargs
        )
        body = response.json()
    except httpx.HTTPError, ValueError:
        return {"error": "CineWave can't be reached right now."}
    if response.is_error:
        return {"error": body.get("detail", "That didn't work.")}
    return body


def failed(body: Any) -> bool:
    return isinstance(body, dict) and "error" in body


def seat_list(seats: list[str]) -> str:
    return f"Seat{'s' if len(seats) > 1 else ''} {', '.join(seats)}"


def when(value: str) -> str:
    """ "2026-12-31T11:30:00Z" to "Thu 31 Dec, 17:00", the time at the cinema."""
    return f"{datetime.fromisoformat(value).astimezone(COLOMBO):%a %-d %b, %H:%M}"


def rupees(money: Json) -> str:
    return f"LKR {money['amount'] / 100:,.0f}"


def booking_view(b: Json) -> Json:
    return {
        "booking_id": b["id"],
        "reference": b["reference"],
        "status": b["status"],
        "movie": b["movie_title"],
        "starts": when(b["starts_at"]),
        "hall": b["hall_name"],
        "seats": b["seats"],
        "total": rupees(b["total"]),
        "can_cancel": b["can_cancel"],
    }


@toolset.tool
async def list_movies(
    ctx: RunContext[Deps], status: Literal["now_showing", "coming_soon"] = "now_showing"
) -> Any:
    """List the movies that are showing now or coming soon, with their IDs."""
    body = await call(ctx, "GET", "/v1/movies", params={"status": status})
    if failed(body):
        return body
    keep = ("id", "title", "genres", "language", "rating", "duration_minutes")
    return [{k: m[k] for k in keep} for m in body["items"]]


@toolset.tool
async def movie_details(ctx: RunContext[Deps], movie_id: str) -> Any:
    """Get one movie's description and release date."""
    body = await call(ctx, "GET", f"/v1/movies/{_segment(movie_id)}")
    return body if failed(body) else {k: v for k, v in body.items() if k != "poster_url"}


@toolset.tool
async def find_showtimes(
    ctx: RunContext[Deps], movie_id: str | None = None, day: date | None = None
) -> Any:
    """Find the next showtimes, for one movie or one day (YYYY-MM-DD) if given."""
    params = {"movie_id": movie_id, "date": day.isoformat() if day else None, "limit": 20}
    body = await call(
        ctx, "GET", "/v1/showtimes", params={k: v for k, v in params.items() if v is not None}
    )
    if failed(body):
        return body
    return [
        {
            "showtime_id": s["id"],
            "movie": s["movie_title"],
            "starts": when(s["starts_at"]),
            "hall": s["hall_name"],
            "price_per_seat": rupees(s["price"]),
            "seats_left": s["seats_available"],
        }
        for s in body["items"]
    ]


@toolset.tool
async def seat_map(ctx: RunContext[Deps], showtime_id: str) -> Any:
    """List the free seats of a showtime, row by row. Row A is the closest to the screen."""
    body = await call(ctx, "GET", f"/v1/showtimes/{_segment(showtime_id)}/seats")
    if failed(body):
        return body
    free = {
        row["label"]: [s["id"] for s in row["seats"] if s["state"] == "available"]
        for row in body["rows"]
    }
    accessible = [s["id"] for r in body["rows"] for s in r["seats"] if s["accessible"]]
    return {"free_seats": free, "accessible_seats": accessible}


@toolset.tool
async def my_bookings(ctx: RunContext[Deps]) -> Any:
    """List the user's own bookings, newest first."""
    body = await call(ctx, "GET", "/v1/bookings", params={"limit": 20})
    return body if failed(body) else [booking_view(b) for b in body["items"]]


@toolset.tool
async def checkout_link(ctx: RunContext[Deps], booking_id: str) -> Any:
    """Get the page where the user pays for a held booking. Only the user can pay."""
    body = await call(ctx, "GET", f"/v1/bookings/{_segment(booking_id)}")
    if failed(body):
        return body
    if body["status"] != "held":
        return {"error": f"This booking is {body['status']}, so there is nothing to pay."}
    return {"link": f"/checkout/{body['id']}", "total": rupees(body["total"])}


@toolset.tool
async def hold_seats(ctx: RunContext[Deps], showtime_id: str, seats: list[str]) -> Any:
    """Hold seats for ten minutes, so the user can pay. The user is asked to confirm first."""
    if not ctx.tool_call_approved:
        body = await call(ctx, "GET", f"/v1/showtimes/{_segment(showtime_id)}/seats")
        if failed(body):
            return body
        free = {s["id"] for r in body["rows"] for s in r["seats"] if s["state"] == "available"}
        if unavailable := [s for s in seats if s not in free]:
            return {
                "error": f"Not available: {', '.join(unavailable)}.",
                "hint": "Suggest free seats from seat_map.",
            }
        if not seats or len(set(seats)) != len(seats):
            return {"error": "Choose at least one seat, and each seat once."}
        show = body["showtime"]
        total = {"amount": show["price"]["amount"] * len(seats)}
        raise ApprovalRequired(
            metadata={
                "title": f"Hold {len(seats)} seat{'s' if len(seats) > 1 else ''}",
                "lines": [
                    show["movie_title"],
                    f"{when(show['starts_at'])}, {show['hall_name']}",
                    seat_list(seats),
                    f"{rupees(total)}, to pay within 10 minutes",
                ],
            }
        )
    body = await call(
        ctx, "POST", "/v1/bookings", json={"showtime_id": showtime_id, "seats": seats}
    )
    if failed(body):
        return body
    return {**booking_view(body), "checkout_link": f"/checkout/{body['id']}"}


@toolset.tool
async def cancel_booking(ctx: RunContext[Deps], booking_id: str) -> Any:
    """Cancel one of the user's bookings. The user is asked to confirm first."""
    path = f"/v1/bookings/{_segment(booking_id)}"
    if not ctx.tool_call_approved:
        body = await call(ctx, "GET", path)
        if failed(body):
            return body
        if not body["can_cancel"]:
            return {"error": f"This booking is {body['status']} and can't be cancelled any more."}
        raise ApprovalRequired(
            metadata={
                "title": f"Cancel booking {body['reference']}",
                "lines": [
                    body["movie_title"],
                    f"{when(body['starts_at'])}, {body['hall_name']}",
                    seat_list(body["seats"]),
                    f"{rupees(body['total'])} will be refunded"
                    if body["status"] == "confirmed"
                    else "Not paid yet",
                ],
            }
        )
    body = await call(ctx, "POST", f"{path}/cancel")
    return body if failed(body) else booking_view(body)


def _segment(value: str) -> str:
    """The model writes the IDs, so one must not be able to become another path."""
    return value if value.isalnum() else "invalid"

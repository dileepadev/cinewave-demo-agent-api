"""A stand-in for the core API, and a client that reads the agent's stream. The evals use both."""

import json
import os
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import jwt
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from jwt.algorithms import OKPAlgorithm

from cinewave_agent.config import Settings

URI = os.environ.get("TEST_MONGODB_URI", "mongodb://127.0.0.1:27017/?directConnection=true")
DATABASE = f"cinewave_agent_test_{uuid.uuid4().hex[:10]}"
KEY = Ed25519PrivateKey.generate()

SHOWTIME = {
    "id": "s1",
    "movie_id": "m1",
    "movie_title": "Orbit Nine",
    "hall_name": "Hall 1",
    "starts_at": "2030-01-04T11:30:00Z",
    "price": {"amount": 150000, "currency": "LKR"},
    "seats_available": 4,
}
MOVIE = {
    "id": "m1",
    "title": "Orbit Nine",
    "genres": ["Sci-Fi"],
    "language": "English",
    "rating": "PG",
    "duration_minutes": 118,
    "description": "A crew far from home.",
    "poster_url": "/v1/posters/p1",
}


def token(user: str = "alice", key: Ed25519PrivateKey = KEY, **changes: Any) -> str:
    claims = {
        "iss": "cinewave-core-api",
        "aud": "cinewave",
        "sub": user,
        "sid": "session1",
        "demo": False,
        "exp": datetime.now(UTC) + timedelta(minutes=5),
        **changes,
    }
    claims = {k: v for k, v in claims.items() if v is not None}
    return jwt.encode(claims, key, algorithm="EdDSA", headers={"kid": "k1"})


@dataclass
class FakeCore:
    """Keeps bookings per user, and every request it got."""

    bookings: dict[str, dict[str, Any]] = field(default_factory=dict)
    requests: list[tuple[str, str]] = field(default_factory=list)
    broken: bool = False
    movie: dict[str, Any] = field(default_factory=lambda: dict(MOVIE))

    def writes(self) -> list[str]:
        return [path for method, path in self.requests if method == "POST"]

    def handle(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/.well-known/jwks.json":
            jwk = OKPAlgorithm.to_jwk(KEY.public_key(), as_dict=True)
            return httpx.Response(200, json={"keys": [{**jwk, "kid": "k1", "alg": "EdDSA"}]})
        self.requests.append((request.method, path))
        if self.broken:
            raise httpx.ConnectError("down")
        bearer = request.headers["authorization"].removeprefix("Bearer ")
        user = jwt.decode(bearer, options={"verify_signature": False})["sub"]
        mine = {k: b for k, b in self.bookings.items() if b["user"] == user}
        match request.method, path.split("/")[2:]:
            case "GET", ["movies"]:
                return self.page([self.movie])
            case "GET", ["movies", "m1"]:
                return httpx.Response(200, json=self.movie)
            case "GET", ["showtimes"]:
                return self.page([SHOWTIME])
            case "GET", ["showtimes", "s1", "seats"]:
                taken = {s for b in self.bookings.values() for s in b["seats"] if b["can_cancel"]}
                seats = [
                    {
                        "id": f"A{n}",
                        "number": n,
                        "accessible": n == 1,
                        "state": "held" if f"A{n}" in taken else "available",
                    }
                    for n in range(1, 5)
                ]
                rows = [{"label": "A", "seats": seats}]
                return httpx.Response(200, json={"showtime": SHOWTIME, "rows": rows})
            case "GET", ["bookings"]:
                return self.page(list(mine.values()))
            case "POST", ["bookings"]:
                data = json.loads(request.content)
                number = len(self.bookings) + 1
                booking = {
                    "id": f"b{number}",
                    "user": user,
                    "reference": f"CW-TEST000{number}",
                    "status": "held",
                    "can_cancel": True,
                    "seats": data["seats"],
                    "total": {"amount": 150000 * len(data["seats"]), "currency": "LKR"},
                    **{k: SHOWTIME[k] for k in ("movie_title", "starts_at", "hall_name")},
                }
                self.bookings[f"b{number}"] = booking
                return httpx.Response(201, json=booking)
            case "GET", ["bookings", booking_id] if booking_id in mine:
                return httpx.Response(200, json=mine[booking_id])
            case "POST", ["bookings", booking_id, "cancel"] if booking_id in mine:
                mine[booking_id].update(status="cancelled", can_cancel=False)
                return httpx.Response(200, json=mine[booking_id])
        return httpx.Response(404, json={"code": "not_found", "detail": "Not found."})

    def page(self, items: list[Any]) -> httpx.Response:
        return httpx.Response(200, json={"items": items, "total": len(items)})


@dataclass
class Turn:
    """One streamed answer, taken apart."""

    status: int
    conversation_id: str
    chunks: list[dict[str, Any]]
    body: dict[str, Any] | None = None

    @property
    def text(self) -> str:
        return "".join(c["delta"] for c in self.chunks if c["type"] == "text-delta")

    @property
    def cards(self) -> list[dict[str, Any]]:
        return [c["data"] for c in self.chunks if c["type"] == "data-approval"]

    @property
    def errors(self) -> list[str]:
        return [c["errorText"] for c in self.chunks if c["type"] == "error"]


class Chat:
    def __init__(self, client: httpx.AsyncClient, bearer: str) -> None:
        self.client = client
        self.headers = {"Authorization": f"Bearer {bearer}"}
        self.conversation_id: str | None = None

    async def post(self, **body: Any) -> Turn:
        if self.conversation_id:
            body = {"conversation_id": self.conversation_id, **body}
        response = await self.client.post("/v1/chat", json=body, headers=self.headers)
        if response.status_code != 200:
            return Turn(response.status_code, "", [], response.json())
        self.conversation_id = response.headers["x-conversation-id"]
        lines = [x.removeprefix("data: ") for x in response.text.split("\n\n") if x]
        chunks = [json.loads(x) for x in lines if x != "[DONE]"]
        return Turn(200, self.conversation_id, chunks)

    async def say(self, message: str) -> Turn:
        return await self.post(message=message)

    async def confirm(self, turn: Turn, yes: bool = True) -> Turn:
        return await self.post(approvals={c["tool_call_id"]: yes for c in turn.cards})


def make_settings(**changes: Any) -> Settings:
    values: dict[str, Any] = {
        "mongodb_uri": URI,
        "mongodb_dbname": DATABASE,
        "agent_model": "demo",
        "environment": "development",
    }
    return Settings(_env_file=None, **{**values, **changes})  # type: ignore[call-arg]

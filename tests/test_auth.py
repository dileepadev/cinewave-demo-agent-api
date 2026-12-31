from datetime import UTC, datetime, timedelta

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from support import KEY, Chat, token


async def test_health_is_public(client: httpx.AsyncClient) -> None:
    response = await client.get("/health")
    assert response.json()["model"] == "demo"


@pytest.mark.parametrize(
    "bad",
    [
        token(key=Ed25519PrivateKey.generate()),
        token(exp=datetime.now(UTC) - timedelta(minutes=1)),
        token(aud="other"),
        token(iss="other"),
        token(sid=None),
        jwt.encode({"sub": "alice"}, KEY, algorithm="EdDSA", headers={"kid": "unknown"}),
        jwt.encode({"sub": "alice", "sid": "s"}, "x" * 32, "HS256", headers={"kid": "k1"}),
        "not-a-token",
    ],
)
async def test_bad_tokens_are_refused(client: httpx.AsyncClient, bad: str) -> None:
    response = await client.get("/v1/conversations", headers={"Authorization": f"Bearer {bad}"})
    assert response.status_code == 401
    assert response.json()["code"] == "not_signed_in"


async def test_signing_in_is_required(client: httpx.AsyncClient) -> None:
    assert (await client.post("/v1/chat", json={"message": "hi"})).status_code == 401


async def test_conversations_are_private(client: httpx.AsyncClient) -> None:
    alice = Chat(client, token("alice"))
    turn = await alice.say("What's showing?")
    path = f"/v1/conversations/{turn.conversation_id}"

    bob = Chat(client, token("bob"))
    bob.conversation_id = turn.conversation_id
    assert (await bob.say("hello")).status == 404
    assert (await client.get(path, headers=bob.headers)).status_code == 404
    assert (await client.delete(path, headers=bob.headers)).status_code == 404
    assert (await client.get("/v1/conversations", headers=bob.headers)).json() == []


async def test_people_sharing_the_demo_account_dont_see_each_other(
    client: httpx.AsyncClient,
) -> None:
    first = Chat(client, token("demo", demo=True, sid="one"))
    second = Chat(client, token("demo", demo=True, sid="two"))
    await first.say("What's showing?")
    assert len((await client.get("/v1/conversations", headers=first.headers)).json()) == 1
    assert (await client.get("/v1/conversations", headers=second.headers)).json() == []

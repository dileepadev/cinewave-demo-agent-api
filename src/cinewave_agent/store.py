"""Conversations and usage counters, in this service's own MongoDB database."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from pydantic import TypeAdapter
from pydantic_ai import DeferredToolRequests, ModelMessage, ModelMessagesTypeAdapter
from pymongo import AsyncMongoClient, IndexModel, ReturnDocument
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import DuplicateKeyError

from .config import Settings
from .errors import ApiError

type Document = dict[str, Any]

requests_adapter = TypeAdapter(DeferredToolRequests)
# If a run dies without letting go of its conversation, the next one can start after this.
LOCK = timedelta(minutes=3)


def now() -> datetime:
    return datetime.now(UTC)


def not_found() -> ApiError:
    return ApiError(404, "not_found", "Conversation not found.")


class Store:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.client: AsyncMongoClient[Document] = AsyncMongoClient(
            settings.mongodb_uri.get_secret_value(), tz_aware=True, serverSelectionTimeoutMS=5000
        )
        self.db: AsyncDatabase[Document] = self.client[settings.mongodb_dbname]

    async def prepare(self) -> None:
        await self.db.conversations.create_indexes(
            [
                IndexModel([("owner", 1), ("updated_at", -1)]),
                IndexModel("expires_at", expireAfterSeconds=0),
            ]
        )
        await self.db.usage.create_indexes([IndexModel("expires_at", expireAfterSeconds=0)])

    # Conversations. `owner` is part of every query, so nobody can reach someone else's.

    async def begin(self, owner: str, conversation_id: str | None, title: str) -> Document:
        """Open a conversation for one run. A second run at the same time is refused."""
        current = now()
        locked = {"locked_until": current + LOCK, "updated_at": current}
        if conversation_id is None:
            conversation: Document = {
                "_id": uuid.uuid4().hex,
                "owner": owner,
                "title": title,
                "messages": "[]",
                "pending": None,
                "turns": 0,
                "expires_at": current + timedelta(days=self.settings.conversation_days),
                **locked,
            }
            await self.db.conversations.insert_one(conversation)
            return conversation
        conversation_or_none = await self.db.conversations.find_one_and_update(
            {"_id": conversation_id, "owner": owner, "locked_until": {"$lte": current}},
            {"$set": locked},
            return_document=ReturnDocument.AFTER,
        )
        if conversation_or_none is None:
            await self.get(owner, conversation_id)
            raise ApiError(409, "busy", "CineAgent is still answering in this conversation.")
        return conversation_or_none

    async def release(self, conversation: Document) -> None:
        """Let go after a run, whether or not it saved."""
        await self.db.conversations.update_one(
            {"_id": conversation["_id"], "locked_until": conversation["locked_until"]},
            {"$set": {"locked_until": now()}},
        )

    async def claim_pending(self, conversation: Document) -> None:
        """Written before an approved action runs, so it can never run twice."""
        await self.db.conversations.update_one(
            {"_id": conversation["_id"]}, {"$set": {"pending_claimed": True}}
        )

    async def save(
        self,
        conversation: Document,
        messages: list[ModelMessage],
        pending: DeferredToolRequests | None,
        new_turn: bool,
    ) -> None:
        current = now()
        await self.db.conversations.update_one(
            {"_id": conversation["_id"], "locked_until": conversation["locked_until"]},
            {
                "$set": {
                    "messages": ModelMessagesTypeAdapter.dump_json(messages).decode(),
                    "pending": requests_adapter.dump_json(pending).decode() if pending else None,
                    "pending_claimed": False,
                    "updated_at": current,
                    "expires_at": current + timedelta(days=self.settings.conversation_days),
                },
                "$inc": {"turns": 1 if new_turn else 0},
            },
        )

    async def get(self, owner: str, conversation_id: str) -> Document:
        conversation = await self.db.conversations.find_one(
            {"_id": conversation_id, "owner": owner}
        )
        if conversation is None:
            raise not_found()
        return conversation

    async def list(self, owner: str) -> list[Document]:
        cursor = self.db.conversations.find(
            {"owner": owner, "messages": {"$ne": "[]"}}, {"title": 1, "updated_at": 1}
        )
        return await cursor.sort("updated_at", -1).limit(50).to_list()

    async def delete(self, owner: str, conversation_id: str) -> None:
        result = await self.db.conversations.delete_one({"_id": conversation_id, "owner": owner})
        if not result.deleted_count:
            raise not_found()

    async def delete_all(self, owner: str) -> None:
        await self.db.conversations.delete_many({"owner": owner})

    # Usage

    async def _count(self, key: str, seconds: int, limit: int, code: str, message: str) -> None:
        current = now()
        window = int(current.timestamp()) // seconds
        update = {
            "$inc": {"count": 1},
            "$setOnInsert": {"expires_at": current + timedelta(seconds=seconds)},
        }
        for attempt in range(2):
            try:
                row = await self.db.usage.find_one_and_update(
                    {"_id": f"{key}:{window}"},
                    update,
                    upsert=True,
                    return_document=ReturnDocument.AFTER,
                )
                break
            except DuplicateKeyError:  # Two first requests of a window at once
                if attempt:
                    raise
        if row and row["count"] > limit:  # pyright: ignore[reportPossiblyUnboundVariable]
            retry = seconds - int(current.timestamp()) % seconds
            raise ApiError(429, code, message, headers={"Retry-After": str(retry)})

    async def count_run(self, owner: str, is_message: bool) -> None:
        s = self.settings
        if is_message:
            limited = "You've sent a lot of messages. Take a break and try again later."
            hourly, daily = f"hour:{owner}", f"day:{owner}"
            await self._count(hourly, 3600, s.messages_per_hour, "too_many_messages", limited)
            await self._count(daily, 86400, s.messages_per_day, "too_many_messages", limited)
        everyone = "CineAgent has reached today's limit for the free demo. Come back tomorrow."
        await self._count("everyone", 86400, s.runs_per_day, "daily_limit", everyone)

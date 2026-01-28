from pydantic import BaseModel
from typing import List


class ChatMessage(BaseModel):
    role: str
    content: str


class ChatHistory(BaseModel):
    messages: List[ChatMessage]
    agent_id: str
    thread_id: str


class UserChatRequest(BaseModel):
    user_message: str
    agent_id: str | None = None
    thread_id: str | None = None

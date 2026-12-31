"""The agent runs for real, against MongoDB and an in-memory stand-in for the core API."""

from collections.abc import AsyncIterator

import httpx
import pytest
from fastapi import FastAPI
from pydantic_ai.models import Model

from cinewave_agent.config import Settings
from cinewave_agent.main import create_app
from support import DATABASE, Chat, FakeCore, make_settings, token


@pytest.fixture
def core() -> FakeCore:
    return FakeCore()


@pytest.fixture
def settings() -> Settings:
    return make_settings()


@pytest.fixture
def model() -> Model | None:
    """Tests replace this to script a misbehaving model. None is the demo model."""
    return None


@pytest.fixture
async def app(settings: Settings, core: FakeCore, model: Model | None) -> AsyncIterator[FastAPI]:
    client = httpx.AsyncClient(transport=httpx.MockTransport(core.handle), base_url="http://core")
    app = create_app(settings, model=model, core=client)
    async with app.router.lifespan_context(app):
        yield app
        await app.state.store.client.drop_database(DATABASE)


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


@pytest.fixture
def chat(client: httpx.AsyncClient) -> Chat:
    return Chat(client, token())

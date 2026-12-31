"""Settings, read from the environment and an optional .env file."""

import os
from functools import lru_cache
from typing import Literal, Self

from dotenv import load_dotenv
from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_MODEL = "google:gemini-3.8-flash"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", env_ignore_empty=True)

    environment: Literal["development", "production"] = "development"
    agent_model: str = ""
    agent_fallback_models: str = ""

    core_api_url: str = "http://localhost:8000"
    jwt_issuer: str = "cinewave-core-api"
    jwt_audience: str = "cinewave"

    mongodb_uri: SecretStr = SecretStr("mongodb://127.0.0.1:27017/?directConnection=true")
    mongodb_dbname: str = "cinewave_agent"

    messages_per_hour: int = 20
    messages_per_day: int = 100
    runs_per_day: int = 500
    conversation_days: int = 7
    max_turns: int = 40
    # Older turns stay in the conversation, but the model no longer reads them.
    history_turns: int = 10

    @property
    def models(self) -> list[str]:
        first = self.agent_model or (DEFAULT_MODEL if os.environ.get("GOOGLE_API_KEY") else "demo")
        return [first, *(m.strip() for m in self.agent_fallback_models.split(",") if m.strip())]

    @model_validator(mode="after")
    def check_model(self) -> Self:
        if self.environment == "production" and "demo" in self.models:
            raise ValueError("Set AGENT_MODEL and its API key in production")
        return self


@lru_cache
def get_settings() -> Settings:
    # The model providers read their keys from the environment itself.
    load_dotenv()
    return Settings()

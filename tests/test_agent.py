import pytest
from pydantic import ValidationError
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    TextPart,
    UserPromptPart,
)
from pydantic_ai.models.fallback import FallbackModel

from cinewave_agent.agent import build_model
from cinewave_agent.chat import recent
from support import make_settings


def test_production_needs_a_real_model() -> None:
    with pytest.raises(ValidationError, match="AGENT_MODEL"):
        make_settings(environment="production")


def test_the_model_is_one_setting(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    assert make_settings(agent_model="").models == ["demo"]
    monkeypatch.setenv("GOOGLE_API_KEY", "test")
    monkeypatch.setenv("GROQ_API_KEY", "test")
    monkeypatch.setenv("OPENROUTER_API_KEY", "test")
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://localhost:11434/v1")
    settings = make_settings(
        agent_model="",
        agent_fallback_models="groq:openai/gpt-oss-120b, openrouter:a/b:free, ollama:qwen3",
    )
    model = build_model(settings)
    assert isinstance(model, FallbackModel)
    assert [m.model_name for m in model.models] == [
        "gemini-3.8-flash",
        "openai/gpt-oss-120b",
        "a/b:free",
        "qwen3",
    ]


def test_only_recent_turns_are_sent() -> None:
    history: list[ModelMessage] = []
    for n in range(5):
        history += [
            ModelRequest([UserPromptPart(f"q{n}")]),
            ModelResponse([TextPart(f"a{n}")]),
        ]
    assert recent(history, 2) == history[-4:]
    assert recent(history, 9) == history

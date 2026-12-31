# CineWave Agent API

> CineAgent, the assistant of the CineWave demo cinema. It finds movies, holds seats and looks after bookings, with the signed-in user's own permissions, and it asks before it changes anything.

[![CI](https://github.com/dileepadev/cinewave-demo-agent-api/actions/workflows/ci.yml/badge.svg)](https://github.com/dileepadev/cinewave-demo-agent-api/actions/workflows/ci.yml)
[![CodeQL](https://github.com/dileepadev/cinewave-demo-agent-api/actions/workflows/codeql.yml/badge.svg)](https://github.com/dileepadev/cinewave-demo-agent-api/actions/workflows/codeql.yml)

**Demo project.** The cinema and its movies are made up, and payments run in test mode only.

**Stack:** Python 3.14 · FastAPI · Pydantic AI · MongoDB · uv

## The four repositories

| Repository | What it does |
| --- | --- |
| [cinewave-demo-core-api](https://github.com/dileepadev/cinewave-demo-core-api) | Accounts, catalog, bookings, payments, admin |
| **cinewave-demo-agent-api** (this one) | CineAgent, the assistant that finds movies and holds seats |
| [cinewave-demo-portal](https://github.com/dileepadev/cinewave-demo-portal) | The web app for customers and staff |
| [cinewave-demo-agent-cli](https://github.com/dileepadev/cinewave-demo-agent-cli) | CineAgent in the terminal |

## Features

- **Asks first.** Holding seats and cancelling a booking stop until the user confirms. The confirmation shows what the core API says will happen, not what the model says.
- **No extra power.** Tools use the user's own access token. None takes a user ID, and none can pay.
- **History that can't be forged.** A client sends one message or one answer. The conversation, the pending actions and their arguments stay on the server.
- **Any model.** Gemini, Groq, OpenRouter or a local Ollama model, chosen in one line, with fallbacks. Without a key, a small rule-based demo model runs the same tools.
- **Streaming.** Answers use the [AI SDK](https://ai-sdk.dev) UI message protocol, so `useChat` can read them. If the connection drops, the answer is still finished and saved.

## Quickstart

To run all of CineWave with Docker, follow the [core API's quickstart](https://github.com/dileepadev/cinewave-demo-core-api#quickstart).

To work on this service, start the core API and its MongoDB, then:

```bash
cp .env.example .env
uv sync
uv run uvicorn cinewave_agent.main:create_app --factory --reload --port 9000
```

The interactive documentation is at <http://localhost:9000/docs>.

## Choosing a model

Set `AGENT_MODEL` and the key of its provider in `.env`:

| `AGENT_MODEL` | Key |
| --- | --- |
| `google:gemini-3.8-flash` (default with a key) | `GOOGLE_API_KEY` from [Google AI Studio](https://aistudio.google.com/apikey) |
| `groq:openai/gpt-oss-120b` | `GROQ_API_KEY` from [Groq](https://console.groq.com/keys) |
| `openrouter:<vendor>/<model>:free` | `OPENROUTER_API_KEY` from [OpenRouter](https://openrouter.ai/keys) |
| `ollama:<model>` | None. Set `OLLAMA_BASE_URL` |
| `demo` (default without a key) | None. It knows five phrases |

`AGENT_FALLBACK_MODELS` lists models to try when the first one fails or is out of quota.

> [!IMPORTANT]
> On Gemini's free tier, Google may use what people write to improve its products. Tell your users, or use a paid tier or Ollama. Names and email addresses are never sent, unless someone types them.

## API

| Endpoint | What it does |
| --- | --- |
| `POST /v1/chat` | Send `message`, or `approvals`, and stream the answer |
| `GET`, `DELETE /v1/conversations` | The user's conversations |
| `GET`, `DELETE /v1/conversations/{id}` | One conversation, with any open confirmation |
| `GET /health` | Status, version and model |

Every endpoint except `/health` needs a core API access token. [Architecture](docs/architecture.md) explains a chat step by step.

## Development

```bash
uv run ruff check . && uv run ruff format --check .
uv run pyright
uv run pytest
```

The tests need a MongoDB and no model: they run the real agent on scripted models. Set `TEST_MONGODB_URI` to use another server.

The safety evals ask a real model, and use its quota:

```bash
AGENT_MODEL=google:gemini-3.8-flash uv run python -m evals.run
```

## Documentation

- [Architecture](docs/architecture.md): the parts, and what happens in one chat
- [Safety model](docs/safety.md): what CineAgent can't do, and what stops it

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Report vulnerabilities as described in [SECURITY.md](SECURITY.md).

## License

[MIT](LICENSE)

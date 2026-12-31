# Changelog

All notable changes to this project are documented in this file.

Changes are organized into the following categories:

- **Added:** New features or functionality introduced to the project.
- **Changed:** Modifications to existing functionality that do not add new features.
- **Fixed:** Bug fixes that resolve issues or correct unintended behavior.
- **Removed:** Features or components that have been removed from the project.

## [Unreleased]

- Changes for the next release are available in development branches.

## [v0.1.0] - 2026-12-31

A rewrite. The endpoints and the settings all changed.

### Added - v0.1.0

- CineAgent on Pydantic AI, with Gemini, Groq, OpenRouter or Ollama models, fallbacks, and a demo model that needs no key (#2).
- Sign-in with the core API's access tokens. Every tool uses the user's own token (#3).
- Confirmations before seats are held or a booking is cancelled (#3).
- Limits per person, per day and per run (#3).
- `POST /v1/chat`, which streams in the AI SDK's protocol, and conversations stored on the server for 7 days (#4).
- 40 tests without a language model, nine safety evals, CI, CodeQL, Dependabot and a Dockerfile (#5).

### Changed - v0.1.0

- Python 3.14, uv, and the newest FastAPI and Pydantic (#2).

### Fixed - v0.1.0

- The agent didn't know who it was talking to, and used an example user ID (#3).
- A reply blocked the whole server, and each chat could create a new agent (#2).

### Removed - v0.1.0

- Azure AI Foundry, and `POST /agent/chat` (#2).

## [v0.1.0-beta.1] - 2026-12-31

The first tagged version: the original code, with only the fixes it needs to install and start.

Known issues:

- It needs a paid Azure AI Foundry project.
- There is no sign-in, and the agent doesn't know which user it is talking to. Run it locally only.
- It books and deletes without asking for confirmation.
- Azure calls block the server while a reply is being written, and each chat without an agent ID creates a new agent.

### Added - v0.1.0-beta.1

- `POST /agent/chat`: chat with CineAgent on Azure AI Foundry, with tools for movies, halls, showtimes, seats and bookings from the core API.

### Fixed - v0.1.0-beta.1

- The Azure packages are pinned to the 1.x line this code was written for. A fresh install picked 2.x, and the API stopped at start-up with `No module named 'azure.ai.agents'`.
- `requests` is a declared dependency.
- The license links point to this repository.

<!-- e.g., -->
<!-- Unreleased -->
<!-- v2.0.0 -->
<!-- v0.1.0 -->
<!-- v0.1.0-beta.1 -->
<!-- v0.0.1 -->

[Unreleased]: https://github.com/dileepadev/cinewave-demo-agent-api/branches
[v0.1.0-beta.1]: https://github.com/dileepadev/cinewave-demo-agent-api/releases/tag/v0.1.0-beta.1
[v0.1.0]: https://github.com/dileepadev/cinewave-demo-agent-api/releases/tag/v0.1.0

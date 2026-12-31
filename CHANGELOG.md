# Changelog

All notable changes to this project are documented in this file.

Changes are organized into the following categories:

- **Added:** New features or functionality introduced to the project.
- **Changed:** Modifications to existing functionality that do not add new features.
- **Fixed:** Bug fixes that resolve issues or correct unintended behavior.
- **Removed:** Features or components that have been removed from the project.

## [Unreleased]

- Changes for the next release are available in development branches.

## [0.1.0-beta.1] - 2026-12-31

The first tagged version: the original code, with only the fixes it needs to install and start.

### Added

- `POST /agent/chat`: chat with CineAgent on Azure AI Foundry, with tools for movies, halls, showtimes, seats and bookings from the core API.

### Fixed

- The Azure packages are pinned to the 1.x line this code was written for. A fresh install picked 2.x, and the API stopped at start-up with `No module named 'azure.ai.agents'`.
- `requests` is a declared dependency.
- The license links point to this repository.

### Known issues

- It needs a paid Azure AI Foundry project.
- There is no sign-in, and the agent doesn't know which user it is talking to. Run it locally only.
- It books and deletes without asking for confirmation.
- Azure calls block the server while a reply is being written, and each chat without an agent ID creates a new agent.

<!-- e.g., -->
<!-- Unreleased -->
<!-- v2.0.0 -->
<!-- v1.1.0 -->
<!-- v1.0.0 -->
<!-- v0.0.1 -->

[Unreleased]: https://github.com/dileepadev/cinewave-demo-agent-api/branches
[0.1.0-beta.1]: https://github.com/dileepadev/cinewave-demo-agent-api/releases/tag/v0.1.0-beta.1

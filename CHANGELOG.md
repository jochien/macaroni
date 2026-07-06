# Changelog

All notable changes to Macaroni are documented here.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- **`scripts/setup.sh`** dev bootstrap — auto-selects a Python >= 3.10 interpreter
  (falling back with clear install hints), creates `.venv`, upgrades pip, and
  installs `-e ".[dev]"`. Fixes the confusing failure on machines where the
  default `python3` is 3.9 (e.g. macOS). `README.md`, `CONTRIBUTING.md`, and
  `AGENTS.md` now point at it.

## [0.3.0] - 2026-06-28

The "real brain + dedicated identity" release.

### Added
- **Dedicated-identity deployment** (`--direct`) — run macaroni as the agent's own
  Apple ID (e.g. `stormclaw`); the owner texts the agent's contact and every message
  is a command (no `@mention`), with replies arriving as normal incoming messages.
  The self-texting `@roni` (`--mention`) flow stays as a single-Mac fallback. New
  `docs/deployment.md`; architecture doc gains a module map + deployment diagrams.
- **Copilot sub-agent** for `roni serve`/`roni daemon` (`--agent copilot`): each
  `@roni` command runs as a headless **GitHub Copilot CLI** session. Model is
  selectable via `--model` and per-message `@roni /model <name> …`. `--with-tools`
  attaches macaroni's MCP server so the agent can read/send messages.
  Verified end-to-end over iMessage (GPT-5.4-mini round-trip).
- **Sub-agent skills** — a materialized `AGENTS.md` (`~/.macaroni/agent/`) gives
  Copilot sub-agents macaroni's conventions (Reminders list "To-Dos", SMS-short
  replies, safety rules), so a fresh agent knows how to tap Reminders/Calendar/
  Notes via `osascript`. Verified: `@roni show me my reminders` returned real
  To-Dos. Copilot tool-call display is stripped from replies.
- Repo-root `AGENTS.md` (start-here for agents) and a GitHub Issues backlog
  (label `roadmap`).

## [0.2.0] - 2026-06-28

The "suite + autonomy" release.

### Added
- **Suite-namespaced CLI** (`roni messages …`) and the **`roni`** command.
- **`roni perms`** — whitelist with tiered permissions (owner/trusted/limited/blocked)
  and capability sets. Read gate + per-command capability gate. ([docs/permissions.md](docs/permissions.md))
- **`roni serve`** — the dispatcher: keeps listening and runs a pluggable sub-agent
  per command (concurrent, ACL-aware, safe reply routing). ([docs/architecture.md](docs/architecture.md))
- **`roni daemon install|uninstall|status|restart`** — run the listener as a
  launchd background service (single OS-owned listener).
- **Single-instance lock** (`~/.macaroni/listen.lock`) + **`roni stop`** — prevents
  two listeners racing on shared state.
- **`roni setup`** — install doctor: checks permissions/path, self-test, prints or
  writes client config (Claude/OpenAI/VS Code).
- **MCP server** (`roni-mcp`) exposing `messages_*` tools; example configs in `examples/`.
- Docs: architecture (with Mermaid diagrams), control-loop, permissions, install.

### Changed
- Renamed the project from **macommander** to **🍝 Macaroni** (CLI `roni`).
- Listener now reads self-messages sent **from your phone** (`is_from_me=0` with
  your handle), with sent/received de-duplication.
- `@mention` mode works across **all chats** (incl. groups); only your mention
  lines are read.

### Fixed
- Privacy: scoped reads to the self-thread (no longer ingesting group chats).
- Group-chat `chat_id` carried on command events; reply-to-self routing.

## [0.1.0] - 2026-06-27

### Added
- Initial macOS Messages access: read (recent/thread/search/context) and send
  (1:1 + group), via a core library, a CLI, an MCP server, and the iMessage
  control loop.

[Unreleased]: https://github.com/jochien/macaroni/compare/v0.3.0...HEAD
[0.3.0]: https://github.com/jochien/macaroni/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/jochien/macaroni/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/jochien/macaroni/releases/tag/v0.1.0

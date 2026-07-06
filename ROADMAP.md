# Macaroni Roadmap 🍝

Our running list of what to build. The platform is the **bowl**; each app is a
**noodle**. Macaroni is the bridge from your Mac's apps to an agent; the MCP server is
the front door, with a CLI and an iMessage control loop alongside it. The first noodle
(Messages) plus all three surfaces shipped first. This doc is mostly for us — to
remember the plan.

Status: ✅ done · 🔜 next · 🧪 exploring · 💭 idea

> **Working on this?** Start at [AGENTS.md](AGENTS.md). The **actionable** version of
> the 🔜 items below is tracked as GitHub Issues — run `gh issue list` to pick one up.

---

## Shipped (v0.1)
- ✅ Messages core (read: recent/thread/search/context; send: 1:1 + group)
- ✅ MCP server (stdio, local) — `messages_*` tools
- ✅ `roni` CLI, suite-namespaced (`roni messages …`)
- ✅ iMessage control loop (`roni listen`) — mention mode `@roni`, self-thread + group
- ✅ Privacy model: read-only DB, self-only listening, group context on request,
  confirm-before-group-send
- ✅ Tests, packaging, docs, install guides (Claude / OpenAI / VS Code)
- ✅ `roni setup` doctor — checks permissions/path, self-test, prints/writes client config

---

## App modules (more noodles)
- 🔜 **Reminders** — `roni reminders add/list/complete` (via `osascript`; list
  "To-Dos", priority 1/5/9). First new noodle.
- 🔜 **Notes** — `roni notes new/append/search`
- 🔜 **Calendar** — `roni calendar today/add/next` (read-only first)
- 💭 **Contacts** — name → handle resolution (powers "text Mom" by name)
- 💭 **Mail** — `roni mail send/search` (Apple Mail via `osascript`)
- 💭 **Shortcuts** — run any Shortcut by name (`shortcuts run …`) for instant breadth
- 💭 **Files/Finder** — open, reveal, move, tag
- 💭 **Clipboard** — read/set `pbcopy`/`pbpaste`
- 💭 **Maps / Weather / Music** — lightweight read tools

## The bridge / control loop
- 🔜 Route loop commands to the **whole suite** (e.g. text "add milk to reminders")
- 🔜 First-class **draft → confirm → send** flow for third-party / group replies
- 🟡 **Autonomous mode (model-selectable)** — today the loop is *agent-attached*: it
  feeds `@roni` commands to whatever session runs it (e.g. Claude in VS Code). Add a
  mode where `roni listen` calls an LLM API itself per command and replies
  automatically, so you can drive it entirely from your phone. Architecture (one
  **dispatcher** + per-command **sub-agents**) is written up in
  [docs/architecture.md](docs/architecture.md):
  - ✅ **Dispatcher + sub-agent runner** — `roni serve` keeps listening and spawns
    a sub-agent per command (concurrent, ACL-aware, safe reply routing). Sub-agent
    is a pluggable `AgentRunner`: `SubprocessAgent` (your LLM CLI via `--agent-cmd`)
    or the built-in `EchoAgent`. Stops on `turn off imessage listening` / `stop`.
  - ✅ **Copilot sub-agent + model selection** — `--agent copilot` runs each command
    as a headless **GitHub Copilot CLI** session; `--model` sets the default and
    `@roni /model <name> …` picks per-message. Verified end-to-end over iMessage.
  - ✅ **`--with-tools`** — attaches macaroni's MCP server so the Copilot agent can
    read/send messages itself (experimental).
  - 🔜 per-session context window keyed by chat; `@roni /new` starts a fresh session
  - 🔜 daemon + copilot: PATH/auth in launchd (pass `MACARONI_COPILOT`); verify FDA
  - safety: same confirm-before-third-party-send rule applies to the autonomous agent
  - 🔜 ship a ready-made LLM sub-agent (so no external `--agent-cmd` is needed)
- ✅ **Single owner** — single-instance lock (`roni stop`) + **launchd daemon**
  (`roni daemon install|uninstall|status|restart`) so exactly one OS-owned listener
  runs. ([docs/architecture.md](docs/architecture.md))
- 🔜 **Scoped Full Disk Access for the daemon** — the launchd-spawned interpreter
  needs FDA to read `chat.db`. Granting FDA to a general Homebrew Python is **broad
  and fragile** (any script that interpreter runs gets full disk access; the path
  contains the version, so upgrades break it). Fix: ship a **code-signed launcher /
  app bundle** that holds FDA narrowly, and have `roni setup`/`roni daemon` use it.
- 🧪 Long-running daemon hardening (log rotation, health checks)
- ✅ **Whitelist + tiered permissions** — `roni perms` (owner/trusted/limited/blocked);
  read gate (only whitelisted senders) + capability gate (role on each command).
  See [docs/permissions.md](docs/permissions.md).
- 💭 Quiet hours; rate limiting; per-capability audit
- 💭 Attachments (images) in/out
- 💭 Richer events: thread context window, quoted-reply detection

## Agent UX & safety
- 🔜 **Audit log** of every send (who/what/when) under `~/.macaroni/`
- 🔜 Configurable confirmation policy (always-confirm vs. trusted actions)
- 💭 Redaction / privacy filters for sensitive content in tool output
- 💭 Dry-run mode for all send tools

## MCP polish
- 🔜 MCP **resources** (expose recent threads as readable resources)
- 🔜 MCP **prompts** (e.g. "catch me up", "reply for me")
- 💭 Tool annotations (read-only vs. destructive) for client UIs

## Packaging & distribution
- 🔜 Publish to **PyPI** (`pip install macaroni` / `pipx install macaroni`)
- 🔜 **Homebrew** formula (`brew install macaroni`)
- ✅ A `roni setup` doctor (checks permissions, prints/writes client config)
- 🔜 One-line installer wrapping venv + `roni setup --write`
- 💭 Signed app/menu-bar helper for non-technical users

## Quality
- 🔜 CI (GitHub Actions): lint + tests on macOS
- 🔜 Integration tests against a fixture `chat.db`
- 💭 Type checking (mypy/pyright) in CI

---

## Guiding principles
1. **Local-first & private** — runs on the user's Mac; least-privilege reads.
2. **One core, three surfaces** — MCP / CLI / loop all call the same module.
3. **Suite-consistent** — every app is `roni <app> <action>` + `<app>_<action>` MCP tools.
4. **Confirm before it affects other people.**

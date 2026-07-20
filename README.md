# 🍝 Macaroni

### Your Mac, at your command.

**Macaroni** is a bridge between your Mac's apps and any AI agent: a growing
**suite of macOS app tools** that an agent can use to act on your behalf. One bowl,
many noodles. Everything runs **locally** on your Mac.

One core, three surfaces. The front door is a local
[MCP](https://modelcontextprotocol.io) server: point Claude, ChatGPT, or VS Code at
it and your agent gains hands on your Mac. There's also a `roni` CLI and an
**iMessage control loop**, and that last surface unlocks the marquee setup: a small,
always-on Mac you text like a contact, with an AI on the other end acting on your Mac
from your phone.

Today it serves the first noodle: **Messages (iMessage)**. Reminders, Notes, and
Calendar are next.

> macOS only. Everything runs **locally** on your Mac, with no server to host and nothing
> exposed to the network.

> 🧑‍💻 **Resuming work (humans & agents)?** Open this repo, read [AGENTS.md](AGENTS.md),
> then run `gh issue list --label roadmap` to grab a task. Full plan in [ROADMAP.md](ROADMAP.md).

---

## Why "Macaroni"? 🍝

The name is a map of the product: the platform is the **bowl**, each Mac app is a
**noodle**, the elbow's bend is the **bridge** to your Mac, and **Roni**, a little
elbow‑macaroni at the helm, is the one taking your orders.

Where the name comes from:
- **Mac** is your *Mac*, and in Gaelic *Mac‑* means **"son of."**
- **‑aroni → Roni**: in Hebrew (רוֹנִי), **"my joy / my song,"** and as a verb the
  imperative **"rejoice!"**, fittingly a command.
- The dish traces through Italian *maccheroni* to Greek **makar‑** (**"blessed /
  happy"**): a happy little tool that takes your orders.

---

## Install

```bash
git clone https://github.com/jochien/macaroni
cd macaroni
scripts/setup.sh                       # Python >=3.10; builds .venv, installs dev+mcp
```

Prefer to install into your own environment? macaroni needs **Python >= 3.10**:

```bash
python3 -m pip install -e ".[mcp]"     # add ,dev for tests (use a 3.10+ python)
```

### Grant macOS permissions (one time)
- **Full Disk Access** → add your terminal app (or the AI client that launches the
  server). System Settings → Privacy & Security → Full Disk Access. Restart the app.
- **Automation → Messages** → granted on first send; allow when prompted.

### One-command checkup

```bash
roni setup            # checks permissions + path, prints client config
roni setup --write    # also writes the config into detected clients (backs up)
```

## Use it from the CLI

The suite namespaces each app under `roni <app> <action>`, so it grows cleanly:

```bash
roni messages recent 10
roni messages thread "+14255550123" 20
roni messages search "dinner"
roni messages send "you@icloud.com" "hello from the CLI"
# coming soon:  roni reminders add "milk"   ·   roni notes new "idea"
```

## Use it as an MCP server

Because Macaroni needs Full Disk Access (to read `chat.db`) and Automation permission
(to send), it has to run on your Mac anyway. So the MCP server uses **stdio
transport**: your AI client (Claude Desktop, ChatGPT, VS Code) launches `roni-mcp` as
a subprocess and talks to it over stdin/stdout. No hosting, no open ports, nothing
leaves your Mac.

Run directly to test:

```bash
roni-mcp        # stdio server; Ctrl-C to stop
```

> **Path caveat:** AI clients do **not** inherit your shell `PATH` or your virtualenv,
> so in a client config the bare `roni-mcp` below only works if it is globally on
> `PATH`. Otherwise use the absolute path (`echo "$PWD/.venv/bin/roni-mcp"`). The
> [install guide](docs/install.md) covers this.

### Claude Desktop
Add to `~/Library/Application Support/Claude/claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "macaroni": { "command": "roni-mcp" }
  }
}
```

### VS Code (GitHub Copilot)
Add to `.vscode/mcp.json` (or your user `mcp.json`):

```json
{
  "servers": {
    "macaroni": { "type": "stdio", "command": "roni-mcp" }
  }
}
```

### ChatGPT
Use the desktop app's MCP/connector support (where available) and point it at the
`roni-mcp` stdio command, same as above.

**Full step-by-step setup for Claude, OpenAI/ChatGPT, and VS Code + Copilot,
including the absolute-path gotcha, is in [docs/install.md](docs/install.md).**

### Tools exposed
`messages_recent`, `messages_thread`, `messages_search`, `messages_context`,
`messages_send`, `messages_send_chat`.

## The bridge: an iMessage control loop

Text an AI from your phone and have it act on your Mac. `roni serve` keeps listening,
runs a sub-agent per command, and replies automatically. There are two ways to run
it, depending on whether the agent has its own identity (full guide:
[docs/deployment.md](docs/deployment.md)):

### Marquee setup: a dedicated agent Mac (`--direct`)

A small always-on Mac with its own Apple ID (e.g. `stormclaw`) that you text like a
contact; its replies arrive as normal incoming messages.

```bash
roni perms set-owner "you@icloud.com"            # you are the commander (do this first)
roni serve --self "you@icloud.com" --direct \
  --agent copilot --model auto --with-tools      # each command runs a Copilot sub-agent
```

Then, from your phone, text the agent's contact: `what's on my calendar today?`

### Zero-setup: a single Mac (`--mention`)

No second machine. Macaroni runs on your Mac and you drive it by texting **yourself**
an `@roni` line; everything else you text yourself stays private.

```bash
roni serve --self "you@icloud.com" --mention "@roni" \
  --agent copilot --model auto --with-tools
```

| Model | How you talk to it | Replies | Setup |
|---|---|---|---|
| **Dedicated agent Mac** (`--direct`) | text the agent's **contact** (its own Apple ID, e.g. `stormclaw`) | genuinely incoming (left) | a Mac + Apple ID for the agent |
| **Single Mac** (`--mention`) | text **yourself** `@roni …` | self-messages | none |

- `@roni` works in **group chats** too; only *your* mention line is read, never other
  people's messages or surrounding context.
- Pick the model per message: `@roni /model gpt-5 what's due today?`. Stop the loop
  with `turn off imessage listening` or `@roni stop`.

### Drive the loop yourself

Prefer to wire your own agent? `roni listen` emits one JSON event per command and
exits, so a turn-based agent can act, reply, and re-arm (state is persisted so it
resumes where it left off):

```bash
roni listen --once --reset --json --self "you@icloud.com" --mention "@roni"
```

```json
{"event": "command", "text": "what's on my calendar", "source": "self", "chat_id": null, "group": false}
```

Each event carries `source`, `chat_id`, and `group` so an agent knows where it came
from and can reply privately (default) or, on explicit request, to the whole group.
See [docs/control-loop.md](docs/control-loop.md) for the full agent loop pattern.

## Privacy & safety model
- Reads are **read-only**; the Messages database is never modified.
- The control loop reads **only messages you send** (plus people you explicitly
  whitelist). See [docs/permissions.md](docs/permissions.md) for tiered access.
- Group context is read **only on explicit request** (`messages_context`).
- Posting to a group (`messages_send_chat`) messages other people, so agents must
  **confirm the exact text with you first**.

By default only you can command the agent; everyone else is blocked. Whitelist
specific people with a capability tier (`owner` / `trusted` / `limited` / `blocked`):

```bash
roni perms set-owner "you@icloud.com"          # full access (do this first)
roni perms allow "+14255550123" trusted        # whitelist a person + tier
roni perms list                                 # show roles + whitelist
```

Full model in [docs/permissions.md](docs/permissions.md).

## Roadmap: more noodles
The platform is the **bowl**; each app is a **noodle**. Next up: **Reminders**, then
**Notes**, **Calendar**, and **Contacts** (name → handle). The full plan lives in
[ROADMAP.md](ROADMAP.md), and the **dispatcher + sub-agents** design for autonomous
mode is in [docs/architecture.md](docs/architecture.md).

## Run it always-on (launchd)

```bash
roni daemon install --self you@icloud.com --mention "@roni"   # single-Mac listener
# or, dedicated agent Mac:  roni daemon install --self owner@icloud.com --direct
roni daemon status
roni daemon uninstall
```

## Project
- [CHANGELOG.md](CHANGELOG.md): versioned release notes (SemVer).
- [CONTRIBUTING.md](CONTRIBUTING.md): branch → PR → release workflow.

## Feedback
This is early and experimental, and feedback is very welcome. Open an
[issue](https://github.com/jochien/macaroni/issues) with bugs, ideas, or how you'd
like to use it. PRs welcome too (see [CONTRIBUTING.md](CONTRIBUTING.md)).

```
roni reminders add "milk"     # 🔜 next noodle
roni notes new "idea"          # 🔜
roni calendar today           # 🔜
```

## License
MIT. See [LICENSE](LICENSE).


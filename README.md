# macommander

**Pipe your Mac to an AI agent.** macommander exposes macOS apps to AI assistants
through a local [MCP](https://modelcontextprotocol.io) server, a CLI, and an
iMessage "control loop" that lets you drive an agent from your phone by texting
yourself. v0.1 ships **Messages (iMessage)**; the architecture is built to grow to
Reminders, Notes, Calendar, and other Mac tools.

> macOS only. Everything runs **locally** on your Mac — no server to host, nothing
> exposed to the network.

## Why it's local-only (and why that's good)

macommander needs **Full Disk Access** to read `~/Library/Messages/chat.db` and
**Automation permission** for the Messages app to send. Because of that it must run
on your machine anyway — so the MCP server uses **stdio transport**: your AI client
(Claude Desktop, ChatGPT, VS Code) launches the server as a subprocess when it
starts and talks to it over stdin/stdout. No hosting, no open ports, nothing leaves
your Mac.

| | Local stdio MCP (used here) | Remote HTTP MCP |
|---|---|---|
| Hosting | None — client spawns it | You run a server somewhere |
| Network exposure | Zero | Exposed over HTTP |
| Fit for a Mac-local tool | Ideal | Wrong (would expose your data) |

## Install

```bash
git clone https://github.com/jochien/macommander
cd macommander
python3 -m pip install -e ".[mcp]"     # add ,dev for tests
```

### Grant macOS permissions (one time)
- **Full Disk Access** → add your terminal app (or the AI client that launches the
  server). System Settings → Privacy & Security → Full Disk Access. Restart the app.
- **Automation → Messages** → granted on first send; allow when prompted.

## Use it from the CLI

```bash
macommander recent 10
macommander thread "+14255550123" 20
macommander search "dinner"
macommander send "you@icloud.com" "hello from the CLI"
```

## Use it as an MCP server

Run directly to test:

```bash
macommander-mcp        # stdio server; Ctrl-C to stop
```

### Claude Desktop
Add to `~/Library/Application Support/Claude/claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "macommander": { "command": "macommander-mcp" }
  }
}
```

### VS Code (GitHub Copilot)
Add to `.vscode/mcp.json` (or your user `mcp.json`):

```json
{
  "servers": {
    "macommander": { "type": "stdio", "command": "macommander-mcp" }
  }
}
```

### ChatGPT
Use the desktop app's MCP/connector support (where available) and point it at the
`macommander-mcp` stdio command, same as above.

See [docs/install.md](docs/install.md) for details and troubleshooting.

### Tools exposed
`messages_recent`, `messages_thread`, `messages_search`, `messages_context`,
`messages_send`, `messages_send_chat`.

## The iMessage control loop

Text **yourself** to drive an agent remotely. With a mention token, only messages
you write that contain the token are treated as commands — everything else you text
yourself stays private.

```bash
macommander watch --once --reset --json \
  --self "you@icloud.com" --mention "@me"
```

Emits one JSON event and exits (re-run to continue — state is persisted so an agent
can drive the loop one turn at a time):

```json
{"event": "command", "text": "what's on my calendar", "source": "self", "group": false}
```

- `@me` works in **group chats** too; only *your* mention line is read, never other
  people's messages or surrounding context.
- Each event carries `source`, `chat_id`, and `group` so an agent knows where it came
  from and can reply privately (default) or, on explicit request, to the whole group.

See [docs/control-loop.md](docs/control-loop.md) for the full agent loop pattern.

## Privacy & safety model
- Reads are **read-only**; the Messages database is never modified.
- The control loop reads **only messages you send** (`is_from_me = 1`).
- Group context is read **only on explicit request** (`messages_context`).
- Posting to a group (`messages_send_chat`) messages other people — agents must
  **confirm the exact text with you first**.

## Roadmap
- Reminders (`osascript`) tool
- Notes / Calendar tools
- Optional contacts resolution (name → handle)

## License
MIT — see [LICENSE](LICENSE).

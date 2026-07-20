# Setting up Macaroni in your AI client

Macaroni's MCP server runs **locally** over stdio. Your AI client launches it as a
subprocess: there is no server to host and nothing is exposed to the network.

Three steps: **install**, **grant macOS permissions**, **register the server** with
your client (Claude, OpenAI/ChatGPT, or VS Code + Copilot).

> Ready-to-copy config templates live in [`examples/`](../examples): a
> [Claude Desktop config](../examples/claude_desktop_config.json), an
> [OpenAI Agents SDK script](../examples/openai_agents_stdio.py), and a
> [VS Code `.vscode/mcp.json`](../.vscode/mcp.json) (uses `${workspaceFolder}`, so it
> works as soon as you create the venv in this repo).

---

## 1. Install

**Option A (recommended): the bootstrap script.** It picks a Python >= 3.10, builds
`.venv`, upgrades pip, and installs the package:

```bash
git clone https://github.com/jochien/macaroni
cd macaroni
scripts/setup.sh
```

**Option B: manual venv.** macaroni needs **Python >= 3.10** (macOS ships an older
`python3`, so use an explicit 3.10+ interpreter):

```bash
git clone https://github.com/jochien/macaroni
cd macaroni
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[mcp]"
```

> A virtualenv (`.venv`) is the reliable path on macOS's "externally managed" Python.
> You can also use `pipx install macaroni` once it's published.

### Find the absolute command path (important)

AI clients do **not** inherit your shell's `PATH` or your virtualenv, so in their
config you must point at the **full path** to `roni-mcp`:

```bash
echo "$PWD/.venv/bin/roni-mcp"
# e.g. /Users/you/macaroni/.venv/bin/roni-mcp
```

Use that absolute path everywhere a config says `roni-mcp` below. (If you installed
with `pipx`/globally and `which roni-mcp` prints a path, you can use the bare
`roni-mcp` instead.)

---

## 2. Grant macOS permissions (one time)

1. **Full Disk Access** (to read `chat.db`): System Settings → Privacy & Security →
   Full Disk Access → add the app that **launches the server**. That's the AI client
   itself (Claude, ChatGPT, VS Code), or your terminal if you run `roni` by hand.
   **Quit and reopen that app** afterward; the grant only applies to newly launched
   processes.
2. **Automation → Messages** (to send): the first send triggers a prompt; click
   **OK**. Review later under Privacy & Security → Automation.

Quick check from the terminal (after granting Full Disk Access to your terminal):

```bash
.venv/bin/roni messages recent 3
```

### Let the doctor do it

`roni setup` checks macOS, Full Disk Access, Automation, the server path, runs a
self-test, and prints the exact config for each detected client:

```bash
.venv/bin/roni setup            # report + copy-paste config blocks
.venv/bin/roni setup --write    # also writes config into detected clients (.bak backup)
.venv/bin/roni setup --probe    # actively test Messages automation (may prompt)
```

---

## 3. Register the server

### Claude Desktop

Edit `~/Library/Application Support/Claude/claude_desktop_config.json` (create it if
missing):

```json
{
  "mcpServers": {
    "macaroni": {
      "command": "/Users/you/macaroni/.venv/bin/roni-mcp"
    }
  }
}
```

Restart Claude Desktop. Open a chat → the `messages_*` tools appear in the tools
(🔌) menu. Grant Claude **Full Disk Access** so the subprocess it spawns can read
`chat.db`.

### OpenAI / ChatGPT

- **ChatGPT desktop app** (recent versions): Settings → **Connectors / MCP**
  (Developer mode may need to be enabled) → **Add local MCP server** → set the
  command to the absolute `roni-mcp` path above. Grant the ChatGPT app Full Disk
  Access and restart it.
- **OpenAI Agents SDK / API** (build your own agent): launch Macaroni as a stdio MCP
  server. Example:

  ```python
  from agents.mcp import MCPServerStdio

  macaroni = MCPServerStdio(params={
      "command": "/Users/you/macaroni/.venv/bin/roni-mcp",
  })
  # register `macaroni` with your Agent's mcp_servers=[...]
  ```

> If your ChatGPT build only offers **remote** connectors (HTTPS URL), that path is
> not appropriate here: Macaroni must run locally to reach your Messages. Use the
> desktop local-MCP option or the Agents SDK above.

### VS Code (GitHub Copilot)

Create `.vscode/mcp.json` in your workspace (or add to your user `mcp.json` via the
**MCP: Open User Configuration** command):

```json
{
  "servers": {
    "macaroni": {
      "type": "stdio",
      "command": "/Users/you/macaroni/.venv/bin/roni-mcp"
    }
  }
}
```

Open the Copilot Chat **Agent** mode → tools picker → enable **macaroni**. (Run the
**MCP: List Servers** command to start/inspect it.) Grant VS Code Full Disk Access.

---

## Troubleshooting

- **`chat.db not found` / cannot open** → Full Disk Access missing for the app that
  launches the server, or you didn't restart it after granting.
- **Tools don't appear** → the `command` path is wrong; use the absolute
  `.venv/bin/roni-mcp` path, not a bare `roni-mcp`, unless it's globally on PATH.
- **Empty `recent` results but Messages has data** → another process holds a lock,
  or the DB path is overridden; check `MACARONI_DB`.
- **`send failed`** → Automation permission for Messages was denied; re-enable under
  Privacy & Security → Automation.


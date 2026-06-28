# Installing Macaroni with AI clients

Macaroni's MCP server runs locally over **stdio**. Your AI client launches it as a
subprocess — there is no server to host and nothing is exposed to the network.

## Prerequisites

```bash
python3 -m pip install -e ".[mcp]"
```

Confirm the entry point is on your PATH:

```bash
which roni-mcp
```

If it isn't, use the full interpreter form in the configs below:
`"command": "python3", "args": ["-m", "macaroni.mcp_server"]`.

## macOS permissions

1. **Full Disk Access** (to read `chat.db`): System Settings → Privacy & Security →
   Full Disk Access → add the app that runs the server (your terminal, or the AI
   client itself). **Restart that app** afterward — the grant only applies to newly
   launched processes.
2. **Automation → Messages** (to send): the first `send` triggers a prompt; click
   **OK**. You can review it later under Privacy & Security → Automation.

## Claude Desktop

`~/Library/Application Support/Claude/claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "macaroni": { "command": "roni-mcp" }
  }
}
```

Restart Claude Desktop. The `messages_*` tools appear in the tools list.

## VS Code (GitHub Copilot)

Workspace `.vscode/mcp.json` or your user-level `mcp.json`:

```json
{
  "servers": {
    "macaroni": { "type": "stdio", "command": "roni-mcp" }
  }
}
```

## ChatGPT

Use the desktop app's MCP/connector support where available and point it at the
`roni-mcp` stdio command (same shape as above). Remote-only connector setups
are **not** appropriate here — the tool must run locally to reach your Messages.

## Troubleshooting

- **`chat.db not found` / cannot open** → Full Disk Access missing or app not
  restarted after granting it.
- **Empty `recent` results but Messages has data** → another process holds a lock,
  or the DB path is overridden; check `MACARONI_DB`.
- **`send failed`** → Automation permission for Messages was denied; re-enable under
  Privacy & Security → Automation.

"""macommander MCP server.

Exposes macOS Messages as MCP tools so Claude Desktop, ChatGPT (desktop /
connectors), and VS Code Copilot can read and send iMessages. Runs locally over
stdio — the AI client launches this process; nothing is hosted remotely.

Install the optional dependency first:  pip install "macommander[mcp]"
Run:  macommander-mcp   (or: python -m macommander.mcp_server)
"""
from __future__ import annotations

import sys

try:
    from mcp.server.fastmcp import FastMCP
except ImportError:  # pragma: no cover - optional dependency
    print(
        "The MCP server needs the optional 'mcp' dependency.\n"
        'Install it with:  pip install "macommander[mcp]"',
        file=sys.stderr,
    )
    raise SystemExit(1)

from . import messages as M

mcp = FastMCP(
    "macommander",
    instructions=(
        "Tools for macOS Messages (iMessage). Reading requires Full Disk Access; "
        "sending requires Automation permission for Messages. Privacy rules: by "
        "default reply only to the user (1:1). Only read a group's context with "
        "messages_context when the user explicitly asks. messages_send_chat posts "
        "to EVERYONE in a chat — always confirm the exact text with the user first."
    ),
)


@mcp.tool()
def messages_recent(n: int = 15) -> list[dict]:
    """Return the N most recent messages across all conversations."""
    return [m.as_dict() for m in M.recent(n)]


@mcp.tool()
def messages_thread(contact: str, n: int = 20) -> list[dict]:
    """Return the last N messages in the 1:1 conversation matching `contact`
    (a phone number or email substring)."""
    return [m.as_dict() for m in M.thread(contact, n)]


@mcp.tool()
def messages_search(term: str, n: int = 20) -> list[dict]:
    """Search message text and return up to N matching messages."""
    return [m.as_dict() for m in M.search(term, n)]


@mcp.tool()
def messages_context(chat: str, n: int = 20) -> list[dict]:
    """Return the last N messages in a specific chat or group, identified by its
    chat_identifier or guid. This reads everyone's messages in that chat — only
    use when the user explicitly asks to read a group's context."""
    return [m.as_dict() for m in M.context(chat, n)]


@mcp.tool()
def messages_send(recipient: str, text: str) -> str:
    """Send a 1:1 iMessage to `recipient` (a phone number or email)."""
    M.send_message(recipient, text)
    return f"sent to {recipient}"


@mcp.tool()
def messages_send_chat(chat: str, text: str) -> str:
    """Send a message to an existing chat/group, identified by its chat_identifier
    or guid. WARNING: this posts to EVERYONE in the chat. Confirm the exact text
    with the user before calling."""
    M.send_chat(chat, text)
    return f"sent to chat {chat}"


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()

"""macommander — pipe macOS apps to AI agents.

v0.1 exposes macOS Messages (iMessage) through a CLI, an iMessage control loop,
and an MCP server (see ``macommander.mcp_server``).
"""
from . import messages, watch

__version__ = "0.1.0"
__all__ = ["messages", "watch", "__version__"]

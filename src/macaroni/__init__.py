"""Macaroni — your Mac, at your command.

A friendly bridge between you and your Mac, and a growing suite of macOS app
tools any AI agent can use. v0.1 exposes macOS Messages (iMessage) through a CLI
(`roni`), an iMessage control loop, and an MCP server (see
``macaroni.mcp_server``).
"""
from . import messages, watch

__version__ = "0.2.0"
__all__ = ["messages", "watch", "__version__"]

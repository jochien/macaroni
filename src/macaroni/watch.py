"""The iMessage control loop.

Listen for messages you send to yourself (or, with a mention token, anywhere you
write ``@you``) and turn them into command events an agent can act on. State is
persisted so each ``--once`` invocation resumes where the last left off, which is
what lets an agent drive an interactive loop one turn at a time.
"""
from __future__ import annotations

import json
import os
import time
from typing import Iterator

from . import acl
from . import messages as M

DEFAULT_ACTIVATE = "turn on imessage listening"
DEFAULT_DEACTIVATE = "turn off imessage listening"
DEFAULT_BOT_TAG = "\U0001F916"  # 🤖 — prefix the agent puts on its own replies

STATE_DIR = os.path.expanduser(os.environ.get("MACARONI_HOME", "~/.macaroni"))
STATE_PATH = os.path.join(STATE_DIR, "watch_state.json")


def read_state() -> dict | None:
    try:
        with open(STATE_PATH) as fh:
            data = json.load(fh)
        return {
            "cursor": int(data["cursor"]),
            "active": bool(data.get("active", False)),
            "last": data.get("last"),
        }
    except (FileNotFoundError, ValueError, KeyError):
        return None


def write_state(cursor: int, active: bool, last=None) -> None:
    os.makedirs(STATE_DIR, exist_ok=True)
    with open(STATE_PATH, "w") as fh:
        json.dump({"cursor": cursor, "active": active, "last": last}, fh)


def iter_events(
    self_handle: str,
    *,
    mention: str | None = None,
    activate: str = DEFAULT_ACTIVATE,
    deactivate: str = DEFAULT_DEACTIVATE,
    bot_tag: str = DEFAULT_BOT_TAG,
    interval: float = 3.0,
    once: bool = False,
    reset: bool = False,
    direct: bool = False,
    permissions: "acl.Permissions | None" = None,
) -> Iterator[dict]:
    """Yield control events as messages arrive.

    Events:
      - ``{"event": "activated"}``
      - ``{"event": "command", "text": ..., "source": ..., "chat_id": ...,
         "group": bool, "sender": ..., "role": ..., "capabilities": [...]}``
      - ``{"event": "deactivated"}``

    Three modes:
    - ``mention`` set: only messages containing the token are commands (token
      stripped); the scan spans all chats. (Self-texting `@roni` style.)
    - ``direct=True``: every message from a permitted commander is a command, in
      the self-thread, no token and no activation phrase. This is the
      **dedicated-identity** deployment (e.g. running as `stormclaw`: text the
      agent's contact directly). `deactivate` still stops it.
    - neither: self-thread, toggled by the activate/deactivate phrases.

    ``permissions`` (an :class:`acl.Permissions`) gates WHO is read and surfaces
    each command's sender/role/capabilities. Default = owner-only.
    """
    perms = permissions or acl.Permissions(owner=self_handle)
    allowed = perms.command_handles()  # privacy gate: only these senders are read

    act_needle = activate.lower()
    deact_needle = deactivate.lower()
    mention_needle = mention.lower() if mention else None
    all_chats = bool(mention_needle)

    state = None if reset else read_state()
    if state is None:
        con = M.connect()
        start_active = bool(mention_needle) or direct
        state = {"cursor": M.max_rowid(con), "active": start_active, "last": None}
        write_state(state["cursor"], state["active"], state.get("last"))

    cursor = state["cursor"]
    active = state["active"] or bool(mention_needle) or direct
    last = state.get("last")  # [ts, text] of the last emitted command (dedup key)

    while True:
        con = M.connect()  # reopen so the WAL-aware read sees new messages
        emitted = False
        for msg in M.fetch_commands_since(con, cursor, self_handle, allowed, all_chats):
            cursor = msg.rowid  # always advance, even for ignored messages
            text = msg.text.strip()
            low = text.lower()
            if bot_tag and bot_tag in msg.text:
                continue  # the agent's own reply — never react to it
            # Defense in depth: only act for senders who may issue commands.
            if not perms.can(msg.sender, acl.CMD):
                continue
            # Texting yourself records both a sent (is_from_me=1) and a received
            # (is_from_me=0) copy with the same text/time; skip the duplicate.
            if last is not None and [msg.ts, text] == last:
                write_state(cursor, active, last)
                continue
            if not active:
                if act_needle in low:
                    active = True
                    last = [msg.ts, text]
                    yield {"event": "activated", "ts": msg.ts}
                    emitted = True
            else:
                if deact_needle in low:
                    active = False
                    last = [msg.ts, text]
                    yield {"event": "deactivated", "ts": msg.ts}
                    emitted = True
                elif mention_needle is not None:
                    idx = low.find(mention_needle)
                    if idx == -1:
                        continue  # not addressed to the agent — ignore
                    command = (text[:idx] + text[idx + len(mention):]).strip()
                    is_self = msg.chat_id == self_handle
                    last = [msg.ts, text]
                    yield {
                        "event": "command",
                        "ts": msg.ts,
                        "text": command,
                        "source": "self" if is_self else (msg.chat_name or msg.chat_id),
                        "chat_id": None if is_self else msg.chat_id,
                        "group": msg.is_group and not is_self,
                        "sender": msg.sender,
                        "role": perms.role_for(msg.sender),
                        "capabilities": sorted(perms.caps_for(msg.sender)),
                    }
                    emitted = True
                else:
                    last = [msg.ts, text]
                    yield {
                        "event": "command",
                        "ts": msg.ts,
                        "text": text,
                        "sender": msg.sender,
                        "role": perms.role_for(msg.sender),
                        "capabilities": sorted(perms.caps_for(msg.sender)),
                    }
                    emitted = True
            write_state(cursor, active, last)
            if once and emitted:
                return
        write_state(cursor, active, last)
        time.sleep(interval)

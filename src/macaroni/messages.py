"""Core macOS Messages access for macommander.

Read paths use a read-only connection to ``~/Library/Messages/chat.db`` (needs
Full Disk Access). Send paths drive the Messages app via AppleScript (needs
Automation permission for Messages). The database is **never** written to.
"""
from __future__ import annotations

import os
import sqlite3
import subprocess
from dataclasses import dataclass, asdict
from typing import Iterator

APPLE_EPOCH = 978307200  # seconds between 1970-01-01 and 2001-01-01 (Apple epoch)

DB_PATH = os.path.expanduser(
    os.environ.get("MACARONI_DB", "~/Library/Messages/chat.db")
)

# Group chats use chat.style == 43; direct/self chats use 45.
STYLE_GROUP = 43


class PermissionError_(RuntimeError):
    """Raised when chat.db cannot be opened (usually missing Full Disk Access)."""


@dataclass
class Message:
    rowid: int
    ts: str
    who: str  # "ME" for your own messages, otherwise the sender's handle
    text: str
    is_from_me: bool
    chat_id: str | None = None
    chat_name: str = ""
    is_group: bool = False
    sender: str | None = None  # the commanding party's handle (owner handle if is_from_me)

    def as_dict(self) -> dict:
        return asdict(self)


# --------------------------------------------------------------------------- #
# Database helpers
# --------------------------------------------------------------------------- #
def connect() -> sqlite3.Connection:
    """Open chat.db read-only. Uses ``mode=ro`` (WAL-aware) so freshly-arrived
    messages are visible — NOT ``immutable=1``, which serves a stale snapshot."""
    if not os.path.exists(DB_PATH):
        raise FileNotFoundError(f"chat.db not found at {DB_PATH}")
    try:
        return sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    except sqlite3.OperationalError as exc:  # pragma: no cover - env dependent
        raise PermissionError_(
            f"Cannot open chat.db (grant Full Disk Access to your terminal/app?): {exc}"
        ) from exc


def decode_attributed_body(blob: bytes) -> str:
    """Best-effort extraction of message text from a streamtyped attributedBody.

    Fresh outgoing messages store their body here (binary) until macOS flushes it
    to the ``text`` column, so decoding this keeps recent results accurate.
    """
    if not blob:
        return ""
    marker = b"NSString"
    idx = blob.find(marker)
    if idx == -1:
        return ""
    i = idx + len(marker) + 5  # skip class name + type/class bytes to the length
    if i >= len(blob):
        return ""
    length_byte = blob[i]
    i += 1
    if length_byte == 0x81:  # 2-byte little-endian length follows
        if i + 1 >= len(blob):
            return ""
        length = blob[i] | (blob[i + 1] << 8)
        i += 2
    else:
        length = length_byte
    try:
        return blob[i : i + length].decode("utf-8", errors="replace")
    except Exception:  # pragma: no cover - defensive
        return ""


def _text(row_text, row_blob) -> str:
    if row_text:
        return row_text
    return decode_attributed_body(row_blob) if row_blob else ""


def _ts_expr(col: str = "m.date") -> str:
    return f"datetime({col}/1000000000 + {APPLE_EPOCH}, 'unixepoch', 'localtime')"


def max_rowid(con: sqlite3.Connection) -> int:
    row = con.execute("SELECT MAX(ROWID) FROM message").fetchone()
    return int(row[0]) if row and row[0] is not None else 0


# --------------------------------------------------------------------------- #
# Read operations
# --------------------------------------------------------------------------- #
def recent(n: int = 15) -> list[Message]:
    con = connect()
    rows = con.execute(
        f"""
        SELECT m.ROWID, {_ts_expr()} AS ts, m.is_from_me,
               COALESCE(h.id, '?') AS handle, m.text, m.attributedBody
        FROM message m LEFT JOIN handle h ON m.handle_id = h.ROWID
        ORDER BY m.date DESC LIMIT ?
        """,
        (n,),
    ).fetchall()
    out = [
        Message(
            rowid=r[0],
            ts=r[1],
            who="ME" if r[2] else r[3],
            text=_text(r[4], r[5]),
            is_from_me=bool(r[2]),
        )
        for r in rows
    ]
    out.reverse()
    return out


def thread(contact: str, n: int = 20) -> list[Message]:
    con = connect()
    rows = con.execute(
        f"""
        SELECT m.ROWID, {_ts_expr()} AS ts, m.is_from_me,
               COALESCE(h.id, '?') AS handle, m.text, m.attributedBody
        FROM message m LEFT JOIN handle h ON m.handle_id = h.ROWID
        WHERE h.id LIKE ?
        ORDER BY m.date DESC LIMIT ?
        """,
        (f"%{contact}%", n),
    ).fetchall()
    out = [
        Message(r[0], r[1], "ME" if r[2] else r[3], _text(r[4], r[5]), bool(r[2]))
        for r in rows
    ]
    out.reverse()
    return out


def search(term: str, n: int = 20) -> list[Message]:
    needle = term.lower()
    con = connect()
    rows = con.execute(
        f"""
        SELECT m.ROWID, {_ts_expr()} AS ts, m.is_from_me,
               COALESCE(h.id, '?') AS handle, m.text, m.attributedBody
        FROM message m LEFT JOIN handle h ON m.handle_id = h.ROWID
        ORDER BY m.date DESC LIMIT 5000
        """
    ).fetchall()
    matched = []
    for r in rows:
        body = _text(r[4], r[5])
        if needle in body.lower():
            matched.append(Message(r[0], r[1], "ME" if r[2] else r[3], body, bool(r[2])))
        if len(matched) >= n:
            break
    matched.reverse()
    return matched


def context(chat: str, n: int = 20) -> list[Message]:
    """Recent messages in a specific chat/group, by chat_identifier or guid.

    Returns everyone's messages in that chat — only call when the user has
    explicitly asked to read a group's context.
    """
    con = connect()
    rows = con.execute(
        f"""
        SELECT m.ROWID, {_ts_expr()} AS ts, m.is_from_me,
               COALESCE(h.id, '?') AS handle, m.text, m.attributedBody,
               c.chat_identifier, COALESCE(c.display_name, ''), c.style
        FROM message m
        JOIN chat_message_join cmj ON cmj.message_id = m.ROWID
        JOIN chat c ON c.ROWID = cmj.chat_id
        LEFT JOIN handle h ON m.handle_id = h.ROWID
        WHERE c.chat_identifier = ? OR c.guid LIKE ?
        ORDER BY m.date DESC LIMIT ?
        """,
        (chat, f"%{chat}%", n),
    ).fetchall()
    out = [
        Message(
            rowid=r[0],
            ts=r[1],
            who="ME" if r[2] else r[3],
            text=_text(r[4], r[5]),
            is_from_me=bool(r[2]),
            chat_id=r[6],
            chat_name=r[7],
            is_group=r[8] == STYLE_GROUP,
        )
        for r in rows
    ]
    out.reverse()
    return out


def fetch_commands_since(
    con: sqlite3.Connection,
    after_rowid: int,
    self_handle: str,
    allowed_handles,
    all_chats: bool,
) -> list[Message]:
    """Messages newer than ``after_rowid`` from a permitted commander.

    A message qualifies if it was sent by you (``is_from_me = 1``) OR its sender
    handle is in ``allowed_handles`` (which must include ``self_handle`` so your
    phone-sent self-copies, recorded with is_from_me=0, are caught). Everyone not
    in ``allowed_handles`` is invisible to the listener — this is the privacy gate.

    - ``all_chats=False``: only the self 1:1 chat (chat_identifier == self_handle).
    - ``all_chats=True``: every chat (used with --mention).
    """
    handles = list(dict.fromkeys([self_handle, *allowed_handles]))
    placeholders = ",".join("?" for _ in handles)
    sql = f"""
        SELECT m.ROWID, {_ts_expr()} AS ts, m.text, m.attributedBody,
               c.chat_identifier, COALESCE(c.display_name, ''), c.style,
               m.is_from_me, h.id
        FROM message m
        JOIN chat_message_join cmj ON cmj.message_id = m.ROWID
        JOIN chat c ON c.ROWID = cmj.chat_id
        LEFT JOIN handle h ON m.handle_id = h.ROWID
        WHERE m.ROWID > ? AND (m.is_from_me = 1 OR h.id IN ({placeholders}))
    """
    params: list = [after_rowid, *handles]
    if not all_chats:
        sql += " AND c.chat_identifier = ?"
        params.append(self_handle)
    sql += " ORDER BY m.ROWID ASC"
    rows = con.execute(sql, params).fetchall()
    out = []
    for r in rows:
        is_me = bool(r[7])
        sender = self_handle if is_me else r[8]
        out.append(
            Message(
                rowid=r[0],
                ts=r[1],
                who="ME" if is_me else (r[8] or "?"),
                text=_text(r[2], r[3]),
                is_from_me=is_me,
                chat_id=r[4],
                chat_name=r[5],
                is_group=r[6] == STYLE_GROUP,
                sender=sender,
            )
        )
    return out


def fetch_sent_since(
    con: sqlite3.Connection, after_rowid: int, self_handle: str, all_chats: bool
) -> list[Message]:
    """Backward-compatible owner-only fetch (self messages only)."""
    return fetch_commands_since(con, after_rowid, self_handle, [self_handle], all_chats)


# --------------------------------------------------------------------------- #
# Send operations (AppleScript)
# --------------------------------------------------------------------------- #
def _as_literal(s: str) -> str:
    """Escape a Python string for use inside an AppleScript double-quoted literal."""
    return s.replace("\\", "\\\\").replace('"', '\\"')


def _run_osascript(script: str) -> subprocess.CompletedProcess:
    return subprocess.run(["osascript", "-e", script], capture_output=True, text=True)


def send_message(recipient: str, text: str) -> None:
    """Send a 1:1 iMessage to a handle (phone/email)."""
    script = f'''
    tell application "Messages"
      set targetService to 1st account whose service type = iMessage
      set targetBuddy to participant "{_as_literal(recipient)}" of targetService
      send "{_as_literal(text)}" to targetBuddy
    end tell
    '''
    result = _run_osascript(script)
    if result.returncode != 0:
        raise RuntimeError(f"send failed: {result.stderr.strip()}")


def send_chat(chat: str, text: str) -> None:
    """Send to an existing chat/group, matched by chat_identifier or guid fragment.

    Posts to EVERYONE in that chat — callers must confirm with the user first.
    """
    esc_chat = _as_literal(chat)
    script = f'''
    tell application "Messages"
      set theText to "{_as_literal(text)}"
      set matched to false
      repeat with c in chats
        if id of c contains "{esc_chat}" then
          send theText to c
          set matched to true
          exit repeat
        end if
      end repeat
      if not matched then error "no chat matching {esc_chat}"
    end tell
    '''
    result = _run_osascript(script)
    if result.returncode != 0:
        raise RuntimeError(f"send-chat failed: {result.stderr.strip()}")

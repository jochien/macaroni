from macaroni import messages as M
from macaroni import watch as W


def _msg(rowid, text, chat_id="me@x", chat_name="", is_group=False, sender="me@x", is_from_me=True):
    return M.Message(
        rowid=rowid, ts="2026-01-01 00:00:00", who="ME", text=text,
        is_from_me=is_from_me, chat_id=chat_id, chat_name=chat_name, is_group=is_group,
        sender=sender,
    )


def _patch_state(monkeypatch, tmp_path):
    monkeypatch.setattr(W, "STATE_DIR", str(tmp_path))
    monkeypatch.setattr(W, "STATE_PATH", str(tmp_path / "watch_state.json"))


def test_mention_mode_ignores_non_mentions(monkeypatch, tmp_path):
    _patch_state(monkeypatch, tmp_path)
    monkeypatch.setattr(W.M, "connect", lambda: object())
    monkeypatch.setattr(W.M, "max_rowid", lambda con: 0)
    batch = [
        _msg(1, "just a private note to myself"),
        _msg(2, "@me what is 2 plus 2"),
    ]
    monkeypatch.setattr(W.M, "fetch_commands_since",
                        lambda con, cur, sh, allowed, ac: [m for m in batch if m.rowid > cur])

    events = list(W.iter_events("me@x", mention="@me", once=True, reset=True))
    assert events[0]["event"] == "command"
    assert events[0]["text"] == "what is 2 plus 2"
    assert events[0]["source"] == "self"
    assert events[0]["role"] == "owner"


def test_mention_from_group_carries_source(monkeypatch, tmp_path):
    _patch_state(monkeypatch, tmp_path)
    monkeypatch.setattr(W.M, "connect", lambda: object())
    monkeypatch.setattr(W.M, "max_rowid", lambda con: 0)
    batch = [_msg(5, "@me summarize this", chat_id="grp123", chat_name="HOT MESS", is_group=True)]
    monkeypatch.setattr(W.M, "fetch_commands_since",
                        lambda con, cur, sh, allowed, ac: [m for m in batch if m.rowid > cur])

    events = list(W.iter_events("me@x", mention="@me", once=True, reset=True))
    assert events[0]["text"] == "summarize this"
    assert events[0]["source"] == "HOT MESS"
    assert events[0]["chat_id"] == "grp123"
    assert events[0]["group"] is True


def test_bot_tag_replies_are_skipped(monkeypatch, tmp_path):
    _patch_state(monkeypatch, tmp_path)
    monkeypatch.setattr(W.M, "connect", lambda: object())
    monkeypatch.setattr(W.M, "max_rowid", lambda con: 0)
    batch = [
        _msg(7, "\U0001F916 here is my reply, ignore me"),  # bot tag -> skipped
        _msg(8, "@me ping"),
    ]
    monkeypatch.setattr(W.M, "fetch_commands_since",
                        lambda con, cur, sh, allowed, ac: [m for m in batch if m.rowid > cur])

    events = list(W.iter_events("me@x", mention="@me", once=True, reset=True))
    assert events[0]["text"] == "ping"


def test_direct_mode_treats_every_owner_message_as_command(monkeypatch, tmp_path):
    """Dedicated-identity mode: no @mention; the owner's incoming messages
    (is_from_me=0 with their handle) become commands directly."""
    _patch_state(monkeypatch, tmp_path)
    monkeypatch.setattr(W.M, "connect", lambda: object())
    monkeypatch.setattr(W.M, "max_rowid", lambda con: 0)
    batch = [_msg(1, "what's the weather", sender="owner@x", is_from_me=False)]
    monkeypatch.setattr(W.M, "fetch_commands_since",
                        lambda con, cur, sh, allowed, ac: [m for m in batch if m.rowid > cur])

    from macaroni import acl
    perms = acl.Permissions(owner="owner@x")
    events = list(W.iter_events("owner@x", direct=True, once=True, reset=True, permissions=perms))
    assert events[0]["event"] == "command"
    assert events[0]["text"] == "what's the weather"

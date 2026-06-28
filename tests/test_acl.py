from macaroni import acl
from macaroni import watch as W
from macaroni import messages as M


def test_owner_has_all_caps():
    p = acl.Permissions(owner="me@x")
    assert p.role_for("me@x") == "owner"
    assert p.can("me@x", acl.SEND_OTHERS)
    assert p.caps_for("me@x") == set(acl.ALL_CAPS)


def test_default_blocks_strangers():
    p = acl.Permissions(owner="me@x")
    assert p.role_for("stranger@y") == "blocked"
    assert not p.can("stranger@y", acl.CMD)
    assert p.command_handles() == {"me@x"}


def test_tiers_and_command_handles():
    p = acl.Permissions(owner="me@x", people={"+1555": "trusted", "mom@x": "limited"})
    assert p.role_for("+1555") == "trusted"
    assert p.can("+1555", acl.READ) and p.can("+1555", acl.TOOLS)
    assert not p.can("+1555", acl.SEND_OTHERS)
    assert p.can("mom@x", acl.CMD) and not p.can("mom@x", acl.READ)
    assert p.command_handles() == {"me@x", "+1555", "mom@x"}


def test_roundtrip(tmp_path):
    path = str(tmp_path / "permissions.json")
    p = acl.Permissions(owner="me@x", people={"+1555": "trusted"})
    p.save(path)
    loaded = acl.Permissions.load_or_default("ignored", path)
    assert loaded.owner == "me@x"
    assert loaded.people == {"+1555": "trusted"}


def _msg(rowid, text, sender, is_from_me, chat_id="grp", chat_name="Grp", is_group=False):
    return M.Message(
        rowid=rowid, ts="2026-01-01 00:00:00", who="ME" if is_from_me else sender,
        text=text, is_from_me=is_from_me, chat_id=chat_id, chat_name=chat_name,
        is_group=is_group, sender=sender,
    )


def test_listener_blocks_unwhitelisted_sender(monkeypatch, tmp_path):
    monkeypatch.setattr(W, "STATE_DIR", str(tmp_path))
    monkeypatch.setattr(W, "STATE_PATH", str(tmp_path / "watch_state.json"))
    monkeypatch.setattr(W.M, "connect", lambda: object())
    monkeypatch.setattr(W.M, "max_rowid", lambda con: 0)
    # A stranger sends an @roni command; a trusted person sends the next one.
    batch = [
        _msg(1, "@roni do something", sender="stranger@y", is_from_me=False),
        _msg(2, "@roni what's up", sender="+1555", is_from_me=False),
    ]
    monkeypatch.setattr(W.M, "fetch_commands_since",
                        lambda con, cur, sh, allowed, ac: [m for m in batch if m.rowid > cur])

    perms = acl.Permissions(owner="me@x", people={"+1555": "trusted"})
    events = list(W.iter_events("me@x", mention="@roni", once=True, reset=True, permissions=perms))
    # The stranger is skipped; the first emitted command is from the trusted user.
    assert events[0]["sender"] == "+1555"
    assert events[0]["role"] == "trusted"
    assert events[0]["text"] == "what's up"

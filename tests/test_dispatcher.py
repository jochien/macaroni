from macaroni import acl, dispatcher as D


class StubAgent:
    def run(self, command, context):
        return f"handled: {command}"


def test_reply_target_routing():
    perms = acl.Permissions(owner="me@x", people={"+1555": "trusted", "mom@x": "limited"})
    # owner always replies to owner self-thread
    assert D._reply_target({"sender": "me@x"}, "me@x", perms) == "me@x"
    # whitelisted person with send_self gets replied to directly
    assert D._reply_target({"sender": "+1555"}, "me@x", perms) == "+1555"
    assert D._reply_target({"sender": "mom@x"}, "me@x", perms) == "mom@x"
    # a stranger gets no reply
    assert D._reply_target({"sender": "stranger@y"}, "me@x", perms) is None


def test_handle_sends_tagged_reply():
    sent = []
    perms = acl.Permissions(owner="me@x")
    ev = {"event": "command", "text": "what time", "sender": "me@x", "source": "self"}
    D._handle(ev, agent=StubAgent(), perms=perms, owner="me@x",
              send=lambda to, text: sent.append((to, text)), bot_tag="🤖")
    assert sent == [("me@x", "🤖 handled: what time")]


def test_handle_skips_unwhitelisted():
    sent = []
    perms = acl.Permissions(owner="me@x")
    ev = {"event": "command", "text": "do it", "sender": "stranger@y"}
    D._handle(ev, agent=StubAgent(), perms=perms, owner="me@x",
              send=lambda to, text: sent.append((to, text)), bot_tag="🤖")
    assert sent == []


def test_serve_dispatches_until_stop(monkeypatch):
    sent = []
    events = [
        {"event": "command", "text": "first", "sender": "me@x", "source": "self"},
        {"event": "command", "text": "second", "sender": "me@x", "source": "self"},
        {"event": "command", "text": "stop", "sender": "me@x", "source": "self"},
        {"event": "command", "text": "third (never seen)", "sender": "me@x"},
    ]
    monkeypatch.setattr(D.W, "iter_events", lambda *a, **k: iter(events))
    D.serve("me@x", agent=StubAgent(), send=lambda to, text: sent.append((to, text)))
    # 'stop' breaks the loop before the 4th event; first two are handled
    assert ("me@x", "🤖 handled: first") in sent
    assert ("me@x", "🤖 handled: second") in sent
    assert all("third" not in t for _, t in sent)


def test_subprocess_agent_roundtrip():
    agent = D.SubprocessAgent("tr a-z A-Z")  # uppercases stdin
    assert agent.run("hello", {}) == "HELLO"

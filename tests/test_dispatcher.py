from macaroni import acl, dispatcher as D


class StubAgent:
    def run(self, command, context):
        return f"handled: {command}"


def test_parse_directives_model():
    assert D.parse_directives("/model gpt-5 what's up") == ("what's up", "gpt-5")
    assert D.parse_directives("/model=claude summarize") == ("summarize", "claude")
    assert D.parse_directives("just a question") == ("just a question", None)


def test_clean_copilot_output_strips_trailer():
    raw = "pong\n\nChanges    +0 -0\nAI Credits 1.99 (5s)\nTokens     up 13.8k\n"
    assert D._clean_copilot_output(raw) == "pong"


def test_clean_copilot_output_strips_tool_blocks():
    raw = (
        "Here are your items.\n\n"
        "● Get reminders (shell)\n"
        "  │ osascript ...\n"
        "  └ 13 lines…\n\n"
        "1. First\n2. Second\n\n"
        "Tokens up 1k\n"
    )
    assert D._clean_copilot_output(raw) == "Here are your items.\n\n1. First\n2. Second"


def test_copilot_agent_build_args():
    a = D.CopilotAgent(default_model="auto", mcp_config="/cfg.json", copilot="/bin/copilot")
    args = a.build_args("hello", "gpt-5")
    assert args[:5] == ["/bin/copilot", "-p", "hello", "--model", "gpt-5"]
    assert "--allow-all-tools" in args
    assert "--additional-mcp-config" in args and "@/cfg.json" in args


def test_handle_uses_model_directive():
    seen = {}

    class CaptureAgent:
        def run(self, command, context):
            seen["command"] = command
            seen["model"] = context.get("model")
            return "ok"

    perms = acl.Permissions(owner="me@x")
    ev = {"event": "command", "text": "/model gpt-5 hi there", "sender": "me@x", "source": "self"}
    D._handle(ev, agent=CaptureAgent(), perms=perms, owner="me@x",
              send=lambda to, text: None, bot_tag="🤖")
    assert seen == {"command": "hi there", "model": "gpt-5"}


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

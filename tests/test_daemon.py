from macaroni import daemon as D


def test_build_plist_basic():
    p = D.build_plist("me@x", roni="/abs/roni")
    assert p["Label"] == D.LABEL
    assert p["ProgramArguments"] == ["/abs/roni", "serve", "--self", "me@x", "--mention", "@roni"]
    assert p["RunAtLoad"] is True
    assert p["KeepAlive"] is True
    assert p["StandardOutPath"].endswith("daemon.out.log")


def test_build_plist_with_agent_cmd():
    p = D.build_plist("me@x", mention="@roni", agent_cmd="llm -m gpt-5", roni="/abs/roni")
    assert "--agent-cmd" in p["ProgramArguments"]
    assert p["ProgramArguments"][-1] == "llm -m gpt-5"
    assert p["EnvironmentVariables"]["MACARONI_AGENT_CMD"] == "llm -m gpt-5"


def test_plist_path_uses_launch_agents():
    assert D.plist_path().endswith("Library/LaunchAgents/com.macaroni.listener.plist")

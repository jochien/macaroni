"""launchd daemon management — make the OS own the single canonical listener.

Installing the daemon writes a per-user LaunchAgent that runs ``roni serve`` at
login and keeps it alive. Combined with the single-instance lock, this means
exactly one listener runs, owned by launchd — no agent session needs to start its
own, which is the durable fix for the "two sessions racing" problem.
"""
from __future__ import annotations

import os
import plistlib
import subprocess
import sys

LABEL = "com.macaroni.listener"
HOME = os.path.expanduser(os.environ.get("MACARONI_HOME", "~/.macaroni"))
LAUNCH_AGENTS = os.path.expanduser("~/Library/LaunchAgents")


def plist_path() -> str:
    return os.path.join(LAUNCH_AGENTS, f"{LABEL}.plist")


def roni_path() -> str:
    """Absolute path to the installed ``roni`` console script."""
    candidate = os.path.join(os.path.dirname(sys.executable), "roni")
    return candidate if os.path.exists(candidate) else "roni"


def build_plist(
    self_handle: str,
    *,
    mention: str = "@roni",
    direct: bool = False,
    agent: str | None = None,
    model: str = "auto",
    with_tools: bool = False,
    agent_cmd: str | None = None,
    copilot: str | None = None,
    roni: str | None = None,
) -> dict:
    """Return the LaunchAgent definition as a dict (testable, serializable)."""
    roni = roni or roni_path()
    args = [roni, "serve", "--self", self_handle]
    if direct:
        args += ["--direct"]
    else:
        args += ["--mention", mention]
    if agent:
        args += ["--agent", agent]
    if agent == "copilot":
        args += ["--model", model]
        if with_tools:
            args += ["--with-tools"]
    if agent_cmd:
        args += ["--agent-cmd", agent_cmd]
    env = {"MACARONI_HOME": HOME}
    if agent_cmd:
        env["MACARONI_AGENT_CMD"] = agent_cmd
    if copilot:
        # launchd has a minimal PATH; hand the agent the absolute copilot path.
        env["MACARONI_COPILOT"] = copilot
    return {
        "Label": LABEL,
        "ProgramArguments": args,
        "RunAtLoad": True,
        "KeepAlive": True,
        "EnvironmentVariables": env,
        "StandardOutPath": os.path.join(HOME, "daemon.out.log"),
        "StandardErrorPath": os.path.join(HOME, "daemon.err.log"),
    }


def _launchctl(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["launchctl", *args], capture_output=True, text=True)


def install(self_handle: str, *, mention: str = "@roni", direct: bool = False,
            agent: str | None = None, model: str = "auto", with_tools: bool = False,
            agent_cmd: str | None = None, copilot: str | None = None) -> str:
    os.makedirs(LAUNCH_AGENTS, exist_ok=True)
    os.makedirs(HOME, exist_ok=True)
    path = plist_path()
    plist = build_plist(self_handle, mention=mention, direct=direct, agent=agent,
                        model=model, with_tools=with_tools, agent_cmd=agent_cmd,
                        copilot=copilot)
    with open(path, "wb") as fh:
        plistlib.dump(plist, fh)
    # Reload if already loaded, then load enabled.
    _launchctl("unload", path)
    result = _launchctl("load", "-w", path)
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "launchctl load failed")
    return path


def uninstall() -> bool:
    path = plist_path()
    if os.path.exists(path):
        _launchctl("unload", path)
        os.remove(path)
        return True
    return False


def status() -> str:
    if not os.path.exists(plist_path()):
        return "not installed"
    result = _launchctl("list", LABEL)
    if result.returncode != 0:
        return "installed, not loaded (run: roni daemon install)"
    return "installed and loaded:\n" + result.stdout.strip()

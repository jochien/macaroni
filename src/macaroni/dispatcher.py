"""The dispatcher — a long-running loop that turns @roni commands into sub-agent
runs, until you say stop.

This is the orchestrator/supervisor + workers pattern from docs/architecture.md:
the dispatcher owns the bridge (listen, dedup, ACL, routing, safety); each command
is handed to a short-lived **sub-agent** that does the work and produces a reply.
The dispatcher keeps listening — no re-arming.

A sub-agent is just an ``AgentRunner``: given the command text + context, return a
reply string. The default ``SubprocessAgent`` shells out to a configurable command
(your LLM CLI), so macaroni stays model-agnostic. ``EchoAgent`` makes ``roni serve``
runnable out of the box.
"""
from __future__ import annotations

import os
import subprocess
from concurrent.futures import ThreadPoolExecutor
from typing import Callable, Protocol

from . import acl
from . import messages as M
from . import watch as W

STOP_WORDS = {"stop", "stop listening", "stop it"}


class AgentRunner(Protocol):
    def run(self, command: str, context: dict) -> str: ...


class EchoAgent:
    """Default runner — confirms receipt. Replace with a real LLM via --agent-cmd."""

    def run(self, command: str, context: dict) -> str:
        return f"(no agent configured) received: {command}"


class SubprocessAgent:
    """Run a sub-agent as a subprocess. The command receives the task text on
    stdin and the context as MACARONI_* env vars, and prints the reply to stdout.

    Example agent-cmd:  `llm -m gpt-5` or a script that calls your model with the
    macaroni MCP tools attached.
    """

    def __init__(self, cmd: str, timeout: float = 120.0):
        self.cmd = cmd
        self.timeout = timeout

    def run(self, command: str, context: dict) -> str:
        env = dict(os.environ)
        for key in ("sender", "role", "chat_id", "source", "group"):
            env[f"MACARONI_{key.upper()}"] = str(context.get(key, ""))
        proc = subprocess.run(
            self.cmd, shell=True, input=command, capture_output=True,
            text=True, env=env, timeout=self.timeout,
        )
        if proc.returncode != 0:
            raise RuntimeError(proc.stderr.strip() or "agent command failed")
        return proc.stdout.strip()


def _reply_target(context: dict, owner: str, perms: acl.Permissions) -> str | None:
    """Who the reply goes to.

    - Owner commands always reply to the owner's self-thread, even when typed in
      someone else's chat (so we never message that third party by accident).
    - A whitelisted non-owner with ``send_self`` is replied to directly.
    - Otherwise: no reply.
    """
    sender = context.get("sender")
    if sender == owner:
        return owner
    if perms.can(sender, acl.SEND_SELF):
        return sender
    return None


def _handle(ev: dict, *, agent: AgentRunner, perms: acl.Permissions, owner: str,
            send: Callable[[str, str], None], bot_tag: str) -> None:
    target = _reply_target(ev, owner, perms)
    if not target:
        return
    try:
        reply = agent.run(ev["text"], ev)
    except Exception as exc:  # keep the dispatcher alive on a failing task
        reply = f"(agent error: {exc})"
    if reply:
        send(target, f"{bot_tag} {reply}".strip())


def serve(
    self_handle: str,
    *,
    mention: str | None = None,
    permissions: acl.Permissions | None = None,
    agent: AgentRunner | None = None,
    max_workers: int = 4,
    bot_tag: str = W.DEFAULT_BOT_TAG,
    send: Callable[[str, str], None] | None = None,
    on_event: Callable[[dict], None] | None = None,
    **listen_kwargs,
) -> None:
    """Listen continuously and dispatch each command to a sub-agent until a stop
    phrase (deactivate, or "stop") is received.

    ``listen_kwargs`` are passed to :func:`watch.iter_events` (e.g. ``reset``,
    ``interval``, ``activate``, ``deactivate``).
    """
    perms = permissions or acl.Permissions(owner=self_handle)
    agent = agent or EchoAgent()
    send = send or M.send_message
    owner = perms.owner or self_handle

    events = W.iter_events(
        self_handle, mention=mention, permissions=perms,
        bot_tag=bot_tag, once=False, **listen_kwargs,
    )
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        for ev in events:
            if on_event:
                on_event(ev)
            if ev["event"] == "deactivated":
                break
            if ev["event"] != "command":
                continue
            if ev["text"].strip().lower() in STOP_WORDS:
                break
            pool.submit(
                _handle, ev, agent=agent, perms=perms, owner=owner,
                send=send, bot_tag=bot_tag,
            )

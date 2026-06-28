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
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from typing import Callable, Protocol

from . import acl
from . import messages as M
from . import watch as W

STOP_WORDS = {"stop", "stop listening", "stop it"}

_MODEL_RE = re.compile(r"^/model[=\s]+(\S+)\s*", re.IGNORECASE)


def parse_directives(text: str) -> tuple[str, str | None]:
    """Pull a leading ``/model <name>`` directive off the command.

    Returns (command_without_directive, model_or_None). Lets a user pick the
    model per message, e.g. ``@roni /model gpt-5 summarize my day``.
    """
    text = text.strip()
    m = _MODEL_RE.match(text)
    if not m:
        return text, None
    return text[m.end():].strip(), m.group(1)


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


_COPILOT_TRAILER = re.compile(r"^(Changes|AI Credits|Tokens|Total duration)\b")
# Copilot renders tool calls as box-drawing blocks (● header, │ body, └ footer).
_COPILOT_TOOL_LINE = re.compile(r"^\s*[●│└┌├┤┬┴┼]")


def _clean_copilot_output(out: str) -> str:
    """Reduce Copilot CLI stdout to just the reply text.

    Drops the tool-execution display (● / │ / └ blocks), collapses blank runs,
    and removes the stats trailer (Changes / AI Credits / Tokens ...).
    """
    kept = [ln for ln in out.splitlines() if not _COPILOT_TOOL_LINE.match(ln)]
    cleaned: list[str] = []
    for ln in kept:
        if not ln.strip() and (not cleaned or not cleaned[-1].strip()):
            continue  # collapse consecutive blank lines
        cleaned.append(ln)
    while cleaned and (not cleaned[-1].strip() or _COPILOT_TRAILER.match(cleaned[-1].strip())):
        cleaned.pop()
    return "\n".join(cleaned).strip()


class CopilotAgent:
    """Run each command as a fresh, headless **GitHub Copilot CLI** agent session,
    with a selectable model. Optionally attach macaroni's MCP server so the agent
    can read/send messages itself.

    Model can be set per-message via ``/model <name>`` (see ``parse_directives``)
    or falls back to ``default_model`` (use "auto" to let Copilot choose).
    """

    def __init__(
        self,
        default_model: str = "auto",
        *,
        mcp_config: str | None = None,
        copilot: str = "copilot",
        cwd: str | None = None,
        timeout: float = 240.0,
    ):
        self.default_model = default_model
        self.mcp_config = mcp_config
        self.copilot = copilot
        self.cwd = cwd
        self.timeout = timeout

    def build_args(self, command: str, model: str) -> list[str]:
        args = [
            self.copilot, "-p", command, "--model", model,
            "--allow-all-tools", "--no-color", "--log-level", "error",
        ]
        if self.mcp_config:
            args += ["--additional-mcp-config", f"@{self.mcp_config}"]
        return args

    def run(self, command: str, context: dict) -> str:
        model = context.get("model") or self.default_model
        proc = subprocess.run(
            self.build_args(command, model), capture_output=True, text=True,
            timeout=self.timeout, cwd=self.cwd,
        )
        if proc.returncode != 0:
            raise RuntimeError(proc.stderr.strip() or "copilot failed")
        return _clean_copilot_output(proc.stdout) or "(no output)"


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
    command, model = parse_directives(ev.get("text", ""))
    context = dict(ev)
    context["model"] = model
    try:
        reply = agent.run(command, context)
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

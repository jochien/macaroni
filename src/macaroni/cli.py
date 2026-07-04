"""Macaroni command-line interface — `roni`.

The suite namespaces each macOS app as its own command group, so it grows
cleanly:

  roni messages send <recipient> <text>     Send a 1:1 iMessage.
  roni messages send-chat <chat> <text>     Send to a chat/group (everyone).
  roni messages recent [N]                  Show recent messages.
  roni messages thread <contact> [N]        Show a conversation with a contact.
  roni messages search <term> [N]           Search message text.
  roni messages context <chat> [N]          Recent messages in a chat/group.
  roni reminders list [--list L]            List open reminders.
  roni reminders add <text> [--list L] [--priority high|medium|low|none]
  roni reminders complete <name> [--list L] Mark a reminder completed.
  roni listen [opts]                         The iMessage bridge / control loop.
  roni serve [opts]                          Keep listening; sub-agent per command.
  roni stop                                  Stop the running listener/dispatcher.
  roni daemon <install|uninstall|status>     Run as a launchd background service.
  roni setup [--write] [--probe]             Check install & print client config.
  roni perms <list|allow|remove|show>        Whitelist + tiered permissions.

  (future: roni notes ..., roni calendar ...)

Reading needs Full Disk Access; sending needs Automation permission for Messages.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import signal
import sys

from . import messages as M
from . import reminders as R
from . import watch as W
from . import setup_doctor
from . import acl
from . import dispatcher
from . import lock
from . import daemon as daemon_mod
from . import skills


def _print_messages(msgs) -> None:
    for m in msgs:
        body = m.text.replace("\n", " ")
        print(f"{m.ts}  {m.who:>24}  {body[:80]}")


def _format_event(ev: dict) -> str:
    if ev["event"] == "command":
        src = ev.get("source")
        role = ev.get("role")
        bits = []
        if src and src != "self":
            bits.append(f"from {src}")
        if role and role != "owner":
            bits.append(f"role={role}")
        tag = f" ({', '.join(bits)})" if bits else ""
        return f"[{ev['ts']}] command{tag}: {ev['text']}"
    return f"[{ev.get('ts', '')}] {ev['event']}"


# --- messages app actions --------------------------------------------------- #
def cmd_msg_recent(args) -> int:
    _print_messages(M.recent(args.n))
    return 0


def cmd_msg_thread(args) -> int:
    _print_messages(M.thread(args.contact, args.n))
    return 0


def cmd_msg_search(args) -> int:
    _print_messages(M.search(args.term, args.n))
    return 0


def cmd_msg_context(args) -> int:
    msgs = M.context(args.chat, args.n)
    if not msgs:
        print(f"no messages found for chat {args.chat!r}", file=sys.stderr)
        return 1
    _print_messages(msgs)
    return 0


def cmd_msg_send(args) -> int:
    M.send_message(args.recipient, args.text)
    print(f"sent to {args.recipient}: {args.text}")
    return 0


def cmd_msg_send_chat(args) -> int:
    M.send_chat(args.chat, args.text)
    print(f"sent to chat {args.chat}: {args.text}")
    return 0


# --- reminders app actions -------------------------------------------------- #
_PRIORITY_MAP = {
    "none": R.PRIORITY_NONE,
    "high": R.PRIORITY_HIGH,
    "medium": R.PRIORITY_MEDIUM,
    "low": R.PRIORITY_LOW,
}


def cmd_reminders_list(args) -> int:
    items = R.list_reminders(args.list)
    if not items:
        print("(no open reminders)")
        return 0
    for item in items:
        print(f"• {item.name}")
    return 0


def cmd_reminders_add(args) -> int:
    priority = _PRIORITY_MAP[args.priority]
    reminder = R.add_reminder(args.text, list_name=args.list, priority=priority)
    print(f"added: {reminder.name}")
    return 0


def cmd_reminders_complete(args) -> int:
    reminder = R.complete_reminder(args.name, list_name=args.list)
    print(f"completed: {reminder.name}")
    return 0


# --- the bridge / control loop ---------------------------------------------- #
def cmd_listen(args) -> int:
    perms = (
        acl.Permissions(owner=args.self_handle)
        if args.no_acl
        else acl.Permissions.load_or_default(args.self_handle)
    )

    def _loop():
        events = W.iter_events(
            args.self_handle,
            mention=None if getattr(args, "direct", False) else args.mention,
            activate=args.activate,
            deactivate=args.deactivate,
            bot_tag=args.bot_tag,
            interval=args.interval,
            once=args.once,
            reset=args.reset,
            direct=getattr(args, "direct", False),
            permissions=perms,
        )
        for ev in events:
            print(json.dumps(ev) if args.json else _format_event(ev))
            sys.stdout.flush()

    if args.no_lock:
        _loop()
        return 0
    try:
        with lock.single_instance("listen"):
            _loop()
    except lock.AlreadyRunning as exc:
        print(f"{exc}. Stop it with 'roni stop', or pass --no-lock to override.",
              file=sys.stderr)
        return 1
    return 0


def cmd_setup(args) -> int:
    return setup_doctor.run(write=args.write, probe=args.probe)


def _copilot_mcp_config() -> str:
    """Write (and return the path to) a Copilot MCP config that exposes macaroni's
    messages tools, so a Copilot sub-agent can read/send messages itself."""
    home = os.path.expanduser(os.environ.get("MACARONI_HOME", "~/.macaroni"))
    os.makedirs(home, exist_ok=True)
    path = os.path.join(home, "copilot-mcp.json")
    cfg = {"mcpServers": {"macaroni": {"command": setup_doctor.server_command()}}}
    with open(path, "w") as fh:
        json.dump(cfg, fh, indent=2)
    return path


def _build_agent(args):
    """Pick the sub-agent from --agent / --agent-cmd. Returns (agent, description)."""
    agent_cmd = getattr(args, "agent_cmd", None) or os.environ.get("MACARONI_AGENT_CMD")
    choice = getattr(args, "agent", None) or ("subprocess" if agent_cmd else "echo")
    if choice == "copilot":
        mcp = _copilot_mcp_config() if getattr(args, "with_tools", False) else None
        copilot = os.environ.get("MACARONI_COPILOT") or shutil.which("copilot") or "copilot"
        agent_dir = skills.ensure_agent_dir()  # AGENTS.md skills loaded by Copilot
        agent = dispatcher.CopilotAgent(default_model=args.model, mcp_config=mcp,
                                        copilot=copilot, cwd=agent_dir)
        return agent, f"copilot (model={args.model}{', +tools' if mcp else ''}, +skills)"
    if choice == "subprocess" and agent_cmd:
        return dispatcher.SubprocessAgent(agent_cmd), f"subprocess: {agent_cmd}"
    return dispatcher.EchoAgent(), "echo (no agent configured)"


def cmd_serve(args) -> int:
    perms = (
        acl.Permissions(owner=args.self_handle)
        if args.no_acl
        else acl.Permissions.load_or_default(args.self_handle)
    )
    agent, kind = _build_agent(args)
    print(f"\U0001F35D roni serve — listening; sub-agent = {kind}", file=sys.stderr)
    print("   say 'turn off imessage listening' or '@roni stop' to stop.", file=sys.stderr)

    def _log(ev: dict) -> None:
        if ev["event"] == "command":
            who = ev.get("source")
            tag = f" (from {who})" if who and who != "self" else ""
            print(f"→ dispatch{tag}: {ev['text']}", file=sys.stderr)
        else:
            print(f"— {ev['event']}", file=sys.stderr)
        sys.stderr.flush()

    def _run():
        dispatcher.serve(
            args.self_handle,
            mention=None if getattr(args, "direct", False) else args.mention,
            permissions=perms,
            agent=agent,
            max_workers=args.max_workers,
            bot_tag=args.bot_tag,
            interval=args.interval,
            reset=args.reset,
            direct=getattr(args, "direct", False),
            on_event=_log,
        )

    try:
        if args.no_lock:
            _run()
        else:
            with lock.single_instance("listen"):
                _run()
    except lock.AlreadyRunning as exc:
        print(f"{exc}. Stop it with 'roni stop', or pass --no-lock to override.",
              file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nstopped.", file=sys.stderr)
    return 0


def cmd_stop(args) -> int:
    pid = lock.is_running("listen")
    if not pid:
        print("no running macaroni listener")
        return 0
    os.kill(pid, signal.SIGTERM)
    print(f"stopped macaroni listener (pid {pid})")
    return 0


def cmd_daemon(args) -> int:
    def _opts() -> dict:
        agent = getattr(args, "agent", None)
        return dict(
            mention=getattr(args, "mention", "@roni"),
            direct=getattr(args, "direct", False),
            agent=agent,
            model=getattr(args, "model", "auto"),
            with_tools=getattr(args, "with_tools", False),
            agent_cmd=getattr(args, "agent_cmd", None),
            copilot=shutil.which("copilot") if agent == "copilot" else None,
        )

    if args.daemon_action == "install":
        path = daemon_mod.install(args.self_handle, **_opts())
        print(f"installed and loaded LaunchAgent:\n  {path}")
        print("It runs `roni serve` at login and restarts if it exits.")
        print("Grant the python interpreter Full Disk Access if reads fail.")
    elif args.daemon_action == "uninstall":
        print("uninstalled" if daemon_mod.uninstall() else "was not installed")
    elif args.daemon_action == "status":
        print(daemon_mod.status())
    elif args.daemon_action == "restart":
        daemon_mod.uninstall()
        path = daemon_mod.install(args.self_handle, **_opts())
        print(f"restarted: {path}")
    return 0


# --- permissions ------------------------------------------------------------ #
def _load_perms(owner: str | None) -> acl.Permissions:
    return acl.Permissions.load_or_default(owner or "")


def cmd_perms_list(args) -> int:
    p = _load_perms(args.owner)
    print(f"owner: {p.owner or '(unset — pass --owner or set in config)'}")
    print(f"default role: {p.default_role}")
    print("roles:")
    for role, caps in p.roles.items():
        print(f"  {role}: {', '.join(caps) if caps else '(none)'}")
    print("people:")
    if not p.people:
        print("  (none whitelisted — only the owner can command)")
    for handle, role in p.people.items():
        print(f"  {handle}: {role}")
    return 0


def cmd_perms_allow(args) -> int:
    p = _load_perms(args.owner)
    if args.role not in p.roles:
        print(f"unknown role {args.role!r}; choose from: {', '.join(p.roles)}", file=sys.stderr)
        return 2
    if not p.owner:
        print("set an owner first: roni perms set-owner <handle>", file=sys.stderr)
        return 2
    p.people[args.handle] = args.role
    p.save()
    print(f"granted {args.handle} role '{args.role}'")
    return 0


def cmd_perms_remove(args) -> int:
    p = _load_perms(args.owner)
    if p.people.pop(args.handle, None) is None:
        print(f"{args.handle} was not whitelisted")
        return 0
    p.save()
    print(f"removed {args.handle}")
    return 0


def cmd_perms_set_owner(args) -> int:
    p = _load_perms(args.handle)
    p.owner = args.handle
    p.save()
    print(f"owner set to {args.handle}")
    return 0


def cmd_perms_show(args) -> int:
    p = _load_perms(args.owner)
    print(f"{args.handle}: role={p.role_for(args.handle)} "
          f"capabilities={sorted(p.caps_for(args.handle)) or '(none)'}")
    return 0


def _add_perms(sub) -> None:
    pp = sub.add_parser("perms", help="Manage who may command the agent (whitelist + tiers)")
    psub = pp.add_subparsers(dest="perm_action", required=True)

    s = psub.add_parser("list", help="Show roles and the whitelist")
    s.add_argument("--owner", default=None)
    s.set_defaults(func=cmd_perms_list)

    s = psub.add_parser("set-owner", help="Set the owner handle (full access)")
    s.add_argument("handle")
    s.set_defaults(func=cmd_perms_set_owner)

    s = psub.add_parser("allow", help="Whitelist a handle with a role")
    s.add_argument("handle")
    s.add_argument("role", help="e.g. trusted | limited")
    s.add_argument("--owner", default=None)
    s.set_defaults(func=cmd_perms_allow)

    s = psub.add_parser("remove", help="Remove a handle from the whitelist")
    s.add_argument("handle")
    s.add_argument("--owner", default=None)
    s.set_defaults(func=cmd_perms_remove)

    s = psub.add_parser("show", help="Show the resolved role/capabilities for a handle")
    s.add_argument("handle")
    s.add_argument("--owner", default=None)
    s.set_defaults(func=cmd_perms_show)


def _add_messages(sub) -> None:
    mp = sub.add_parser("messages", help="macOS Messages (iMessage)")
    msub = mp.add_subparsers(dest="action", required=True)

    s = msub.add_parser("send", help="Send a 1:1 iMessage")
    s.add_argument("recipient")
    s.add_argument("text")
    s.set_defaults(func=cmd_msg_send)

    s = msub.add_parser("send-chat", help="Send to a chat/group (everyone)")
    s.add_argument("chat")
    s.add_argument("text")
    s.set_defaults(func=cmd_msg_send_chat)

    s = msub.add_parser("recent", help="Show recent messages")
    s.add_argument("n", nargs="?", type=int, default=15)
    s.set_defaults(func=cmd_msg_recent)

    s = msub.add_parser("thread", help="Show a conversation with a contact")
    s.add_argument("contact")
    s.add_argument("n", nargs="?", type=int, default=20)
    s.set_defaults(func=cmd_msg_thread)

    s = msub.add_parser("search", help="Search message text")
    s.add_argument("term")
    s.add_argument("n", nargs="?", type=int, default=20)
    s.set_defaults(func=cmd_msg_search)

    s = msub.add_parser("context", help="Recent messages in a specific chat/group")
    s.add_argument("chat")
    s.add_argument("n", nargs="?", type=int, default=20)
    s.set_defaults(func=cmd_msg_context)


def _add_reminders(sub) -> None:
    rp = sub.add_parser("reminders", help="Apple Reminders")
    rsub = rp.add_subparsers(dest="action", required=True)

    s = rsub.add_parser("list", help="List open reminders")
    s.add_argument("--list", dest="list", default=R.DEFAULT_LIST,
                   help=f"Reminders list name (default: {R.DEFAULT_LIST})")
    s.set_defaults(func=cmd_reminders_list)

    s = rsub.add_parser("add", help="Add a new reminder")
    s.add_argument("text", help="Reminder text")
    s.add_argument("--list", dest="list", default=R.DEFAULT_LIST,
                   help=f"Reminders list name (default: {R.DEFAULT_LIST})")
    s.add_argument("--priority", choices=["none", "high", "medium", "low"],
                   default="none", help="Priority (default: none)")
    s.set_defaults(func=cmd_reminders_add)

    s = rsub.add_parser("complete", help="Mark a reminder as completed")
    s.add_argument("name", help="Exact reminder name to complete")
    s.add_argument("--list", dest="list", default=R.DEFAULT_LIST,
                   help=f"Reminders list name (default: {R.DEFAULT_LIST})")
    s.set_defaults(func=cmd_reminders_complete)


def _add_listen(sub) -> None:
    s = sub.add_parser("listen", help="Run the iMessage bridge / control loop")
    s.add_argument("--self", dest="self_handle", required=True,
                   help="Your own Apple ID email or phone (scopes the self-thread)")
    s.add_argument("--mention", default=None,
                   help="Only treat messages containing this token as commands (e.g. @roni)")
    s.add_argument("--direct", action="store_true",
                   help="Dedicated-identity mode: every owner message is a command "
                        "(no @mention/activation). Run as the agent's own Apple ID, "
                        "with --self = the owner's handle.")
    s.add_argument("--activate", default=W.DEFAULT_ACTIVATE)
    s.add_argument("--deactivate", default=W.DEFAULT_DEACTIVATE)
    s.add_argument("--bot-tag", dest="bot_tag", default=W.DEFAULT_BOT_TAG)
    s.add_argument("--interval", type=float, default=3.0)
    s.add_argument("--once", action="store_true", help="Exit after the first event")
    s.add_argument("--reset", action="store_true", help="Start fresh from now")
    s.add_argument("--json", action="store_true", help="Emit JSON events")
    s.add_argument("--no-acl", action="store_true",
                   help="Ignore the permissions file; owner-only (just you)")
    s.add_argument("--no-lock", action="store_true",
                   help="Skip the single-instance lock (not recommended)")
    s.set_defaults(func=cmd_listen)


def _add_serve(sub) -> None:
    s = sub.add_parser("serve", help="Keep listening; run a sub-agent per command")
    s.add_argument("--self", dest="self_handle", required=True,
                   help="Your own Apple ID email or phone (scopes the self-thread)")
    s.add_argument("--mention", default="@roni",
                   help="Mention token that marks a command (default @roni)")
    s.add_argument("--direct", action="store_true",
                   help="Dedicated-identity mode: every owner message is a command "
                        "(no @mention). Use when running as the agent's own Apple ID.")
    s.add_argument("--agent", choices=["echo", "copilot", "subprocess"], default=None,
                   help="Sub-agent: copilot (GitHub Copilot CLI), subprocess (--agent-cmd), or echo")
    s.add_argument("--model", default="auto",
                   help="Default model for the copilot agent (override per-message with /model)")
    s.add_argument("--with-tools", dest="with_tools", action="store_true",
                   help="Attach macaroni's MCP tools to the copilot agent")
    s.add_argument("--agent-cmd", dest="agent_cmd", default=None,
                   help="Shell command for a subprocess sub-agent (task on stdin -> reply on stdout). "
                        "Defaults to MACARONI_AGENT_CMD, else a built-in echo agent.")
    s.add_argument("--max-workers", dest="max_workers", type=int, default=4)
    s.add_argument("--bot-tag", dest="bot_tag", default=W.DEFAULT_BOT_TAG)
    s.add_argument("--interval", type=float, default=3.0)
    s.add_argument("--reset", action="store_true", help="Start fresh from now")
    s.add_argument("--no-acl", action="store_true",
                   help="Ignore the permissions file; owner-only (just you)")
    s.add_argument("--no-lock", action="store_true",
                   help="Skip the single-instance lock (not recommended)")
    s.set_defaults(func=cmd_serve)


def _add_stop(sub) -> None:
    s = sub.add_parser("stop", help="Stop the running listener/dispatcher")
    s.set_defaults(func=cmd_stop)


def _add_daemon(sub) -> None:
    dp = sub.add_parser("daemon", help="Run the listener as a launchd background service")
    dsub = dp.add_subparsers(dest="daemon_action", required=True)
    for action in ("install", "restart"):
        s = dsub.add_parser(action, help=f"{action} the launchd daemon")
        s.add_argument("--self", dest="self_handle", required=True,
                       help="Your own Apple ID email or phone")
        s.add_argument("--mention", default="@roni")
        s.add_argument("--direct", action="store_true",
                       help="Dedicated-identity mode (no @mention; --self = owner handle)")
        s.add_argument("--agent", choices=["echo", "copilot", "subprocess"], default=None,
                       help="Sub-agent: copilot, subprocess (--agent-cmd), or echo")
        s.add_argument("--model", default="auto", help="Default model for the copilot agent")
        s.add_argument("--with-tools", dest="with_tools", action="store_true",
                       help="Attach macaroni's MCP tools to the copilot agent")
        s.add_argument("--agent-cmd", dest="agent_cmd", default=None,
                       help="Sub-agent command (else MACARONI_AGENT_CMD / echo)")
        s.set_defaults(func=cmd_daemon)
    for action in ("uninstall", "status"):
        s = dsub.add_parser(action, help=f"{action} the launchd daemon")
        s.set_defaults(func=cmd_daemon)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="roni", description="Macaroni — your Mac, at your command.")
    sub = p.add_subparsers(dest="app", required=True)
    _add_messages(sub)
    _add_reminders(sub)
    _add_listen(sub)
    _add_serve(sub)
    _add_stop(sub)
    _add_daemon(sub)
    _add_perms(sub)

    s = sub.add_parser("setup", help="Check the install and print client config")
    s.add_argument("--write", action="store_true",
                   help="Write the MCP config into detected clients (backs up existing)")
    s.add_argument("--probe", action="store_true",
                   help="Actively test Messages automation (may show a permission dialog)")
    s.set_defaults(func=cmd_setup)

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except (FileNotFoundError, M.PermissionError_, RuntimeError) as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

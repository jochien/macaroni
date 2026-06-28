"""Macaroni command-line interface — `roni`.

The suite namespaces each macOS app as its own command group, so it grows
cleanly:

  roni messages send <recipient> <text>     Send a 1:1 iMessage.
  roni messages send-chat <chat> <text>     Send to a chat/group (everyone).
  roni messages recent [N]                  Show recent messages.
  roni messages thread <contact> [N]        Show a conversation with a contact.
  roni messages search <term> [N]           Search message text.
  roni messages context <chat> [N]          Recent messages in a chat/group.
  roni listen [opts]                         The iMessage bridge / control loop.
  roni setup [--write] [--probe]             Check install & print client config.

  (future: roni reminders ..., roni notes ..., roni calendar ...)

Reading needs Full Disk Access; sending needs Automation permission for Messages.
"""
from __future__ import annotations

import argparse
import json
import sys

from . import messages as M
from . import watch as W
from . import setup_doctor


def _print_messages(msgs) -> None:
    for m in msgs:
        body = m.text.replace("\n", " ")
        print(f"{m.ts}  {m.who:>24}  {body[:80]}")


def _format_event(ev: dict) -> str:
    if ev["event"] == "command":
        src = ev.get("source")
        tag = f" (from {src})" if src and src != "self" else ""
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


# --- the bridge / control loop ---------------------------------------------- #
def cmd_listen(args) -> int:
    events = W.iter_events(
        args.self_handle,
        mention=args.mention,
        activate=args.activate,
        deactivate=args.deactivate,
        bot_tag=args.bot_tag,
        interval=args.interval,
        once=args.once,
        reset=args.reset,
    )
    for ev in events:
        print(json.dumps(ev) if args.json else _format_event(ev))
        sys.stdout.flush()
    return 0


def cmd_setup(args) -> int:
    return setup_doctor.run(write=args.write, probe=args.probe)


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


def _add_listen(sub) -> None:
    s = sub.add_parser("listen", help="Run the iMessage bridge / control loop")
    s.add_argument("--self", dest="self_handle", required=True,
                   help="Your own Apple ID email or phone (scopes the self-thread)")
    s.add_argument("--mention", default=None,
                   help="Only treat messages containing this token as commands (e.g. @roni)")
    s.add_argument("--activate", default=W.DEFAULT_ACTIVATE)
    s.add_argument("--deactivate", default=W.DEFAULT_DEACTIVATE)
    s.add_argument("--bot-tag", dest="bot_tag", default=W.DEFAULT_BOT_TAG)
    s.add_argument("--interval", type=float, default=3.0)
    s.add_argument("--once", action="store_true", help="Exit after the first event")
    s.add_argument("--reset", action="store_true", help="Start fresh from now")
    s.add_argument("--json", action="store_true", help="Emit JSON events")
    s.set_defaults(func=cmd_listen)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="roni", description="Macaroni — your Mac, at your command.")
    sub = p.add_subparsers(dest="app", required=True)
    _add_messages(sub)
    _add_listen(sub)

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

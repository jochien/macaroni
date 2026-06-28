"""macommander command-line interface.

Subcommands:
  send <recipient> <text>        Send a 1:1 iMessage.
  send-chat <chat> <text>        Send to a chat/group (posts to everyone).
  recent [N]                     Show the N most recent messages.
  thread <contact> [N]           Show the last N messages with a contact.
  search <term> [N]              Search message text.
  context <chat> [N]             Recent messages in a specific chat/group.
  watch [opts]                   Run the iMessage control loop (see --help).

Reading needs Full Disk Access; sending needs Automation permission for Messages.
"""
from __future__ import annotations

import argparse
import json
import sys

from . import messages as M
from . import watch as W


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


def cmd_recent(args) -> int:
    _print_messages(M.recent(args.n))
    return 0


def cmd_thread(args) -> int:
    _print_messages(M.thread(args.contact, args.n))
    return 0


def cmd_search(args) -> int:
    _print_messages(M.search(args.term, args.n))
    return 0


def cmd_context(args) -> int:
    msgs = M.context(args.chat, args.n)
    if not msgs:
        print(f"no messages found for chat {args.chat!r}", file=sys.stderr)
        return 1
    _print_messages(msgs)
    return 0


def cmd_send(args) -> int:
    M.send_message(args.recipient, args.text)
    print(f"sent to {args.recipient}: {args.text}")
    return 0


def cmd_send_chat(args) -> int:
    M.send_chat(args.chat, args.text)
    print(f"sent to chat {args.chat}: {args.text}")
    return 0


def cmd_watch(args) -> int:
    if not args.self_handle:
        print(
            "watch: --self HANDLE is required (your own Apple ID email or phone). "
            "It scopes listening to the chat where you message yourself.",
            file=sys.stderr,
        )
        return 2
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


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="macommander", description="Pipe macOS Messages to AI agents.")
    sub = p.add_subparsers(dest="command", required=True)

    s = sub.add_parser("send", help="Send a 1:1 iMessage")
    s.add_argument("recipient")
    s.add_argument("text")
    s.set_defaults(func=cmd_send)

    s = sub.add_parser("send-chat", help="Send to a chat/group (everyone)")
    s.add_argument("chat")
    s.add_argument("text")
    s.set_defaults(func=cmd_send_chat)

    s = sub.add_parser("recent", help="Show recent messages")
    s.add_argument("n", nargs="?", type=int, default=15)
    s.set_defaults(func=cmd_recent)

    s = sub.add_parser("thread", help="Show a conversation with a contact")
    s.add_argument("contact")
    s.add_argument("n", nargs="?", type=int, default=20)
    s.set_defaults(func=cmd_thread)

    s = sub.add_parser("search", help="Search message text")
    s.add_argument("term")
    s.add_argument("n", nargs="?", type=int, default=20)
    s.set_defaults(func=cmd_search)

    s = sub.add_parser("context", help="Recent messages in a specific chat/group")
    s.add_argument("chat")
    s.add_argument("n", nargs="?", type=int, default=20)
    s.set_defaults(func=cmd_context)

    s = sub.add_parser("watch", help="Run the iMessage control loop")
    s.add_argument("--self", dest="self_handle", required=True,
                   help="Your own Apple ID email or phone (scopes the self-thread)")
    s.add_argument("--mention", default=None,
                   help="Only treat messages containing this token as commands (e.g. @mjc)")
    s.add_argument("--activate", default=W.DEFAULT_ACTIVATE)
    s.add_argument("--deactivate", default=W.DEFAULT_DEACTIVATE)
    s.add_argument("--bot-tag", dest="bot_tag", default=W.DEFAULT_BOT_TAG)
    s.add_argument("--interval", type=float, default=3.0)
    s.add_argument("--once", action="store_true", help="Exit after the first event")
    s.add_argument("--reset", action="store_true", help="Start fresh from now")
    s.add_argument("--json", action="store_true", help="Emit JSON events")
    s.set_defaults(func=cmd_watch)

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

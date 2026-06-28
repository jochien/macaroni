# The iMessage control loop

Drive an AI agent from your phone by texting **yourself**. The agent watches your
self-thread (and, with a mention token, your `@you` lines anywhere), acts on each
command, and replies privately.

## Quick start

```bash
macommander watch --once --reset --json \
  --self "you@icloud.com" --mention "@me"
```

- `--self` scopes listening to the chat where you message yourself.
- `--mention "@me"` means only messages containing `@me` are commands (token
  stripped); everything else you text yourself is ignored.
- `--once` emits one event then exits; `--reset` starts from "now"; `--json` emits
  machine-readable events.

## Events

```json
{"event": "activated"}
{"event": "command", "text": "...", "source": "self|<group>", "chat_id": null, "group": false}
{"event": "deactivated"}
```

State (`cursor`, `active`) is persisted under `~/.macommander/watch_state.json`, so
each `--once` call resumes where the previous one stopped. That is what lets an
agent drive the loop **one turn at a time**.

## Agent loop pattern

1. Run `macommander watch --once --reset --json --self <handle> --mention "@me"`.
   It blocks until your next `@me` message, prints one event, and exits.
2. On `command`:
   - Do the work.
   - Reply with `macommander send <handle> "🤖 <result>"`.
     (The 🤖 prefix is the **bot tag** — the watcher skips any message containing
     it, so the agent never reacts to its own replies.)
3. Re-run the watch command (without `--reset`) and repeat.
4. Text `turn off imessage listening` (or omit `--mention` and use that phrase) to
   stop.

## Group chats

With `--mention`, an `@me` written **in a group chat** is picked up too. Only *your*
mention line is read — never other people's messages or the surrounding
conversation. The event includes the group's `chat_id` and `group: true`.

- To read group context (everyone's recent messages), the agent calls
  `macommander context <chat_id>` — **only when you ask it to**.
- To reply to the whole group, the agent calls
  `macommander send-chat <chat_id> "<text>"` — this messages everyone, so the agent
  must confirm the exact text with you first. By default it replies only to you.

## Two listening modes

| Mode | Trigger | Scope | Best for |
|---|---|---|---|
| Mention (recommended) | `--mention "@me"` | all chats, your `@me` lines | precise, private control |
| Session | `turn on/off imessage listening` | self-thread only | hands-free dictation bursts |

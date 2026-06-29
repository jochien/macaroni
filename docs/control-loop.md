# The iMessage control loop (the bridge)

Drive an AI agent from your phone by texting **yourself**. The agent watches your
self-thread (and, with a mention token, your `@roni` lines anywhere), acts on each
command, and replies privately.

> This page covers the **single-Mac (`--mention`)** flow. On a dedicated agent Mac
> you text the agent's own contact and pass `--direct` (no token; every owner
> message is a command) — see [deployment.md](deployment.md).

## Quick start

```bash
roni listen --once --reset --json \
  --self "you@icloud.com" --mention "@roni"
```

- `--self` scopes listening to the chat where you message yourself.
- `--mention "@roni"` means only messages containing `@roni` are commands (token
  stripped); everything else you text yourself is ignored.
- `--once` emits one event then exits; `--reset` starts from "now"; `--json` emits
  machine-readable events.

## Events

```json
{"event": "activated"}
{"event": "command", "text": "...", "source": "self|<group>", "chat_id": null, "group": false}
{"event": "deactivated"}
```

State (`cursor`, `active`) is persisted under `~/.macaroni/watch_state.json`, so
each `--once` call resumes where the previous one stopped. That is what lets an
agent drive the loop **one turn at a time**.

## Agent loop pattern

1. Run `roni listen --once --reset --json --self <handle> --mention "@roni"`.
   It blocks until your next `@roni` message, prints one event, and exits.
2. On `command`:
   - Do the work.
   - Reply with `roni messages send <handle> "\U0001F916 <result>"`.
     (The 🤖 prefix is the **bot tag** — the watcher skips any message containing
     it, so the agent never reacts to its own replies.)
3. Re-run the listen command (without `--reset`) and repeat.
4. Text `turn off imessage listening` (or omit `--mention` and use that phrase) to
   stop.

## Group chats

With `--mention`, an `@me` written **in a group chat** is picked up too. Only *your*
mention line is read — never other people's messages or the surrounding
conversation. The event includes the group's `chat_id` and `group: true`.

- To read group context (everyone's recent messages), the agent calls
  `roni messages context <chat_id>` — **only when you ask it to**.
- To reply to the whole group, the agent calls
  `roni messages send-chat <chat_id> "<text>"` — this messages everyone, so the
  agent must confirm the exact text with you first. By default it replies only to
  you.

## Two listening modes

| Mode | Trigger | Scope | Best for |
|---|---|---|---|
| Mention (recommended) | `--mention "@roni"` | all chats, your `@roni` lines | precise, private control |
| Session | `turn on/off imessage listening` | self-thread only | hands-free dictation bursts |

## Autonomous: `roni serve` (dispatcher + sub-agents)

`roni listen` emits events for an external agent to handle (and re-arm). `roni serve`
instead **keeps listening** and runs a **sub-agent per command**, replying
automatically — until you text `turn off imessage listening` or `@roni stop`.

```bash
# built-in echo agent (runnable demo)
roni serve --self "you@icloud.com" --mention "@roni"

# real intelligence: point the sub-agent at your LLM CLI
roni serve --self "you@icloud.com" --agent-cmd "llm -m gpt-5"
# or: export MACARONI_AGENT_CMD="my-agent"
```

The sub-agent receives the task on **stdin** and context as `MACARONI_SENDER`,
`MACARONI_ROLE`, `MACARONI_CHAT_ID`, `MACARONI_SOURCE`, `MACARONI_GROUP` env vars,
and prints the reply to **stdout**. Commands run **concurrently** (`--max-workers`),
are **ACL-gated**, and replies route safely (owner → your self-thread; a
whitelisted person → only them). See [architecture.md](architecture.md).

### Copilot sub-agent (model-selectable)

Use the **GitHub Copilot CLI** as the sub-agent — each `@roni` runs as a fresh
headless Copilot session, with a model you choose:

```bash
roni serve --self "you@icloud.com" --mention "@roni" --agent copilot --model auto
roni serve … --agent copilot --model gpt-5 --with-tools   # attach macaroni MCP tools
```

- Pick the model **per message** with a directive: `@roni /model gpt-5 what's my day look like?`
  (falls back to `--model`, default `auto`).
- `--with-tools` attaches macaroni's MCP server so the agent can read/send messages itself.
- Requires the `copilot` CLI installed and signed in. For the launchd daemon, the
  absolute path is passed via `MACARONI_COPILOT` (launchd has a minimal PATH).

Verified end-to-end: an `@roni` produced a real model answer back over iMessage.

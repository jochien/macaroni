# Macaroni Architecture

Macaroni is **one core with many surfaces**: a single Python library wraps each
macOS app, and three front-ends expose it — an MCP server, a CLI, and the iMessage
control loop. This doc explains how those fit together today and where the
**dispatcher + sub-agents** design takes the control loop next.

## One core, three surfaces

```mermaid
graph LR
  subgraph clients[AI clients]
    C[Claude Desktop]
    G[ChatGPT / OpenAI]
    V[VS Code Copilot]
  end

  subgraph mac[macaroni · local on your Mac]
    MCP[MCP server<br/>roni-mcp · stdio]
    CLI[CLI<br/>roni messages …]
    LOOP[Control loop<br/>roni listen]
    CORE[(core library<br/>messages.py · …)]
    MCP --> CORE
    CLI --> CORE
    LOOP --> CORE
  end

  C & G & V -->|spawn locally| MCP
  CORE --> DB[(chat.db · read-only)]
  CORE --> APPS[Messages.app · Reminders · …<br/>via AppleScript]
```

**Principles**
1. **Local-first & private** — runs on the user's Mac; least-privilege reads.
2. **One core, three surfaces** — MCP / CLI / loop all call the same module.
3. **Suite-consistent** — every app is `roni <app> <action>` and `<app>_<action>` MCP tools.
4. **Confirm before it affects other people.**

## How the files connect (module map)

Every surface funnels into one core (`messages.py`). `cli.py` is the hub that wires
the building blocks together; `watch.py`/`dispatcher.py` are the loop; `acl`,
`lock`, `skills`, `daemon` are leaf modules with no internal deps.

```mermaid
graph TD
  subgraph entry[Entry points]
    RONI([roni]):::ep
    RMCP([roni-mcp]):::ep
  end

  RONI --> CLI[cli.py]
  RMCP --> MCP[mcp_server.py]

  subgraph surfaces[Surfaces]
    CLI
    MCP
    SETUP[setup_doctor.py]
  end

  subgraph loop[Control loop]
    WATCH[watch.py]
    DISP[dispatcher.py]
  end

  subgraph blocks[Building blocks]
    ACL[acl.py]
    LOCK[lock.py]
    SKILLS[skills.py]
    DAEMON[daemon.py]
  end

  CORE[(messages.py · core)]

  CLI --> WATCH & DISP & ACL & LOCK & SKILLS & DAEMON & SETUP & CORE
  DISP --> WATCH & ACL & CORE
  WATCH --> ACL & CORE
  MCP --> CORE
  SETUP --> CORE
  CORE --> DB[(chat.db · read-only)]
  CORE --> APPS[Messages / Reminders / … via AppleScript]

  classDef ep fill:#ffe9b3,stroke:#d9a300;
```

| Module | Role |
|---|---|
| `messages.py` | **Core** — read `chat.db` + send via AppleScript; `Message` dataclass |
| `cli.py` | The `roni` CLI — wires everything together (the hub) |
| `mcp_server.py` | MCP server (`roni-mcp`) — `messages_*` tools |
| `watch.py` | Listen loop — reads commands, dedup, modes (mention / direct / session) |
| `dispatcher.py` | `roni serve` — sub-agent per command (`Echo/Subprocess/CopilotAgent`) |
| `acl.py` | Permissions (owner/trusted/limited/blocked) |
| `lock.py` | Single-instance lock (`roni stop`) |
| `skills.py` | Materializes the sub-agent's runtime `AGENTS.md` |
| `daemon.py` | launchd LaunchAgent (`roni daemon …`) |
| `setup_doctor.py` | `roni setup` — install/permissions doctor |

## Two `AGENTS.md` files (build-time vs runtime)

A common point of confusion: there are **two** `AGENTS.md` files, for different
audiences. The one at the repo root teaches an agent (or person) **building
macaroni**. `skills.py` *generates* a second one that teaches the short-lived
Copilot **sub-agent** answering each `@roni` command (Reminders list is "To-Dos",
keep replies SMS-short, confirm before third-party sends, etc.).

```mermaid
graph LR
  REPO[repo-root AGENTS.md<br/>build-time · how to build macaroni] -.-> DEVAGENT[You / Copilot<br/>working in the repo]
  SKILLS[skills.py] -->|materializes| RUNTIME[~/.macaroni/agent/AGENTS.md<br/>runtime skills]
  RUNTIME --> SUBAGENT[Copilot sub-agent<br/>answers @roni]
  SUBAGENT --> APPS[Reminders / Calendar / Notes …]
```

## Deployment models (who the agent is)

The same loop runs two ways (see [deployment.md](deployment.md)):
- **Dedicated identity (`--direct`)** — the agent runs on its *own* Mac/Apple ID
  (e.g. `stormclaw`); you text its contact, replies are genuinely incoming. Every
  owner message is a command (no token).
- **Single Mac (`--mention`)** — runs on your Mac; you text *yourself* `@roni …`.

```mermaid
graph LR
  subgraph A[Dedicated agent Mac: stormclaw]
    SERVE[roni serve --direct<br/>--agent copilot]
    COREA[(messages.py)]
    CLIAGENT[GitHub Copilot CLI<br/>+ skills + MCP tools]
    SERVE --> COREA
    SERVE --> CLIAGENT
  end
  PHONE[📱 You] -->|iMessage to stormclaw| COREA
  COREA -->|reply from stormclaw → incoming| PHONE
  CLIAGENT --> MACAPPS[Reminders / Calendar / Notes / shell]
```



## The control loop today (agent-attached)

`roni listen` watches for the messages you send yourself (or, with `--mention`, your
`@roni` lines anywhere) and emits a command event. Today an **external agent** (e.g.
Claude in a VS Code session) consumes those events, does the work, and replies.

Because an agent runs in discrete turns, it uses `listen --once`: the loop exits
after one event so the agent can act and reply, then **re-arms** by running it again.
A persisted cursor (`~/.macaroni/watch_state.json`) makes each hand-off seamless.

```mermaid
sequenceDiagram
  participant U as 📱 You
  participant L as roni listen --once
  participant A as Agent (Claude)
  U->>L: text "@roni …"
  L-->>A: {event: command, …}  (then exits)
  A->>A: do the work (tools)
  A-->>U: 🤖 reply (roni messages send)
  A->>L: re-arm (run --once again)
```

This works, but the agent must babysit the loop, can only do one thing at a time,
and can't choose a model per task.

## Target: dispatcher + sub-agents

A single long-running **dispatcher** owns the bridge; each command is handed to a
short-lived **sub-agent** that does the work and replies. This is the classic
orchestrator/supervisor + workers pattern.

```mermaid
graph TD
  U[📱 You text @roni …] --> D[Dispatcher<br/>long-running daemon · launchd]

  subgraph D_resp[Dispatcher owns]
    direction LR
    LISTEN[listen + dedup]
    ROUTE[route + sessions]
    SAFE[safety policy]
  end
  D --- D_resp

  D -->|spawn per command| W1[Sub-agent A<br/>model: gpt-5]
  D -->|spawn per command| W2[Sub-agent B<br/>model: claude]
  D -->|spawn per command| W3[Sub-agent C<br/>model: …]

  W1 --> T[(macaroni MCP tools)]
  W2 --> T
  W3 --> T
  T --> CORE[(core library)]
  CORE --> APPS[macOS apps]

  W1 -->|🤖 reply| U
  W2 -->|🤖 reply| U
  W3 -->|🤖 reply| U
```

### Responsibilities

| Component | Owns | Deliberately does NOT |
|---|---|---|
| **Dispatcher** | iMessage bridge, dedup, cursor/state, routing to sessions, model selection, **safety policy** (confirm-before-third-party-send), concurrency limits | "think" / call an LLM itself |
| **Sub-agent** | One task: reason over the command, call macaroni tools, produce a reply | touch the bridge or other sessions |
| **Tool layer** | The same MCP tools used by Claude/VS Code today | client-specific logic |
| **Core library** | Read/send for each macOS app | any agent/orchestration logic |

### Why this is better
- **No re-arming** — the dispatcher loops forever; sub-agents come and go.
- **Parallelism** — multiple commands run concurrently in isolated workers.
- **Per-task model choice** — `@roni /model gpt-5 …` routes to a chosen model.
- **Crash isolation** — a failing task can't take down the bridge.
- **Sessions** — follow-ups route to the same sub-agent context; `@roni /new` resets.

### Command flow

```mermaid
sequenceDiagram
  participant U as 📱 You
  participant D as Dispatcher (daemon)
  participant W as Sub-agent (chosen model)
  participant T as macaroni tools
  U->>D: "@roni /model gpt-5 what's due today?"
  D->>D: dedup, parse directives, pick/route session
  D->>W: spawn worker(model=gpt-5, command, session)
  W->>T: reminders_list / messages_* …
  T-->>W: data
  W-->>D: reply text (+ any send needs confirmation)
  alt affects other people
    D->>U: 🤖 confirm exact text first
  else private reply
    D-->>U: 🤖 answer
  end
```

### Safety stays in the dispatcher
The thin, auditable dispatcher enforces the rules regardless of which model a
sub-agent uses:
- read **only your** messages (`is_from_me=1` OR your handle); never others'.
- group context only on explicit request.
- **confirm before** any third-party / group send.
- an audit log of every send under `~/.macaroni/`.

## Migration path
1. **Today** — agent-attached `listen --once` (works now).
2. **Phase 1** ✅ — `roni serve`: for each command, a sub-agent process handles it and
   replies. Pluggable `AgentRunner` (`--agent-cmd` for your LLM, else echo).
3. **Phase 2** — sessions (`@roni /new`, per-chat context), concurrency, audit log.
4. **Phase 3** ✅ — ship as a **launchd** daemon so it runs without an open session.

### Single owner via launchd + lock

Two problems are solved together: a **single-instance lock** guarantees one listener
process, and a **launchd LaunchAgent** makes that one process owned by the OS — so no
agent session needs to start its own.

```mermaid
graph TD
  L[launchd LaunchAgent<br/>com.macaroni.listener] -->|RunAtLoad · KeepAlive| S[roni serve]
  S -->|acquires| K[(listen.lock<br/>single instance)]
  S --> D[Dispatcher + sub-agents]
  A1[VS Code session] -. blocked by lock .-> K
  A2[Other session] -. blocked by lock .-> K
```

Manage it:

```bash
roni daemon install --self you@icloud.com --mention "@roni"   # load LaunchAgent
roni daemon status                                            # check it
roni daemon uninstall                                         # remove it
```

> Note: a launchd-spawned process needs **Full Disk Access** granted to the Python
> interpreter that runs `roni` (not just your terminal) to read `chat.db`.
>
> ⚠️ **Security:** granting FDA to a general Homebrew Python is broad — every script
> that interpreter runs then has full disk access — and fragile (the path embeds the
> version, so upgrades break it). A future **code-signed launcher / app bundle** that
> holds FDA narrowly is the proper fix (see [ROADMAP.md](../ROADMAP.md)).

See [ROADMAP.md](../ROADMAP.md) for status.

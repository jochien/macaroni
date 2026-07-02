# Permissions — who may command Macaroni

By default, **only you** (the owner) can command the agent; everyone else is
**blocked**. You can whitelist specific people and grant them a tier of
capabilities. This is enforced in two places:

1. **Read gate** — the listener only reads messages from you + whitelisted people.
   Everyone else is invisible to it.
2. **Capability gate** — each command event carries the sender's `role` and
   `capabilities`, and the agent/dispatcher must stay within them.

```mermaid
flowchart TD
  M[Incoming message] --> G1{Read gate<br/>sender whitelisted?}
  G1 -->|no| DROP[Ignored · never read]
  G1 -->|yes| CMD[Command event<br/>+ role + capabilities]
  CMD --> G2{Capability gate<br/>action within role?}
  G2 -->|no| REFUSE[Refused]
  G2 -->|yes| ACT[Run tools / do the work]
  ACT --> G3{Reply target}
  G3 -->|owner| SELF[Reply to your thread]
  G3 -->|whitelisted person| THEM[Reply only to them]
  G3 -->|third party / group| CONFIRM[Confirm exact text first]
```

## Tiers (default)

| Role | Capabilities | Meaning |
|---|---|---|
| `owner` | `*` | everything (that's you) |
| `trusted` | `command, read, tools, send_self` | can ask things, read your data, run tools; replies go only to them |
| `limited` | `command, send_self` | can ask a constrained set; **no** reads of your data, **no** tools |
| `blocked` (default) | — | ignored entirely |

### Capabilities
- `command` — may issue commands at all (the read gate)
- `read` — may trigger reads of your data (messages, reminders, …)
- `tools` — may run tools / take actions
- `send_self` — replies may be sent back to this person
- `send_others` — may cause sends to **third parties** (owner only by default)
- `admin` — may change settings / permissions

## Manage the whitelist

```bash
roni perms set-owner "you@icloud.com"          # full access (do this first)
roni perms allow "+14255550123" trusted        # whitelist a person + tier
roni perms allow "mom@icloud.com" limited
roni perms list                                 # show roles + whitelist
roni perms show "someone@example.com"           # resolve their role/capabilities
roni perms remove "+14255550123"
```

Config is stored at `~/.macaroni/permissions.json` (override the dir with
`MACARONI_HOME`). The listener picks it up automatically; run with `--no-acl` to
force owner-only regardless of the file.

## How a whitelisted person reaches the agent

They text you (or a shared/group chat) with the mention token, e.g.
`@roni what's the plan?`. The listener reads **only their `@roni` line** (never
their other messages), tags the command with their `role`/`capabilities`, and — by
default — the agent replies **only to them**. Actions beyond their tier (e.g.
messaging third parties) are refused.

> Safety note: granting `read` or `tools` lets that person act through *your*
> Mac and data. Grant deliberately, prefer `limited`, and keep `send_others`
> with the owner.

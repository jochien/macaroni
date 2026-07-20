# Deployment models

Macaroni supports two ways to run, depending on whether the agent has its **own**
identity. Both use the same code; they differ in *whose* Apple ID Messages is
signed into and which flag you pass.

## 1. Dedicated agent Mac (recommended): `--direct`

The agent runs on **its own Mac with its own Apple ID** (e.g. a machine named
`stormclaw`). You text the **agent's contact** from your phone like any other
person; its replies are genuinely **incoming** on your devices (always on the
left, no self-message duplication, no `@mention` needed).

This is the intended primary model: a small always-on Mac that **bridges your Mac
hardware + apps to an AI**, reachable over iMessage.

### Setup (on the agent Mac, e.g. stormclaw)

> **Fresh-account bring-up checklist.** These steps run on the *agent's* macOS
> account (a dedicated login or a dedicated machine), not your everyday one. You do
> **not** need VS Code here — macaroni is a plain `pip install`, and the Copilot
> sub-agent uses the standalone **Copilot CLI**.

0. **Install macaroni + the Copilot CLI:**
   ```bash
   git clone https://github.com/jochien/macaroni && cd macaroni
   python3 -m venv .venv && .venv/bin/pip install -e ".[mcp]"
   npm install -g @github/copilot        # then run `copilot` once to sign in
   ```
   The Copilot CLI needs a GitHub account **with Copilot access** signed in (your
   own subscription is fine, even if the macOS user is the agent's). Use
   `.venv/bin/roni …` below, or add `.venv/bin` to `PATH`.

1. Sign **Messages** into the agent's Apple ID. Send a first iMessage to/from your
   own number so a 1:1 thread exists.
2. Grant **Full Disk Access** (to read `chat.db`) and allow **Automation → Messages**
   (and Reminders/Calendar/Notes if you want those skills). Run `roni setup`.

   > ⚠️ FDA must be granted to the **Python interpreter** that runs `roni` (not just
   > the terminal), and this is the known-fragile step. See the FDA note in
   > [architecture.md](architecture.md). If `roni setup` reports `chat.db` unreadable,
   > check this first.

3. Make yourself the commander (see [permissions.md](permissions.md) for tiers) and
   start the dispatcher in **direct** mode:

   ```bash
   roni perms set-owner "<your-handle>"            # you are the owner/commander
   roni serve --self "<your-handle>" --direct \
     --agent copilot --model auto --with-tools
   # or always-on:
   roni daemon install --self "<your-handle>" --direct \
     --agent copilot --model auto --with-tools
   ```

   > `--self` is the handle of the **thread to watch**, i.e. *your* handle (the
   > other party in the agent's 1:1 with you). `--direct` means every message you
   > send in that thread is a command (no token). The agent replies to you from its
   > own account, so the messages arrive as incoming.

4. From your phone, text the agent's contact: `what's on my calendar today?`

To stop: text `turn off imessage listening`, or run `roni stop` on the agent Mac.

## 2. Single Mac (zero-setup fallback): `--mention`

No second machine or Apple ID. Macaroni runs on **your** Mac and you drive it by
**texting yourself** with a mention token:

```bash
roni serve --self "<your-handle>" --mention "@roni" \
  --agent copilot --model auto --with-tools
```

Only your `@roni` lines are treated as commands; everything else you text yourself
stays private. Trade-off: replies are *self-messages*, so on your phone they can
render inconsistently (sometimes right/blue), purely cosmetic.

## Which should I use?

| | Dedicated Mac (`--direct`) | Single Mac (`--mention`) |
|---|---|---|
| Extra hardware / Apple ID | Yes | No |
| Talk to it like | a contact | yourself (`@roni …`) |
| Replies render | incoming (left), clean | self-messages (can flicker) |
| Mention needed | No | Yes |
| Best for | always-on personal agent | trying it out on one machine |

Both run the same dispatcher, ACL, skills, and sub-agent (`--agent copilot`).

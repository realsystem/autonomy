# ADR-020: Telegram speakers: who answers what, and one message format

**Status:** Accepted · 2026-12-11 · owner decision

## Context

Three programs talk to the owner on Telegram, in the same chats and groups:

- the **node bot** (`edge_server` `telegram-bot/`, Python): one per node, on an edge box or as the Home Assistant add-on on the Pi (ADR-018);
- the **updater bot** (`processor` `updater/`, Go): updates the processor stack, behind the owner's TOTP;
- the **farm HA bot** (`farm_automation` `packages/farm_telegram.yaml`): Home Assistant automations that answer commands and send farm alerts through HA's Telegram integration.

Read in December 2026: the three word their messages differently; only the node bot's `/status` carries the node's name, so several nodes answering one command in a group cannot be told apart; the node bot and the farm HA bot both answer `/status` and `/help` on the Pi, with different content; and the node bot's `/farm` (the Field Station observer) would collide with a farm command in the HA bot. The node bot sends all text through `Bot.reply()` and all alerts through `Bot.judge()`, which is where a shared format can be applied.

## Decision

**1. Each speaker has a role, and each command has one owner.**

| Speaker | Role | May change state? | Commands (owner of) |
|---|---|---|---|
| Node bot | Host and operations of its node; fleet and peers; governance | Yes, only with the owner's TOTP (ADR-018), no exception | `/status`, `/diag`, `/logs`, `/fleet`, `/remote`, `/reboot`, `/restart`, `/redeploy`, `/ask`, `/pending`, `/approve`, `/deny`, `/suspend`, `/hold`, `/resume`, `/audit`, `/id`, `/help`, **`/station`** (the Field Station observer: connected, age, last values) |
| Updater bot | Updates of the processor stack | Yes, only with the owner's TOTP | `/update`, **`/processor`** (the stack's version and update state; today `/status`), `/id`, `/help` |
| Farm HA bot | The farm's own view: soil, weather, UNODE nodes, power, Pi and NVR load | **Never**: read-only, no TOTP commands | **`/farm`** (what `/status` answers today), `/help` |

`/id` and `/help` may be answered by every bot (each lists only its own commands). Every other command has one owner. The node bot's `/farm` is renamed `/station`: it reports the observer's health and its allowlisted values, which is a different question from the farm's state. The farm HA bot's `/status` becomes `/farm`, and the updater's `/status` becomes `/processor`. No two bots then answer the same command. In a private chat the bot addressed is unambiguous; in a group the owner can address one bot with `/command@botname`. The farm HA bot keeps its rule that every reply goes to the allowed chat and never to the sender.

**2. One message format, written once here and implemented by each speaker.**

```
<icon> <title> [<node>] (reminder)
<summary: what happened and what it means, in plain words>

<details: short key/value lines, optional>

<next step: one line, optional>
```

- **Icon:** exactly one, as the first character, so a notification preview shows severity: `✅` ok or recovered, `⚠️` needs attention, `❌` failed, `ℹ️` information.
- **Node label:** after the title, in brackets, in every message from every speaker. The label is the node's configured name (`EDGE_NODE`, the add-on `node` option; the farm HA bot takes it from one helper). Labels are never used in paths, container names or unit names (edge_server rule).
- **Markers:** `(reminder)` after the node label; a test message has `TEST - not a real alert` as its first line. Same place in every message.
- **Recovery:** `✅ <title> [<node>]` with the summary "back to normal".
- **Details** are key/value lines; times are UTC with the local zone name if known. Columnar content goes in a monospace block.
- **Length:** alerts stay under about 600 characters; longer content goes in a file or a monospace block; the 4096-character Telegram limit is handled in one place per speaker.
- **Escaping:** one function per speaker escapes for the parse mode; message builders never write markup.
- **Fan-out:** `/fleet` is one message with one detail line per node; a `/remote` answer is one message with the target's label.
- **No secrets, no job input or results**, as everywhere (edge_server and processor rules).

**3. How it is built.** In the node bot a pure module (`telegram-bot/messages.py`: `render(...)`, no I/O) is called from `Bot.reply()` paths and `Bot.judge()`; the existing `format_*` functions move onto it in small steps. The updater gets the same function in Go. The farm HA bot uses one shared Jinja macro in its package. Each implementation has golden tests for every message kind, using the examples in the note `design/notes/telegram-message-template.md`, so a wording change is a visible diff.

**4. Commands are checked against this table**: a new command is added to the owner's list here (or in an amendment) before it is built.

## Alternatives

| Alternative | Why not |
|---|---|
| One bot per site that does everything | The farm data lives in Home Assistant and its alerts already run as HA automations; the host and TOTP commands belong to the node bot. One program holding both would hold the Supervisor token and the farm logic (ADR-018 keeps them apart) |
| Retire the farm HA bot, show its content through the node bot | Needs HA entities exposed to the node bot beyond the Field Station allowlist, and HA alerts would still need a sender |
| Node label first (`[nvr-1] ⚠️ ...`) | Easier to scan in a group, but the notification preview would start with the node name instead of the severity |
| Edge_server only, other speakers unchanged | Leaves two of the three speakers in a different style in the same chat |

## Consequences

- Renaming the node bot's `/farm` to `/station` breaks muscle memory and the lab: `lab.sh` scenarios (`farm-bot`, `farm-config-bot`) send `/farm`, and several `verify` steps wait for lower-case phrases (`edge server`, `connected to home assistant`, `waits for you as`, `approval(s) waiting`, `approved; the action is`). Those patterns change together with the wording, in the same pull requests.
- The node bot's command menu (`setMyCommands`) and `/help` change; the farm HA bot's `/status` stops working (it says so for one release).
- The updater bot's `/status` becomes `/processor`; its `/update` stays, and the node bot keeps `/redeploy` for its own stack. They share the TOTP rule, not code.
- Messages from the add-on node and the edge box are identical in form (same bot code).
- An alert always names its node, so a group with several nodes is readable. A node with no configured label shows `[unnamed]` until one is set.

## Evidence and references

[ADR-018](ADR-018-independent-nodes-peer-mesh-and-owner-totp.md); `edge_server` `telegram-bot/bot.py` (`reply`, `judge`, `build_status`); `processor` `updater/internal/bot`; `farm_automation` `docs/telegram-commands.md`; [the handoff note](../notes/telegram-message-template.md); [lab.md](../lab.md).

## Revisit when

A fourth speaker is added, an operator wants localisation, the farm HA bot needs a state-changing command (it would move to the node bot), or the Telegram integration in Home Assistant changes how commands are delivered.

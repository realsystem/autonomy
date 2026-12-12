# ADR-020: Every Telegram bot speaks one format and says which node it is

**Status:** Accepted · 2026-12-11 · owner decision

## Context

An owner runs one or more sites. A site has a Pi with Home Assistant and an NVR with Frigate. Each node has its own bot: the node bot of `edge_server` (Python; on the NVR, and as the Home Assistant add-on on a Pi), the Home Assistant Telegram package in a private site repository, and the updater bot of `processor` (Go). All of them answer `/status` and `/help`, each in its own wording and layout. Only the node bot's `/status` carries the node's name, so several bots answering one command in a group cannot be told apart. The node bot sends all text through `Bot.reply()` and all alerts through `Bot.judge()`, which is where a shared format can be applied.

## Decision

1. **One format for every bot**, written once in the public [Telegram bot messages](../telegram-messages.md) document: icon, title, node label after the title, summary, details, next step; fixed markers for reminders and tests; one recovery wording; length and escaping rules; golden examples.
2. **Every bot names its node** in every message (`Status [example-nvr]`). The label is set once per bot and is only a label.
3. **`/status` is the same command on every bot and describes that bot's own machine**, with a fixed layout: icon and summary, `Attention`, `Host` (CPU, Memory, Disk, Temp, Uptime), then role sections (pi: Home Assistant, Sensors, Power; nvr: Frigate, Cameras, Storage), then Peers. `/help` and `/id` are answered by every bot and list only that bot's own commands. No command is renamed.
4. **State-changing commands exist only on bots that verify the owner's TOTP** (ADR-018, unchanged). A read-only bot, such as a Home Assistant package, never gets one.
5. **Secrets and names** (amended 2026-12-11, see [telegram-messages.md](../telegram-messages.md)): token, chat ids and TOTP secret come only from `secret://` references; messages never contain chat ids, raw API replies or request URLs; an unauthorised sender gets nothing except `/id`; labels, bot usernames and entity ids never encode a place name.
6. **Public and private split**: the template, the examples and the reference implementations live in public repositories (`autonomy`, `edge_server`, `processor`). Site specifics (names, entities, probes, chat ids) live only in the private site repositories, which implement this format and use the golden examples as their tests.

## Alternatives

| Alternative | Why not |
|---|---|
| Rename the colliding commands (`/farm`, `/station`, `/processor`) so no two bots answer the same one | Each bot answers on its own machine and the node label already tells them apart; renaming makes the owner learn different commands per node |
| One bot per site that does everything | Farm data and alerts live in Home Assistant, host and TOTP commands in the node bot; one program holding both would hold the Supervisor token and the site logic (ADR-018 keeps them apart) |
| Node label first (`[nvr] ⚠️ ...`) | Easier to scan in a group, but the notification preview would start with the node name instead of the severity |
| Template only in `edge_server` | The Pi bots live in private repositories and would be built from a private source; the public document is the shared reference |

## Consequences

- The node bot's wording changes for most messages. Lab scenarios that wait for lower-case phrases (`edge server`, `connected to home assistant`, `waits for you as`, `approval(s) waiting`, `approved; the action is`) change in the same pull requests as the wording.
- The Home Assistant bots and the updater bot change their `/status` and `/help` text, and add the node label.
- Messages from the add-on node and the NVR node are identical in form (same bot code).
- Each site repository adds golden tests from the examples; a wording change is made in the document first.
- A bot with no configured label shows `[unnamed]` until one is set.

## Evidence and references

[ADR-018](ADR-018-independent-nodes-peer-mesh-and-owner-totp.md); [telegram-messages.md](../telegram-messages.md); [the earlier handoff note](../notes/telegram-message-template.md); `edge_server` `telegram-bot/bot.py` (`reply`, `judge`, `build_status`); `processor` `updater/internal/bot`.

## Revisit when

A new kind of node or bot is added, an operator wants localisation, or the Telegram integration in Home Assistant changes how commands are delivered.

# Telegram bot messages: one template for every bot

Status: Accepted with [ADR-020](adr/ADR-020-telegram-speakers-roles-and-message-format.md), 2026-12-11.
Public and generic on purpose: site names, hosts, entity ids, chat ids and bot names live only in the private
site repositories, which implement this document. Examples use `example-pi`, `example-nvr` and `203.0.113.x`.

## Who this is for

An owner with one or more sites. A site has a Pi running Home Assistant (a **pi** node) and an NVR running Frigate
(an **nvr** node). Each node has its own bot, its own chat access and its own owner TOTP secret (ADR-018). Every
bot, whatever it is built with (Python in `edge_server`, Go in `processor`, Home Assistant YAML and Jinja in a
private site repository), speaks as described here, so several bots in one group read alike and say who is talking.

## Node label

- Every message names its node, in brackets after the title: `Status [example-nvr]`.
- Label: lower case letters, digits and `-`, at most 24 characters, set once per bot (`EDGE_NODE`, the add-on
  `node` option, a Home Assistant helper). A bot with no label shows `[unnamed]`.
- Suggested pattern: `<site>-pi`, `<site>-nvr`. The label is only a label: never use it in paths, container names or
  unit names.

## Message layout

```
<icon> <Title> [<node>] (reminder)
<summary: what happened and what it means, plain words>

<details: key/value lines or short sections, optional>

<next step: one line, optional>
```

- **Icon**: exactly one, first character: `✅` ok or recovered, `⚠️` needs attention, `❌` failed, `ℹ️` information.
- **Title**: a few words, sentence case, same title for the same kind of message (`Low disk space`, `Camera offline`).
- **Markers**: `(reminder)` after the node label; a test message has `TEST - not a real alert` as its first line,
  above the icon line.
- **Recovery**: `✅ <same title> [<node>]`, summary "Back to normal."
- **Details**: `Key: value` lines, keys from the list below where one exists; times in UTC with the local zone if known.
- **Length**: alerts under about 600 characters; replies to commands under 4096, split in one place per bot
  at a line boundary; bigger content goes out as a file.
- **Escaping**: one function per bot escapes for its parse mode. Message builders never write markup. The only
  markup is a monospace block for columnar details.
- **Never in a message**: tokens, TOTP codes, passwords, job input or results, public addresses of the owner's sites.

## `/status` (every bot answers it, about its own machine)

```
<icon> Status [<node>]
<summary>

Attention:
 - <problem, one line each>        (only when there are any)

Host
 CPU: 12%   Memory: 41%   Disk: 63%   Temp: 48 C   Uptime: 12 d

<role sections>

Peers                              (only when the bot watches peers)
 <label>: ok | <problem>   (seen 2 min ago)
```

- Icon and summary: `✅ All OK` when there is nothing to attend to; `⚠️ N need attention` otherwise; `❌ Cannot
  evaluate: <why>` when the bot cannot read its own sources.
- **Host section** keys, always in this order, omitted only when unavailable on that machine: `CPU`, `Memory`,
  `Disk`, `Temp`, `Uptime`. Percent or units as shown.
- **Role sections** (extra sections may be added by a site; section names are fixed for these roles):

| Node role | Sections, in order | Typical keys |
|---|---|---|
| pi (Home Assistant) | `Home Assistant`, `Sensors`, `Power` | `Core: ok`, `Integrations: 2 failed`, `Receiver: up`, `Nodes: 5/5 reporting`, `Solar: 1.2 kW`, `Battery: 87%` |
| nvr (Frigate) | `Frigate`, `Cameras`, `Storage` | `Detector: ok`, `Online: 6/6`, `Recordings: 41 d`, `Free: 38%` |

A site's own things (probe names, node types, entity ids) appear only as values inside these sections, produced
by the private repository. If a section has nothing to say it is left out.

## Other commands

- Every bot answers `/status`, `/help` and `/id`; `/help` lists only that bot's own commands.
- Commands that change state exist only on bots that verify the owner's TOTP (ADR-018). A read-only bot
  (a Home Assistant package, for example) never gets one.
- Command replies use the same layout; the title is the command's name or its subject (`Fleet [example-nvr]`).
- In a group, to address one bot: `/status@botname`.

## Examples (golden)

Each implementation copies these into its tests and checks its output against them byte for byte.

Alert, first and reminder:
```
⚠️ Low disk space [example-nvr]
Recordings disk is 91% full; Frigate will start deleting old recordings.

Disk: 91%   Free: 36 GB

Free space or add storage.
```
```
⚠️ Low disk space [example-nvr] (reminder)
Recordings disk is 92% full; Frigate will start deleting old recordings.
```
Recovery and test:
```
✅ Low disk space [example-nvr]
Back to normal.
```
```
TEST - not a real alert
⚠️ Low disk space [example-nvr]
This is a test message.
```
Status, nvr:
```
⚠️ Status [example-nvr]
1 needs attention

Attention:
 - Camera driveway has no video

Host
 CPU: 18%   Memory: 52%   Disk: 63%   Temp: 49 C   Uptime: 12 d

Frigate
 Detector: ok

Cameras
 Online: 5/6

Peers
 example-pi: ok (seen 1 min ago)
```
Status, pi:
```
✅ Status [example-pi]
All OK

Host
 CPU: 9%   Memory: 38%   Disk: 41%   Temp: 52 C   Uptime: 31 d

Home Assistant
 Core: ok   Integrations: all loaded

Sensors
 Receiver: up   Nodes: 5/5 reporting

Power
 Solar: 1.2 kW   Battery: 87%

Peers
 example-nvr: ok (seen 1 min ago)
```

## Implementing it

- **edge_server (Python)**: a pure module (`telegram-bot/messages.py`, no I/O) with `render(kind, node, title,
  summary, details=(), next_step=None, reminder=False, test=False)`; `Bot.reply()` and `Bot.judge()` and the
  `format_*` builders go through it; golden tests per kind.
- **processor updater (Go)**: the same function in `updater/internal/bot`, with the same golden texts.
- **Home Assistant (private site repositories)**: one Jinja macro in a package renders the layout; the `/status`
  template fills the Host and role sections; tests render it with plain Jinja against the golden texts. The node
  label comes from one helper.
- Wording changes: change this document and the golden examples first, then each implementation.
- Before changing any text, search the repository (`tests/`, `ops/lab/`, scripts) for patterns that match it. The
  lab's `verify` steps match on lower-case phrases.

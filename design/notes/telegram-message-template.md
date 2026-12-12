# Note: one message template for the edge_server Telegram bot

Status: decided 2026-12-11 in [ADR-020](../adr/ADR-020-telegram-speakers-roles-and-message-format.md) (node label after the title; one format for all three speakers; roles and command owners). This note stays as the implementation brief and the list of message kinds to cover. Original status: handoff note, not a decision. If the work changes a decision in the design package,
write an ADR for it. Written 2026-12-11 from a read of `edge_server` `main`
(`telegram-bot/bot.py`). Nothing in it was implemented or tested.

## Why

Operators read bot messages on a phone, often several nodes answering the same command in a
group. Messages are built in code with no shared layer, so the look differs by message type.
A shared template would make a node, a severity and a time easy to find in every message,
and make new messages (for example Glances or other opt-in services) cheap to add.

## What exists today (edge_server `telegram-bot/bot.py`)

No template files and no shared render function. Text is assembled per message type:

- `build_status(cfg)` (`/status`): first line `✅ Edge server (<node>): OK` or
  `⚠️ Edge server (<node>): N problem(s)`, then the problems as `  - ...` lines, then a
  `Host` block (indented lines), then the Frigate lines.
- `format_disk_alert(...)`: `⚠️ Low disk space` (+ ` (reminder)`), an optional leading
  `TEST - this is not a real alert`, then plain sentences. No node name.
- `no_video_message(names, reminder)`: `⚠️ Camera X has no video ...` with a trailing
  ` (reminder)`. No node name.
- `format_redeploy_result` and `format_restart_result`: `✅` / `❌` first words, one sentence.
- Replies to `/diag` are a file; long text goes out as `<pre>` HTML (`html.escape`).
- `docs/design/edge-system.md` says each bot answers a group command in its own message,
  "starting with the node's name". Only `/status` seems to do that, and only inside the
  title line. This needs checking for `/fleet`, `/logs`, `/remote`, `/ask` and `farm.py`.

Not read yet: `controlplane.py`, `governance.py`, `peercmd.py`, `assistant.py`, `farm.py`.
The first task is a full inventory of every user-visible string.

## Proposed template (starting point, change freely)

Every message has the same three parts:

```
<icon> <title>  [<node>]
<one line: what happened and what it means>

<detail block, optional, monospace if columnar>
<next step, optional, one line>
```

- **Icon / severity:** `✅` ok, `⚠️` needs attention, `❌` failed, `ℹ️` info. Only one icon, first
  character, so a notification preview shows it.
- **Node:** always the node label in brackets on the first line, so group answers from several
  nodes are told apart. Labels are never used in paths or ids (edge_server rule).
- **Summary line:** plain words, no jargon, says what the operator should do or that nothing is needed.
- **Detail:** short key/value lines; times in UTC with the local zone name if known.
- **Reminders and tests:** one marker each, same place in every message (`(reminder)` after the
  title, `TEST - not a real alert` as the first line).
- **Length:** keep under about 600 characters for alerts; longer content goes in a file or `<pre>`.
- **Escaping:** one place that escapes for HTML parse mode; callers never build markup.

## Suggested design

- One module, for example `telegram-bot/messages.py`, with pure functions that return text:
  `render(kind, node, title, summary, details=(), next_step=None, reminder=False, test=False)`.
  No I/O, easy to unit-test.
- Existing `format_*` functions call it, so behavior moves in small steps.
- Golden-file tests: one expected text per message kind, so a change in wording is a visible diff.
- Keep the 4096-character Telegram limit in the module (split in one place).
- The Home Assistant add-on (`ha-addon/`) uses the same bot code, so it gets the template for free.

## Open questions

1. Should the node label come first (`[nvr-1] ⚠️ ...`) or after the title? First is easier to scan
   in a group of several bots; after the title keeps the icon in the preview. Pick one.
2. Do operators want the same text in the fleet fan-out (`/fleet`, `/remote`) or a compact form?
3. Is any current text parsed by another tool (the Telegram mock in the lab, tests, scripts)?
   Search `tests/` and `ops/lab/` before changing words.
4. Localisation: out of scope unless asked.
5. Does the owner want the template documented in `edge-system.md` or only in code?

## Acceptance sketch

- Every message the bot can send is built through the template (list them in the PR).
- Golden tests for each kind, including reminder and test variants.
- `/status` output stays the same shape unless the owner asks to change it.
- Classic deploys and existing commands keep working; `pytest`, `black`, `ruff`, `mypy` clean in edge_server.
- No real host names, addresses, chat ids or bot names in examples (use `203.0.113.x`, `example.com`).

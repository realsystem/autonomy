# ADR-021: Persisted state fails in a stated direction; a feature that cannot start is reported

**Status:** Accepted · 2026-12-14 · owner decision

## Context

Validating a consumer node against this design found that a damaged state file can silently change what the node is
allowed to do:

- The control state (hold, suspend) is read at start. An existing but unreadable file is treated as "no orders", so a hold
  that governance says is sticky ([governance §8](../governance-and-authority.md#8-emergency-controls)) disappears, and the
  next save overwrites the damaged file.
- The approval store, the outbox, the seen-id store and the sequence counter fall back to empty in the same way, with no
  signal to the owner. The registry store returns "none", which is the safe direction, but also without a signal.
- A private key is written in place, not atomically, and nothing stops a caller from generating a new key when the old
  one could not be read, which would change the node's identity.
- A feature that fails to start is only logged. The owner is not told.

The owner's rule is that a node that acts wrongly is worse than a node that is quietly broken (see the
[NASA reliability note](../notes/nasa-reliability-patterns.md), P3 and P5). Each kind of state needs a stated direction in
which it fails, and a failure needs to reach the owner.

## Decision

**1. Classes of persisted state, and the direction each fails in.**

| Class | Examples | Unreadable means | Direction |
|---|---|---|---|
| Restricting | Hold and suspend orders (control state); revocations | Something may have been forbidden that we can no longer read | **Fail closed**: act as `hold all` until an owner resume |
| Identity | Private keys; the pinned owner root | We cannot prove who we are or whom we trust | **Never regenerate, never overwrite.** The feature that needs it is off; report |
| Permission | Pending approvals | Something the owner allowed may be lost | **Fail empty** (nothing is allowed that was not re-approved); report |
| Delivery | Outbox, seen message ids, per-producer sequence counter, accepted registry | Messages may be lost or replayable for a time | **May restart empty**; report; the consequence is documented per store (below) |

**2. An unreadable file is quarantined, not repaired.** A file that exists but cannot be read or does not have the
expected shape is renamed `<name>.unreadable-<UTC stamp>` (`YYYYMMDDTHHMMSSZ`; a counter is added if that name exists). It
is never deleted and never overwritten. A missing file is normal (first start) and is not a problem. If the rename itself
fails, the store acts as if the file were quarantined, does not write to that path, and says so.

**3. Restricting state.** The control state starts with a synthetic `all` hold, reason "control state unreadable",
written atomically after the quarantine. Owner principals stay allowed, as for any hold; only an owner resume clears it.
The synthetic order is attested by the component, not by the owner, and is local state (never broadcast). A clean restart
keeps the hold.

**4. Identity state.** `save_private_key` writes atomically (temporary file created `0600`, fsync, rename, fsync of the
directory). Loading an existing but unreadable key raises an error and leaves the file untouched; the only function that
creates a key is for a *missing* file. A node never replaces a key it could not read.

**5. Delivery state: the stated consequences.**

| Store | If it restarts empty |
|---|---|
| Outbox | Messages not yet delivered are lost |
| Seen ids | A message that is still within its expiry could be accepted twice; the window is bounded by message expiry |
| Sequence counter | Restarts from the current time, which keeps it ahead of anything sent before the loss (by design) |
| Accepted registry | No registry until one is accepted again; actions that need it are refused |

**6. No crash loop on bad state.** A component never exits because a state file is bad. Quiet and degraded is preferred to
loud and restarting (the Spirit flash anomaly is the cautionary case).

**7. A feature that cannot start is reported.** The owner is told once per boot, in the shared message format
([telegram-messages.md](../telegram-messages.md), "Feature off"), and the feature is listed under the `Attention` line of
`/status` until it is fixed. Machine-readable: stores expose a `problem` (path, what, effect); the health payload reports
them as failed checks (`state.<store>`, with `impact`, and `safety: true` for restricting and identity state); and the
health payload gains optional `hold_mode`, `features_off` and `owner_contact_age_s` fields (spec 0.7.0, additive).

## Alternatives

| Alternative | Why not |
|---|---|
| Fail closed for every store | A lost seen-id file or outbox should not stop a node; hold is for state that restricts |
| Crash and let the supervisor restart | A bad file makes it a loop, and the bot that would tell the owner is the thing that is down |
| Repair or delete the damaged file | Destroys evidence; the owner may need it to recover the data |
| Regenerate a key that cannot be read | Silently changes the node's identity; peers and the registry would reject it, or worse, accept it |
| Keep the silent fallbacks | A hold that disappears is a node acting wrongly with no sign |

## Consequences

- Core stores gain a `problem` attribute and quarantine their files; one helper collects problems for health and `/status`.
- A consumer must read the new reports and surface them (the Feature off message, the Attention line). Where a consumer has
  its own fallback to empty or to "no orders", it must use the core stores or apply the same rules.
- After an unreadable control state the node is on hold until an owner resume. That is an owner action, by design.
- The Go core does not mirror stores, so it is unchanged.
- The Field Station is out of scope here; safe start applies to the node bot only (owner decision, 2026-12-14).

## Evidence and references

[governance-and-authority.md §8](../governance-and-authority.md#8-emergency-controls);
[component-catalog.md](../component-catalog.md) (C05, C10 failure modes);
[the NASA reliability note](../notes/nasa-reliability-patterns.md); the Spirit flash anomaly paper cited there;
[ADR-018](ADR-018-independent-nodes-peer-mesh-and-owner-totp.md); [ADR-020](ADR-020-telegram-speakers-roles-and-message-format.md).

## Revisit when

A new kind of persisted state is added (classify it first), a store moves to a database, or the owner wants an automatic
exit from the synthetic hold.

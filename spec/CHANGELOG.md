# Changelog — Autonomy contracts (`spec`)

Releases are tagged `spec-vX.Y.Z`. Rules: [README.md#versioning](README.md#versioning).

## 0.7.0 — unreleased (ADR-021)

Backward compatible with 0.6 (`compat` against `spec-v0.6.0`: 0 breaking, 6 compatible). Additive only; the policy engine is unchanged.

- `health`: optional `hold_mode` (`none`, `hold` or `suspend`), `features_off` (an array of `{id, reason}`: features that cannot run and why) and `owner_contact_age_s` (integer seconds since the owner's last accepted message, or null when there has been none; shown, never acted on). New `$defs.feature_off`. Failed state files appear as ordinary `checks` named `state.<store>`. No health ladder `level` is added.
- New schema `observation` (data of `observation.*` events, covered by the `envelope` contract): `value` (number, string, boolean or null), `unit`, `valid`, `observed_at`. `unit` is required when `value` is a number. Conformance validates it when an envelope carries `dataschema` for it; no event type is bound to it yet.
- `grant`: optional `constraints.value_range.unit`. Schema and documentation only: nothing compares it to the unit of an observation yet.

## 0.6.0 — 2026-12-08 (M7)

Backward compatible with 0.5.

- New schemas `model-request` and `model-usage` (contract `model`, ADR-017). A request names a task class and the data's privacy, never a provider. Usage records where the request went, what it cost and every attempt, with no prompt text.
- `common`: `model_request_id` (`mdl_…`) and `locality` (`cell`, `site`, `owned`, `cloud`).
- New schema `peer-request` (contract `peer`, ADR-018) (carried in the `request` field of a fleet `control.command_request` envelope): a signed request from one fleet node to restart a named service or reboot the host, carrying the owner's TOTP code. The receiver verifies signature, grant and code before acting. Status and silence alerts are the fleet heartbeats, not a new document.
- `manifest.agent` (optional, agents only): the read tools the agent host binds, `quarantined`, and `budgets` (tokens, model calls and proposals per day; run seconds). Conformance: an agent section only on agents, and a quarantined agent cannot propose actions.

## 0.5.0 — not tagged (M9)

- `audit-record.trace_id` (optional): the W3C trace id of the action story (IT-71).

## 0.4.0 — not tagged (M6)

Backward compatible with 0.3.

- `approval.attested_by` (optional): the approval service that verified the owner and signed.
- New schema `control-order` (`suspend`, `hold`, `resume`; scope `all`, a cell or a component); event types `system.suspended` / `system.resumed` carry it.

## 0.3.0 — not tagged (M5)

Backward compatible with 0.2.

- New schema `policy-bundle` (contract `action-lifecycle`): owner-signed grants, Cedar policies (one statement each, optionally `approvable`) and resource groups, versioned `YYYY.MM.DD-n`. Conformance rules and fixtures.

## 0.2.0 — not tagged (M3)

Backward compatible with 0.1 (`compat` reports only additions).

- New schemas `registry` and `registry-signature` (contract name `registry`): owner keys with root-signed delegation of ops keys, cells (edge_server fleet nodes), components with key, version, manifest hash and cells, revocations; detached signature with `serial` for rollback protection.
- Conformance rules for both; fixtures (valid two-site registry, 11 invalid cases).
- Test key `cell:home-hub` added.

## 0.1.0 — 2026-11-08 (M1)

First frozen contracts.

- Schemas (`schemas/v0/`): common, manifest, envelope, health, ready, cell-status, error, log-record, grant, action-proposal, evaluation, decision-request, decision, approval, action-request, execution-record, verification, audit-record, job.
- `autonomy-conformance` CLI: `check`, `validate`, `selftest`, `compat`, `canonicalize`, `params-hash`, `schemas`.
- Exact rules for RFC 8785 canonicalization, signatures, `params_hash` and the audit hash chain, with vectors.
- Valid and invalid fixtures for every schema; draft example manifests for C07 Job Service and C10 Cell Runtime.
- Resolved design ambiguities: see [README.md#decisions-made-in-v01-where-the-design-was-open](README.md#decisions-made-in-v01-where-the-design-was-open).

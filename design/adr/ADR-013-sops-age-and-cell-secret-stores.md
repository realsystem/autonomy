# ADR-013: Secrets: per-cell stores + SOPS/age; no Vault now

**Status:** Accepted · 2026-11-06

## Context

`edge_server` has a secret store and keeps secrets out of `fleet.yaml` [V]; other repos use `.env`.

## Decision

Secrets are referenced as `secret://<provider>/<path>` and resolved at start by C18. Providers (as implemented in `autonomy_core.secrets`): `env` (environment variable), `file` (a file that is not group- or world-readable), `sops` (SOPS file plus a dotted key), `age` (age-encrypted file) and `store` (a provider the host registers, such as `edge_server`'s per-cell store). A name that belongs to one cell is `secret://store/<name>`, resolved by that cell's own store; cells never read each other's stores. Secrets are stored per cell (root-only files or HA add-on password options); configuration in git is encrypted with SOPS + age; CI scans for secrets.

**Amended 2026-12-08:** the first draft wrote `secret://<cell>/<name>`. The implemented scheme names the provider, not the cell; the cell is implied by the process that resolves the reference.

## Alternatives

| Alternative | Why not (now) |
|---|---|
| Vault/OpenBao | Another always-on stateful service to secure and back up |
| Cloud secret managers | Cloud dependency for cells |

## Consequences

Rotation is manual but rare; owner holds age keys.

## Evidence and references

edge_server secret_store.py [V]; Vault vs SOPS comparisons [R]. See [research-and-references.md](../research-and-references.md).

## Revisit when

> 10 cells, dynamic credentials, or multiple operators.

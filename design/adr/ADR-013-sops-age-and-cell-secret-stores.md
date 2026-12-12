# ADR-013: Secrets: per-cell stores + SOPS/age; no Vault now

**Status:** Accepted · 2026-11-06

## Context

`edge_server` has a secret store and keeps secrets out of `fleet.yaml` [V]; other repos use `.env`.

## Decision

Secrets are referenced as `secret://<provider>/<path>` and resolved at start by C18. Providers (as implemented in `autonomy_core.secrets`): `env` (environment variable), `file` (a file that is not group- or world-readable), `sops` (SOPS file plus a dotted key), `age` (age-encrypted file) and `store` (a provider the host registers, such as `edge_server`'s per-cell store). A name that belongs to one cell is `secret://store/<name>`, resolved by that cell's own store; cells never read each other's stores. Secrets are stored per cell (root-only files; see the 2026-12-11 amendment for what an HA add-on option is and is not); configuration in git is encrypted with SOPS + age; CI scans for secrets.

**Amended 2026-12-08:** the first draft wrote `secret://<cell>/<name>`. The implemented scheme names the provider, not the cell; the cell is implied by the process that resolves the reference.

**Amended 2026-12-11** (what was built and checked on a live site; items marked UNVERIFIED were not):

**a. The node secret hub (the pattern for the `sops` provider).**
- **One sops+age file per node**, at a root-only path (directory 0700, file 0600), with **flat names**: `telegram_token`, `telegram_chat_id`, `totp_secret`, camera logins, and so on. Flat means no dots in a name, because the resolver splits a key on `.`.
- **Recipients: two.** The node's own age key (so the node decrypts unattended) and a **recovery key** that is generated straight onto removable media, never on the node's disk, and has been **proven to decrypt the whole store on its own** (decrypt every name with only that key) before the media is put away.
- **Phone and laptop hold no key.** Each reaches the node over SSH as a dedicated user whose `authorized_keys` entry is `command="secret-gate",restrict,pty`. The gate allows two operations only: `set NAME` (hidden prompt, asked twice; the value is never in argv, in the environment of another process or in shell history) and `check` (names and lengths only, never values).
- **Services that need plaintext** (a compose `env_file`, the Frigate config) get **root-only 0600 files rendered from the store**. The store is the source of truth and the backup; the rendered files are a runtime copy, not a replacement for it.
- **Rotation** is: `set` the new value, render, redeploy the service that uses it.
- Verified working on a live node on 2026-12-11.

**b. Correction: HA add-on password options are not a secret store.** On Home Assistant 2026.12 the Supervisor API (`/addons/<slug>/info`) returns an add-on's options in plaintext, `password`-typed ones included, to any caller that holds an admin token, and they are not encrypted at rest (VERIFIED). The real boundary is the HA admin token, so anyone who has it has every option. Use options for values whose loss is acceptable at that boundary (a local Telegram bot token, a chat id). Keep third-party billing keys (model APIs, cloud accounts) out of add-on options wherever another route exists, such as a sops file on the edge node reached through `secret://sops/...`.

**c. Two stores exist on a node today; use one.** `edge_server` has `secrets.sh` (openssl AES-256-CBC with PBKDF2, a passphrase prompt or `SECRETS_PASSWORD`, file under `$HOME/.edge-server-secrets`, names shaped like environment variables); the node secret hub uses sops+age.

| | `secrets.sh` | sops + age |
|---|---|---|
| Encryption | AES-256-CBC: confidentiality only, no integrity check on the file | Authenticated (age); sops also checks a MAC over the file |
| Unattended use | Needs the passphrase: in the environment or a file next to the store | Needs the node's age key file, root-only |
| Recovery | One passphrase, no second recipient | Any number of recipients, including an offline recovery key |
| Where it lives | The home of the user who ran it | A fixed root-only path |
| Reference from config | None today | `secret://sops/<path>#<name>` |

Recommendation: **one store per node, sops+age.** `secrets.sh` stays for classic deploys until they are migrated and is not extended.

How `secret://store/<name>` resolves: the `store` provider answers only if the host registers one with `register_provider`. `edge_server` does not today (it has no reference to `secret://` or to the registration; checked). If it registers a provider that reads the node's sops file by flat name, `secret://store/<name>` is identical to `secret://sops/<path>#<name>` and a config can use either. `autonomy_core.secrets` resolves `sops` by running `sops --decrypt --output-type json <path>` and walking the key; a flat name is a one-step walk. Checked with a stand-in `sops` that prints JSON: flat names resolve, a dotted name does not. UNVERIFIED with the real `sops` binary (not installed where this was checked) and with a real age recipient set.

## Alternatives

| Alternative | Why not (now) |
|---|---|
| Vault/OpenBao | Another always-on stateful service to secure and back up |
| Cloud secret managers | Cloud dependency for cells |

## Consequences

Rotation is manual but rare; the owner holds the recovery key on removable media, and nodes hold only their own key. A token, secret or key that has appeared in a chat, a file on a flash drive, a command line or a log is revoked at its issuer and replaced, not cleaned up.

## Evidence and references

edge_server secret_store.py [V]; Vault vs SOPS comparisons [R]. See [research-and-references.md](../research-and-references.md).

## Revisit when

> 10 cells, dynamic credentials, or multiple operators.

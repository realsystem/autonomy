# Risks and Open Questions

**Status:** Final 1.0 · 2026-12-08

## 1. Risks

| # | Risk | Likelihood | Impact | Mitigation | Owner decision needed? |
|---|---|---|---|---|---|
| R-01 | **Scope** — a one-person programme designing 21 components | High | High | Foundation is three small pieces; every stage ends with something used; most components are libraries or tables, not services | No |
| R-02 | **Approval fatigue** — owner approves without reading | High | High | Daily batches, ≤ 5-line diffs, promotion to A3 for proven R1 work, fast-approve metrics | No |
| R-03 | **Prompt injection through approved paths** | Medium | High | Taint propagation, quarantined readers, GOV-007; owner sees "derived from untrusted source" on approval | No |
| R-04 | **Cedar Python binding maturity** [A] | Medium | Medium | Wrap behind C02 `Pdp` interface; fallback to Go PDP via local HTTP or to OPA | No |
| R-05 | **Revocation latency for offline cells** | Medium | Medium | Short grant expiry per risk class; Telegram out-of-band revocation | No |
| R-06 | **HA token scope** — HA access tokens are not limited to entities [A] | High | Medium | Adapter-enforced allowlists; separate read/write paths; audit sampling | No |
| R-07 | **Pi 5 resources** with HA + Frigate-like loads | Medium | Medium | Keep inference off the Pi; measure in M10 (NFR-006) | No |
| R-08 | **Clock skew offline** | Low | Medium | Sequence numbers, skew tolerance, RTC | No |
| R-09 | **Refactoring `edge_server` while it is in active use** | Medium | Medium | Extract C02 behind its existing tests (~800 at the time, about 1,200 now); classic mode untouched [V] | No |
| R-10 | **`processor` has no CI** — closed 2026-11 (CI, images and lab workflows exist) | Low | Medium | CI was the first change (J9) | No |
| R-11 | **Coqui TTS upstream maintenance** [A] | Medium | Low | Executor interface allows swapping engine | No |
| R-12 | **Tailscale hosted control plane dependency** | Low | Medium | Headscale option; LAN fallback for same-site | No (decided, Q-05) |
| R-13 | **GenAI telemetry conventions still changing** [R] | High | Low | Pin version | No |
| R-14 | **Design and contracts in one repo** — design churn could obscure contract releases | Low | Low | Contracts in `spec/` with their own version tags; split into a separate repo only if needed (ADR-014) | No |
| R-15 | **Cost of cloud LLMs** for daily agents | Medium | Low | Budgets in C12; local models for routine assessments | No |

## 2. Owner questions: all decided (2026-12-08)

The owner closed every question by accepting the documented default. A decision can be reopened by a new ADR.

| # | Question | Decision | Where it applies |
|---|---|---|---|
| Q-01 | Dedicated repository for the design | `realsystem/autonomy`, created 2026-11-06 | ADR-014 |
| Q-02 | Rename the `knowledge` repository? | Yes, to `youtube-answers`; the owner renames it when M19 starts (no design dependency) | M19 |
| Q-03 | Which machine is the `home-hub` cell? | Answered: the `realsystem/homelab` server on single-node k3s (ADR-019) | M6, M14 |
| Q-04 | Owner root key custody | Hardware key (YubiKey or SoloKey) plus a paper backup. Root rotation re-pins each cell by hand (ADR-016) | M3 |
| Q-05 | Hosted Tailscale or Headscale? | Hosted Tailscale; revisit at M14 | M14 |
| Q-06 | Cloud providers for `site`-privacy farm data | Cloud only for owner Q&A. Assessments stay on local models. Node data (`/ask`) never goes to a cloud (ADR-017) | M7 |
| Q-07 | Monthly budget for cloud LLM usage | Cloud endpoints are off until one is configured; each endpoint then needs a token and call cap in C12 budgets before it is used. The first cap is set when the first cloud endpoint is added | M7 |
| Q-08 | `jarvis` on GCP | Out of scope (ADR-017) | none |
| Q-09 | Archive `thequeue`, `fuel_economy`, `hw`, pre-2025 repos | Archive; an owner action on GitHub that does not block the design | any time |
| Q-10 | `airshipit` repos in this system? | No | none |
| Q-11 | Approval channel beyond Telegram | Telegram with the owner's TOTP for every state change (ADR-018). A web console is view-only; passkey approvals are a later ADR | M6 |

## 3. Technical questions: resolved or turned into verification items

| # | Question | Status |
|---|---|---|
| U-01 | OpenSprinkler and RPS behaviour | Owned by `farm_automation` (architecture §16, Phase 4). Not an Autonomy design question |
| U-02 | Can HA scope a non-admin user enough for the write path? | Design does not depend on it: the adapter enforces an allowlist and the read path uses a read-only token (R-06). Verified for the write path at M13 acceptance |
| U-03 | DBOS SQLite support | Deferred with ADR-006 until its revisit condition |
| U-04 | Vector extension for C15 | Deferred: spike at M19 |
| U-05 | Telegram bot-to-bot as a machine path | Resolved: not used. Peers talk by signed requests over the tailnet or LAN (ADR-018) |
| U-06 | Can the add-on packaging host the cell and the adapter with separate credentials? | Resolved: two add-ons. `autonomy-station` has `homeassistant_api` only; the node bot add-on has its own Supervisor role (ADR-018, amended). The station's status reaches the bot over a read-only endpoint |

## 4. Verification items (need hardware, not design decisions)

IT-90 (Field Station 24 h on a Pi: 300 MB, 5% CPU); the add-on on aarch64; whether `/host/reboot` needs Supervisor role `admin`; the first run of the farm packages in a real Home Assistant; the two-node lab on a real machine. They are tracked in the test sheet and the progress notes, and a failure changes the implementation, not this design.

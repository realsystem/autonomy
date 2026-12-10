# ADR-019: The `home-hub` cell runs on single-node k3s

**Status:** Accepted · 2026-12-09 · supersedes [ADR-011](ADR-011-python-go-no-kubernetes.md) in part (the `home-hub` cell's host runtime only)

## Context

ADR-011 chose containers and systemd and ruled out Kubernetes, because at Autonomy's scale its operational overhead brings no benefit [D]. Q-03 asked which machine is the `home-hub` cell [Q].

The owner has since built a home server for more than Autonomy: Supermicro X10, 64 GB RAM, NVMe and four HDD bays, Ubuntu Server 26.04 [V]. The software is in `realsystem/homelab`. It hosts unrelated home services next to Autonomy, so it needs to bin-pack many services with isolation and priorities. That is ADR-011's own revisit condition, met on this one host.

The overhead ADR-011 feared is already paid on that host, and the host is fully automated:
- Ansible host layer and Flux GitOps.
- ZFS snapshots with off-site backups.
- Signed deploy tags and drift checks.
- Upgrade rollback and quarterly restore drills (homelab ADR 0016–0018) [R].

## Decision

**The `home-hub` cell is the `realsystem/homelab` server, and its host runtime is single-node k3s.** This answers Q-03.

Limits that keep the rest of ADR-011 intact:
- **Only `home-hub`.** The VPS, field station, edge and HAOS nodes keep containers, systemd and add-ons (ADR-011, ADR-018).
- **Packaging stays portable.** Components ship as the same OCI images, compose files and systemd units they ship as today. Each component must still run from those on a non-k3s host. The homelab repo carries the Kubernetes manifests that wrap these images; Autonomy repos do not.
- **No Kubernetes API dependency.** Autonomy code does not call the Kubernetes API or depend on Kubernetes objects. Configuration arrives as files and environment variables, and secrets as files from SOPS/age (ADR-013), whatever the runtime.
- **Same contracts.** Envelopes, signing, registry, the peer protocol and the lab do not change. The homelab repo follows the lab contract (`lab/lab.sh`) and uses edge_server's heartbeat protocol to report to the off-site monitor [R].
- **Releases unchanged.** CI-built signed tags, as ADR-011 says. The hub applies only OpenPGP-signed homelab tags [R].

## Alternatives

| Alternative | Why not |
|---|---|
| Keep compose/systemd on the hub (ADR-011 as is) | The host runs many non-Autonomy services; the owner wants scheduling, priorities, network policy and GitOps across all of them |
| Kubernetes for every cell | Overhead with no benefit on a 1 GB VPS, a Pi or HAOS; ADR-011's reasoning still holds there |
| Nomad on the hub | Smaller ecosystem for the home services the owner runs; homelab already chose k3s (homelab ADR 0001) |

## Consequences

- Q-03 is answered. M6 and M14 target this host for the hub components: Owner Console, C15, A02/A03, the C07 worker and the archive.
- Hub upgrades and rollback (OPS-004) run through homelab's upgrade playbook and Flux HelmRelease rollback, not compose.
- The `home-hub` row in distributed-runtime.md becomes `host` (Ubuntu, k3s) for this cell. Packaging as `compose` must keep working for other hosts.
- A failure of k3s takes down the hub cell's Autonomy components together with the other home services. Other cells keep working without it, as with any hub outage today.

## Evidence and references

- [R] `realsystem/homelab`: ADR 0001 (k3s), 0016–0021, `docs/REQUIREMENTS.md`, `lab/lab.sh`.
- [V] Owner hardware inventory (homelab `docs/HARDWARE.md`).
- [D] This ADR.

## Revisit when

- Autonomy code needs a Kubernetes API.
- A second Autonomy cell would also move to Kubernetes.
- The homelab server stops being an always-on host.

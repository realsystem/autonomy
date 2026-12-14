# Note: what NASA's reliability and remote-control practice means for Autonomy

Status: design note, 2026-12-14. **Not a decision.** Nothing here changes the Final 1.0 design; each proposal below says
where it would land (an ADR, the spec, a runbook) if the owner adopts it. Written from NASA handbooks, mishap reports and
mission accounts (list at the end). Nothing in it was implemented or tested.

## Why

NASA operates machines it cannot touch, over links that are slow, broken or silent, for years. Autonomy's cells are in a
milder version of the same position: a farm with a flaky link, an owner on a phone, software that acts on the physical
world. The owner's priority (2026-12-14): **a node that acts wrongly is worse than a node that is quietly broken.** That
puts the weight on hazard discipline and a safe state, not on uptime.

## What NASA does, in short

| Practice | What it says | Source |
|---|---|---|
| Defined safe state | After a fault the craft goes to a safe, sustainable, ground-commandable, power-positive state with a radio link, long enough for the planned contact schedule (about 14 days is typical), and keeps detecting faults while there | NASA Software Engineering Handbook, fault protection and "Initialization-Safe Mode" |
| Minimal boot | Startup reaches a known safe state; after repeated failed restarts, restart with progressively less reliance on preserved state (for example without the file system) | same |
| Recovery can be the failure | Spirit's flash file system filled RAM at every boot and the health monitor reset it again and again; a command to run without flash got it back | Spirit FLASH anomaly paper |
| Command-loss timer | A timer restarted by every ground command; if it runs out the craft assumes its receiver failed and restores comms or safes itself | JPL and CCSDS practice |
| Beacon monitor | The craft summarises its own health and sends one of four tones saying how urgently it needs contact | Deep Space 1 |
| Load shedding | Apollo 11's executive dropped low-priority radar work during overload and told the crew it had | Apollo 11 program alarms |
| Hazardous commands | Known safe state at start; prerequisite checks; reject out-of-sequence commands; no single event may start a hazard; an override of a safety function needs two independent operator actions; notify on execution; inhibit status visible | SWE-134, hazardous-commands guidance |
| Inhibits by consequence | Three independent inhibits where life is at risk, two where mission or system loss is possible; independence verified in operation | NPR 8715.3C |
| Independence | IV&V is independent technically, managerially and financially | NASA IV&V programme |
| Interfaces | Mars Climate Orbiter was lost to a units mismatch that the checks did not catch | MCO mishap board |
| Staged remote repair | Voyager 1: read-only memory dump, diagnose one chip, then small test patch, then full fix | Voyager blog |
| Store and forward | Persistent storage and hop-by-hop transfer to survive interruption | RFC 4838 |
| Goals, not scripts | Perseverance's onboard planner replaced fixed sequences; humans set goals and constraints | Mars 2020 papers |

One difference: NASA's autonomous fault protection is usually not required to defend against sabotage or operator error
(KSC preferred practice PD-ED-1243). Autonomy's owner phone and Telegram link are part of the attack surface, so the
governance and TOTP design stays as it is.

## Where Autonomy already matches

- Safe state: sticky `hold` mode (survives restarts, cleared only by an owner-signed resume) and physical protection below software (governance §8; farm design safety order).
- Command-loss behaviour in slow form: grants expire (R2 at most 7 days, R1 at most 30) and an agent whose grant lapses offline drops to A1.
- Store and forward: per-producer `seq`, outbox, resumable sync, queued alerts.
- Hazard discipline: PDP default deny, `params_hash` binding, action state machine, owner TOTP for every state change, verification by an independent path (ST-12).
- Graded recovery: the four layers L0 to L3, with L2 only after L1 fails twice.
- Independent inhibits: farm design D4 (the pump is permitted only while a zone is open), controller max durations and sequence timeouts, relief valve or pressure switch as the stopgap.

## Proposals

Each is small and can be taken or dropped alone.

**P1. Name the ladder.** One story per cell, visible in the heartbeat and `/status` as one level:

1. **Nominal**: acts within its grants.
2. **Degraded**: a dependency is lost. Observation and R0/R1 continue; alerts go out; recovery runs through L0 to L3 with a reset budget (P5).
3. **Hold**: set by the owner, by policy, or automatically. Only owner-initiated actions run. Sticky.
4. **Safe**: observation and the owner channel only (see P3 for the bot); physical protection does the real work.
5. **Recovery**: owner-led and staged; each step restores more state and more autonomy.

Lands in: governance-and-authority §8 (an amendment through an ADR).

**P2. Show owner contact; no new rule.** `/status` and the heartbeat carry "days since last owner contact" (last
authenticated owner message or approval). No automatic step-down is added; grant expiry already bounds R2 and most R1.
Revisit after a few months of real numbers. Lands in: telegram-messages.md (a Host or Peers line) and the heartbeat payload.

**P3. Safe start for the node bot (the bot only).** What "boot" means here: what the bot does when it starts after a
crash. Today a failing feature switches itself off with a log line (governed actions, the fleet control plane, `/ask`),
but a corrupt state file can still make the bot crash on every restart, and the bot is the owner's only voice.

- Trigger (proposal): 3 starts that end in a crash within 10 minutes, counted in a small separate file that does not depend on the other state.
- In safe start the bot keeps the Telegram link, `/status`, `/id`, `/help` and the basic watchers and alerts. Every state-changing command and every optional feature stays off.
- It sends one message in the shared layout: `⚠️ Safe start [<node>]`, why (for example "governance state unreadable"), and the next step.
- It leaves safe start only after the owner restarts it, or after a clean run of a set length (to decide).
- Not checked: whether the owner already gets a message today when a feature switches itself off at startup.

Lands in: `edge_server` (implementation); a line in telegram-messages.md for the message.

**P4. Hazard discipline as a short rule set.**
- Every R2 action that changes the physical world has at least **one independent physical inhibit** (owner decision, 2026-12-14). Example: a pump must not run indefinitely on a fault; the controller's maximum run time and the pump interlock are the inhibit, not Home Assistant.
- Prerequisite checks (mode, parameters, freshness) before every R1 or R2 action, with the result in the audit record.
- No single software event can start a hazard; an override of a safety function needs two independent actions (a command plus the owner's TOTP counts).
- Out-of-sequence commands are rejected where it could matter.
- Inhibit status is readable (what is blocking this action, and why) in `/status` or the console.

Lands in: governance-and-authority (risk classes) and the action-gateway contract; the farm design for the pump.

**P5. Reset and retry budgets.** Every automatic restart loop (L1 actions, container restarts, watchdog resets) has a
budget and then escalates: after the budget, stop retrying, go to the next layer, and tell the owner. Spirit's resets
backed off (15, 15, then 60 minutes); a loop with no budget turns a fault into an outage.

**P6. Units in contracts.** Today observations carry `unit`, but grant bounds (`value_range {min, max}`) and action
parameters are bare numbers, and the unit is implied by the action type. Proposal: an action type declares each parameter's
unit, the evaluator rejects a proposal or bound that disagrees, and the conformance suite checks it. Checked: the schemas
under `spec/schemas/v0`, the contract examples and the core code; not every adapter definition. Lands in: spec (a
contract change, so `spec/CHANGELOG.md` and fixtures).

**P7. Priority classes on a small node.** Under load, shed in this order: reporting and agents first, then optional
features, then peer traffic, then owner commands, then alerts; physical-world observation and the owner channel last.
When something is shed, say so (the 1202 alarm was a message to the crew). Lands in: distributed-runtime §7 and the
Cell Runtime (C10) contract.

**P8. General anomaly responses.** Pre-agreed, short, written when calm. Not per sensor.

| Anomaly | First response | Then |
|---|---|---|
| Owner unreachable | Continue within grants; show days since contact | Grants expire on schedule |
| A node goes silent | Peers alert after the suspicion window | Owner decides; no peer acts on it |
| Sensor invalid or stuck | Rules ignore it; flag it | Alert if it persists |
| Controller unreachable | Physical layer and stored programs carry on | Alert; no new actions |
| Action contradicted by verification | Incident and demotion check | Owner reviews; undo proposed, not run |
| Bot or add-on crash loop | Safe start (P3), reset budget (P5) | Owner restarts after reading the message |
| Update fails | Roll back where the platform can; keep the previous version | Owner decides |
| Low power or disk | Shed by priority (P7) | Alert; stop optional work |
| Clock wrong | Envelope freshness rejects stale messages | Alert; fix time source |

Lands in: the Stage 4 runbooks (observability-and-operations §5).

## Not proposed

- Redundant hardware and triple voting: out of budget, and the farm's physical layer already covers the worst cases.
- NASA's review boards and paperwork: we take the principle (decide in calm, record why), not the process.
- Coding-rule sets such as JPL's Power of Ten: they target C. The nearest equivalent here is the existing lint, type and test gates.

## Open points

1. P3: the crash threshold, the clean-run length for leaving safe start, and where the counter file lives on each platform (Linux host, HAOS add-on).
2. P4: what counts as a physical inhibit for each R2 action type, starting with the pump and the master valve.
3. P6: whether unit mismatches are a spec 0.7 change or a stricter rule on action-type manifests.
4. P1: whether the ladder levels appear in the heartbeat payload (a contract change) or only in `/status`.

## Sources

- NASA Software Engineering Handbook: fault protection and Initialization-Safe Mode (https://swehb.nasa.gov/x/eQMfBg); SWE-134 safety-critical software requirements (https://swehb.nasa.gov/display/7150/SWE-134+-+Safety+Critical+Software+Requirements); hazardous commands (https://swehb.nasa.gov/x/iACOBg).
- NASA Fault Management Handbook, NASA-HDBK-1002, draft 2 (https://nasa.gov/wp-content/uploads/2015/04/636372main_NASA-HDBK-1002_Draft.pdf).
- NASA IV&V programme (https://www.nasa.gov/wp-content/uploads/2018/01/ivv_program_brouchuresswassurancefinal_sm.pdf); independence of hazard inhibits (https://www.nasa.gov/sites/default/files/1-7a-independence_of_hazard_inhibits_in_scs.pdf).
- The Mars Spirit FLASH anomaly, Reeves and Neilson (https://www.cs.princeton.edu/courses/archive/spr08/cos333/mars.rover.pdf).
- Mars Climate Orbiter mishap investigation board, phase I (https://llis.nasa.gov/llis_lib/pdf/1009464main1_0641-mr.pdf).
- Mars Pathfinder priority inversion, Reeves (https://www.cs.unc.edu/~anderson/teach/comp790/papers/mars_pathfinder_long_version.html).
- Deep Space 1 beacon monitor (https://www.jpl.nasa.gov/nmp/ds1/tech/beacon.html).
- Apollo 11 executive overflow alarms, Cherry (https://ibiblio.org/apollo/Documents/CherryApollo11Exegesis.pdf).
- Voyager 1 recovery, 2024 (https://blogs.nasa.gov/voyager/2024/04).
- Delay-tolerant networking architecture, RFC 4838 (https://datatracker.ietf.org/doc/html/rfc4838).
- Mars 2020 onboard planner (https://ai.jpl.nasa.gov/public/documents/papers/parjan-ieee2024-m2020.pdf).
- KSC preferred practice PD-ED-1243, fault protection (https://extapps.ksc.nasa.gov/Reliability/Documents/Preferred_Practices/1243.pdf).
- Deep Impact loss, 2013 (https://www.nationalgeographic.com/science/article/130920-deep-impact-ends-comet-mission-nasa-jpl).

Press accounts (Voyager, Apollo, Deep Impact) were used for context only; the cause of the Deep Impact failure is as
reported at the time, not from an official investigation report.

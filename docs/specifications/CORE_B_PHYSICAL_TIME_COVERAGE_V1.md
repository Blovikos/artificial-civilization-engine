# #217 Core B physical UTC coverage witness v1 (staged, opt-in)

**Owner:** Core Engineer. **Source:** main a83c80edb7b8aa2936ecfada847281fabd6aebb2.
**Status:** engineering-only staged repair / Biology #225 signoff pending / independent QA #228 pending / **HOLD scientific interpretation**.
**API:** certify_b_physical_time_v1(store, world_id, required_days=None).
**Version:** core.b_physical_time_coverage.v1.

## Defect and provenance (audit)

* Legacy renewable_economy.py uses advance_buyer_needs(..., resident_ids=None) in the uninvited six-firm historical cohort. household_market.py then selects **demand notices**, not all persisted residents; historical seed77 30/90 reported six need updates and 12 observed snapshots per day.
* The daily hunger marker reports elapsed_seconds=86400 but derives daily_hunger from **one shared** already_elapsed_seconds; it does not persist individual [from_utc,to_utc) physical coverage, full thirst/energy accrual, or 12 individual UTC checkpoint receipts. It is not evidence for a 12-body 30/90-day starvation denominator.
* renewable_economy.py can move its world to start + day through store.save_world(world) at the beginning of a scenario iteration; **a nominal day is not proof that each body has advanced**. Historic datasets must be retained and marked stored snapshots / unverified physical time coverage. Do not silently switch buyer selectors or scenario defaults.
* Signed production B (ResidentActivityLifecycleV1) instead uses one BEGIN IMMEDIATE, BiologyPhysicalTimeAdapterV1.advance_all_persisted for all 12 real seconds, then one clock/body commit. Its actor-local core_activity_physical_receipts_v1 carry world_id, boundary_id, actor_id, from_utc, to_utc, elapsed_seconds, body digests and Biology carry; every UTC midnight has 12 committed core_activity_day_snapshots_v1. Economic due actions and real sleep/food/water complete after passive advance, not as fictitious interval credit. Existing action results/IDs are unchanged.

## Additive contract, authority and scope

certify_b_physical_time_v1 is a **read-only** consistent SQLite transaction. It never edits world, body, money, material, action, event or memory; it is not a provider or causal writer. It requires explicit production B livelihood enrollment and Biology physical v1 (not fixture-only B), a complete canonical 12-person population, versioned physical carries bound to current body snapshots, and absence of RC3 writer enrollment.

The certified segment begins at the **signed livelihood enrollment UTC**. The verifier checks each core_activity_boundaries_v1 entry as part of a gap-free, non-overlapping [start_utc,end_utc) chain to the **persisted** WorldState UTC head, consecutive ticks, a matching Core causal boundary event, exactly 12 matching signed per-actor Biology receipt IDs with the same interval and nonzero seconds, and exactly 12 state snapshots for *each actual midnight boundary*. Each day snapshot's 12-body digest must equal the atomic boundary after_body_sha256. No observer-created daily hunger event is accepted as physical evidence. Current carries must be individually consistent with persisted bodies. Missing/extra/orphaned/forged receipts, foreign identities, malformed versions, RC3/B dual writer, head mismatch or body mismatch **fail closed**.

A deterministic report includes charged_seconds_per_resident, physical_person_seconds, persisted from_utc and head_utc, verified actual midnight checkpoints and virtual_days_elapsed = floor((head - enrolled_at)/86400). This is **engineering time coverage, not a survival, calorie or social result**. A required_days request checks real elapsed seconds and cannot infer that duration from scenario days; v1 verifies up to 90 requested days only when a separate immutable signed B90 enrollment is present; ordinary B remains D30.

## Compatibility, migration, rollback

No SQLite migration is needed: this versioned **observer** reuses existing signed B receipts/indices, and never mutates older world/snapshot contracts. It does not alter advance_buyer_needs, legacy renewable_trial, RC3 enrollment, B scheduler, ID/fingerprint semantics, Biology rates, paid meals, paid work or market laws. Older paid-B receipts before a signed livelihood migration are not automatically reclassified; the verifier fails closed if they cannot form the signed segment from the enrollment. Deployment rollback is removal of this read-only API, with underlying persisted B receipts unchanged. No unsafe automatic downgrade is allowed.

**Important present limitation:** Ordinary B v1 remains capped at 2035-01-31T00:00Z; only enrolled B90 runs may reach 2035-04-01T00:00Z. Core #231 provides an explicitly versioned, durable B90 writer/horizon opt-in; Biology #225 and Research #227 remain approval gates. This staged witness deliberately makes **no** 90-day certification and cannot repair old 30/90 raw reports retroactively. The root legacy defect still requires a separately approved opt-in causal scenario replacing demand-notice pseudo-time with real validated intervals; do not mutate the old protocol.

## Test gates

tests/test_core_b_time_coverage_v1.py covers 12 idle residents (including never-invited buyers/workers), two real days and complete midnight bodies, real paid work with another eleven passive bodies, read-only repeat/restart, missing/stray/forged physical receipts, incomplete/foreign day evidence, bad UTC head, body/carry CAS, missing boundary, RC3 contamination and injected SQL rollback/fresh continue. Existing B livelihood and RC3 negative suites remain unchanged. Require canonical focused/full 3.11/3.12 completed/success at exact final SHA plus independent QA #228.

## Owner handoff

Core requested signed Biology #225 determination that disjoint carried Biology v1 receipts establish actual hunger/thirst/energy passive accrual even when a time-bearing work/rest/food completion happens at the interval end; no rates were modified. Economist #226 owns paid-transaction reporting; Research #227 owns 30/90 denominator validity. Until these signatures and QA #228 are complete, treat this as a **partial mechanical proof, HOLD / NO MERGE** and do not schedule new survival cohorts.


## #247 Borrowed read-only SQLite snapshot ABI (integration-only)

The optional `connection` argument requires a **caller-owned**, already active `BEGIN` transaction with `PRAGMA query_only=1`, `main` bound to the **same canonical on-disk database file** as `store`, and no attached/TEMP databases. `file:` store URIs and `:memory:` database handles are not accepted for this borrowed audit ABI. A connection with any prior DML (`total_changes != 0`) is conservatively rejected, because changing `query_only` after uncommitted writes would otherwise expose the caller's uncommitted state. Because SQLite excludes DDL from `total_changes`, the pinned borrowed `main.sqlite_master` and `schema_version` must also match a separate **committed, read-only schema witness** of the same file; uncommitted `ALTER TABLE` / `CREATE TABLE AS SELECT` and concurrent schema drift fail closed. This schema-only comparison does not supply world evidence or replace the one shared v1/v2/Economist snapshot. This intentionally may reject a reused connection with *committed* past writes: callers should borrow a fresh audit connection, as the existing Economist report does. Neither Core verifier starts, commits, rolls back, or closes a borrowed transaction. Read-only schema access pins the snapshot before evidence reads. A verifier exception leaves the transaction under caller control. All failures use the verifier's existing exception type.

`connection=None` retains the pre-existing standalone short read transaction; no snapshot, persistence, action, writer, clock, physiology, or report-result schema changes. The paired real v1→v2 integration tests and independent negative borrowed-connection cases are in `tests/test_core_b_borrowed_snapshot_abi_v1.py`. This is a fail-closed SQLite observer boundary, **not** proof against a privileged process capable of replacing every historical database record; full B30/B90 and Economist provenance approvals remain external gates.

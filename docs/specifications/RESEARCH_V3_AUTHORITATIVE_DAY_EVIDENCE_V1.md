# ACE Core #158 — RC3 authoritative UTC body-history contract v1

**Status:** engineering candidate; requires Biology #159, Economist #160, Lead #156 and independent QA #132 review. **Base:** main `dc132c3285b065a96fc47d2e2625f143c475aac5`. **Research:** draft PR #157, not a run authorization.

## Problem and invariant

A final persisted virtual clock and twelve terminal ages cannot reconstruct a historical 12×30 series of physical needs. `StrictStudyClock` receipts are observer artifacts, not same-commit history. No observer, provider, or research script may invent prior body states or advance the world. Authoritative action/quiet elapsed seconds, whole-population biology, due events, world/character snapshots, and evidence must commit or roll back together.

## Scope, enrollment and authoritative API

An opt-in study enters `ace.v3_resident_day_evidence.v1` **once** when `StudyDispatcher` is created with an immutable economic slot plan, persisted world at `2035-01-01T00:00:00+00:00`, tick=0 and all twelve `resident-000..011`. Enrollment is versioned in `core_v3_day_evidence_enrollment_v1`; reopening an existing enrollment is idempotent. Other legacy/non-dispatcher v3 worlds are untouched and cannot be silently retroactively enrolled. **No backfill**: a mid-run world lacking earlier samples must fail closed (technical HOLD), not synthesize history.

`record_v3_boundary_transition(connection, before_world, after_world, before_people, after_people, cause_kind, cause_id, event_ids, domain_receipt_ids)` is called only by `SQLiteStore.commit_step` (including rejected 60-second actions/harvest) and `CoreWorldIntervalEngine.commit` (ordinary quiet). Both already enforce full twelve-person CAS, correct duration and UTC-midnight/economic-event caps under `BEGIN IMMEDIATE`, as well as the same-writer Biology, physical adaptation and economic settlement.

The first committed positive interval records the twelve **actual prior** opening bodies at day 0. An action/quiet interval **ending precisely at** a UTC day boundary records twelve **actual committed post-interval** bodies at day index 1..30, including a quiet last six-hour tail. All other transitions verify earlier coverage and append no day-end rows. A due-at-head zero-second drain changes no body, creates no day row, and retains its own authoritative receipt. Cross-midnight actions must be rejected or dispatched in lawful smaller intervals; there is no second calendar clock.

## SQLite schema and integrity

* `core_v3_day_boundaries_v1`: (world, day_index 0..30) PK; exact UTC boundary, tick, world and full-population SHA-256, previous boundary SHA-256, boundary SHA-256, cause kind `action|quiet`, action/interval ID, event IDs and domain receipt IDs.
* `core_v3_day_bodies_v1`: (world, day_index, resident_id) PK; canonical JSON **BodyState only**, body SHA-256. Full body includes `age_days,health,hunger,thirst,energy` and `physical_condition.acute_fatigue`; if Biology omits physical condition the export fails closed instead of assuming zero.
* INSERT-only database triggers reject UPDATE/DELETE on evidence tables. All rows are written in the SAME connection/transaction after authoritative domain/event/action receipts but before commit, and rollback follows ordinary SQLite semantics. Hash links bind all twelve body payloads and boundary reference sets. A privileged DBA who can drop triggers and rewrite every hash can forge a chain; this is not an externally signed audit log or event sourcing.

`export_v3_day_evidence(store, world_id, require_complete=True)` opens an **SQLite read transaction**, validates all hashes/contiguous day indices/UTC instants/12 IDs/committed causal action or interval/event IDs, and checks terminal world+full-body snapshots. Full export requires persisted head exactly `2035-01-31T00:00:00+00:00` (exclusive study end), **31 boundary manifests, 12 opening + 360 day-end resident records**. `require_complete=False` supports read-only, explicitly incomplete diagnostics. Neither export writes SQLite nor mutates physiology. Bodies contain location as a body field; exports are for authorized engineering/research audit and must never be injected into an actor's perception or LLM context. Cognition, memory, private plans, wallets and personal routes are not present in the body payload. An event/receipt reference is not proof of purchased-and-eaten material/financial lineage.

## Compatibility and rollback

No alteration to world/character JSON schema, domain laws, economics, provider inputs or existing `StrictStudyClock` v1/v2 receipt semantics. Additive tables/triggers are created by `SQLiteStore.initialize`. Existing SQLite databases can load normally; RC3 enrollment of an elapsed world is refused rather than historical repair. All clock/12-body changes, domain effects, boundary rows, and action/quiet receipts roll back if any evidence INSERT fails. Exact action/interval replay returns its original receipt and never appends a second boundary. Restart reloads the persisted manifest, not an observer cache.

## Tests and dependencies

`tests/test_v3_day_evidence.py` uses genuine `StudyDispatcher.step()` for opening, UTC midnight, uninterrupted 30-day horizon, quiet terminal tail, restart, action replay, cross-midnight rejected action, exact-minute accepted denial, injected failure after twelve SQL rows, immutability trigger and corrupt/missing history. This is **one bounded offline engineering fixture**, not a five-arm/80-world scientific series. Prior economic, biology, time, and scheduling tests remain in the full Python matrix; the new file is also in `paid-food-fast` for Python 3.11 and 3.12.

**Biology #159** owns the meaning of each field, including energy-depleted E0.15 vs actual acute fatigue; Core only captures the existing physical states. **Economist #160** owns the purchase/payment/material join and permissible sanitized economic receipt interpretation; Core only records existing receipt IDs. **Research #157 / Lead #156** own endpoint/preregistration validity. **QA #132** independently verifies no actor-context leaks, tamper/fault paths and final-sha CI. No experiment launched.

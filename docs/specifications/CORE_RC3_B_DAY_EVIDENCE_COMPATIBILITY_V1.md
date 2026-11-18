# Core #201: RC3 authoritative day evidence and opt-in B compatibility (v1)

**Base:** main `b8f0fb43cb7714c0158d39a8e79af0b5c22127ba`, merged Lead PR #200. **Immutable RC3 input:** Lead PR #185 at `6c2c9410b7907d8a11ddb06a7da0690bab892e0f`. The #185 branch is not modified.

## Problem and invariants
RC3 is a strictly enrolled serial Research v3 StudyDispatcher world using append-only day-boundary proof. B is a separate experimental opt-in overlapping activity lifecycle with its own SQLite writer, resource reservations and 12-body physical carry. Neither writer may claim the other writer's history or clock advancement. No extra time, production, physiology, wages or food arise from evidence reporting.

## API and transaction boundary
- `enroll_v3_day_evidence(store,world_id)` uses BEGIN IMMEDIATE and refuses a B mode property or persisted `core_activity_schema_v1` marker. It requires 12 opening residents, immutable dispatcher plan, correct start clock, and no retrospective backfill.
- `ResidentActivityLifecycleV1.install_schema(world)` uses BEGIN IMMEDIATE and refuses a previously enrolled `core_v3_day_evidence_enrollment_v1` world. Neither path changes the other's contract.
- RC3 action `SQLiteStore.commit_step` and quiet `CoreWorldIntervalAuthority.commit` append day evidence *inside their existing authoritative transaction* after world, all 12 bodies, events, receipts and economic due effects are settled. RC3 boundary helper additionally refuses B-marker corruption and cannot itself advance time.
- B `start` / `advance_to_next_boundary` / `complete` retain exclusive 12-body CAS and never append RC3 evidence. Legacy `commit_step` and quiet drains remain prohibited for opted-in B.

## Schema, compatibility, recovery
RC3 adds only `core_v3_day_evidence_enrollment_v1`, `core_v3_day_boundaries_v1` and `core_v3_day_bodies_v1` with immutable history triggers. Existing snapshot versions, B activity/carry schemas and economics/biology adapters are unchanged. Existing serial worlds without enrollment are not automatically certified. Unknown mixed markers fail closed. Replayed action/quiet IDs cannot append duplicate clock, bodies or receipts. Crashes during append roll back the writer, including world time and other domain SQL. Read-only export checks 12 opening and 360 day-end bodies, hash chain, terminal timestamp and committed causal references; it cannot reconstruct absent history.

## Provenance and checks
Of 33 files in #185, five overlap main and receive explicit diff-hunk reconciliation: `app/persistence/sqlite_store.py`, `app/simulation/causal_time.py`, `PROGRESS.md`, `docs/ARCHITECTURE.md`, `docs/ROADMAP.md`. Twenty-six non-overlap files use the original source blobs byte-for-byte. The two remaining RC3 paths (`app/simulation/v3_day_evidence.py`, `.github/workflows/tests.yml`) add only cross-writer gate and focused test registration. Independent RC3 QA #132 source tests and all B QA #190/#191/#193/#197/#199 tests are left byte-identical.

Gate on final integrated source SHA: focused `paid-food-fast` and full `test` on Python 3.11/3.12 (four completed successes). Retain existing RC3 midnight, restart/replay, injected rollback, complete 12+360 evidence, B 12-body, accounting and rights tests; add cross-mode rejection and no-B-evidence negatives. Any bounded seed77 30-day witness is exposed diagnostic evidence, never an 80-world or prospective scientific cohort.

## Rollback and ownership
Rollback by reverting the integration PR before enabling the feature, never by deleting immutable persisted RC3 history or rewriting prior schema. Core owns writer exclusivity, virtual time and persistence; Biology/Economist laws unchanged. Independent QA #132 and Lead #163 must sign off before merge; scientific RC3 cohort remains HOLD/NO-RUN.

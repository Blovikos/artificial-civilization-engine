# Core #178 — Biology #183 + Economist #188 B-boundary integration v1

Status: **review candidate / HOLD; no main merge, no RC3 prospective cohort**.
Provenance: main `dc132c3285b065a96fc47d2e2625f143c475aac5`; Core/Biology
#187 `0db2fbff34da57cfb22aabd90a30589d4fd040f1`; Economist owner
#188 `3d7d26249c5d8f95c74215515345b74c86e8af2f`.
Sources: `CORE_RESIDENT_ACTIVITY_LIFECYCLE_V1.md`,
`CORE_BIOLOGY_LIFECYCLE_INTEGRATION_V1.md`, owner
`ATOMIC_ECONOMIC_ACTION_CLAIMS_V1.md`. Lead decision #178 comment 6974778307.

## Design contract

**Problem:** physical-only #187 cannot carry authentic wages, material
production and loan due on an overlapping activity boundary; #187 also contains
a stale test that expects a late rejection after an unsigned fixture is already
rejected by production migration.

**Invariant and API:** only one Core `ResidentActivityLifecycleV1` writer
and one virtual clock; resident intent is a typed `ActivityStartV1` with
`PaidWorkTermsV1(contract_id, production_order_id)`, *not* a new balance,
wage rate, mineral source, manager fee or completion flag.
`_start_fingerprint` binds the exact work terms to the Core action identity.
The older Biology-only fingerprint intentionally remains byte-identical.
`BiologyEconomyResourcesV1` denies forged Core stock claims.
`BiologyEconomyCompletionV1` uses signed #188 APIs, while
`EconomyDueV1` uses only the existing finance, shipment and freight writers.
The selected adapter types must be production-approved during migration.

**Start** (zero seconds): Core checks opted-in world and twelve exact
persisted actor snapshots under `BEGIN IMMEDIATE`, one actor occupancy,
clock head, contract/worker/workplace and production order. The Economist
writer reserves the exact real signed wage, with no journal debit, tied to
Core fingerprint. Existing organization orders reserve real recipe inputs,
which cannot be double-allocated as arbitrary Core material claims. The
action and its economic hold commit or fail together. Other economic spending
uses owner SQLite cash/material triggers; no unreserved treasury may be spent.

**Advance** (`[t,u)`): one physical carry/body advancement per resident, same
clock, same 12-body CAS and same SQLite connection. Ending funded actions
complete *before* discrete due events. In that writer, a work record posts
balanced wage legs and consumes the held claim, a genuine attributed
organization labor contribution consumes the order's reserved grain and
produces its specified flour only upon actual completion, and manager
compensation is a durable paid/unpaid receipt after paid labor. The fixed fee
is supplied through trusted DI, not a resident proposal. Finally finance
handles a genuinely due loan, which may default after the earlier reserved
wage. Shipment/freight due checks also share the writer.

**Cancel:** released held wage, no pay, no production output, no full-duration
credit. **Replay:** Core action fingerprint, boundary identity, owner work key
and owner fee/order receipts are immutable across restart. A failed writer
rolls back the world, all twelve bodies/carries, payroll, inventories,
reservation, manager receipt, loan state, due event and day histories together.

## Migration, compatibility and safety

Opt-in worlds are never automatically migrated. The existing legacy
`SimulationEngine`, `WorldSimulationScheduler`, and
`SQLiteStore.commit_step` still reject mixing with a B world. New
`core_activity_paid_work_v1` and `core_activity_paid_receipts_v1`
are additive; non-B worlds retain old schemas and semantics. Unknown
adapter/schema and changed-payload action IDs fail closed. If deployment
must be reverted, stop admission and retain durable receipts for review:
do not downgrade an opted-in world into the sequential writer.

This is **not** a complete release of the general B dispatcher. Only
actual signed, pre-funded `work`, `sleep`, finite `drink` are enabled;
`harvest`, `travel`, `eat`, unspecified service/material actions remain
blocked. Production input reservations are owned by existing organization
orders; direct B material-claim consumption for unrelated work is not
invented. Unsupported legacy autonomous production progress fails closed.
The due adapter settles known finance/shipment/freight obligations, not a
generalized ecology/event scheduler. No provider-side actor-limited
knowledge dispatcher, consent/UI, grants publication or automatic same-head
start **batch orchestration** is claimed. Independent QA #189 must challenge
these before any release expansion. All seed worlds created solely for
tests are offline fixtures, not a claim of scientific equilibrium.

## Verification and release gates

`test_no_unsigned_biology_time_or_financial_completion_in_production`
now asserts real *registration-time* rejection, including rollback of
schema creation; a separate test checks forbidden transitions after an
approved installation. Integrated negative probes in
`tests/test_core_economy_integration_v1.py` cover actual loan due at wage
completion, production material accounting, conditional fee, 12 physical
bodies, restart/replay, cancellation, stale population and SQL fault
injection after payroll. All four focused/full Python 3.11/3.12 jobs on
the exact final combined head are mandatory; a queued, draft-skipped,
cancelled or failed job is not a pass. Independent QA #189, Lead #175
and additional bounded offline adversarial review remain blocking.

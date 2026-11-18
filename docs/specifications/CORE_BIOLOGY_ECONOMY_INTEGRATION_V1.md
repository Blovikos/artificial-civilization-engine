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


## E1 provenance import (Core #192; QA HOLD)

Economist #188 signed owner delta `3d7d26249c5d8f95c74215515345b74c86e8af2f` → `ec296d3264c78e8c5eaa10566b6b9a2d09f85fc8` is imported without rewriting economic policy. Work-start reservation and settlement now revalidate registered SQL/JSON employment contract and originating job; material claims require on-site owner/source with immutable claim terms. At production completion, the existing Core `BiologyEconomyCompletionV1.complete` calls `settle_verified_manager_service_in_transaction` on its already-open `BEGIN IMMEDIATE` connection after real work/production attribution and before loan due. The owner writer requires matched real work and labor contribution plus a `wage_payment` transaction and two signed ledger entries; attribution alone never creates management entitlement. The independent unchanged E1 negative `tests/test_qa_189_manager_payroll_provenance.py` and C1 fixture takeover negative `tests/test_qa_189_production_fixture_boundary.py` accompany this integration. A positive manager fee remains payable only from genuinely unreserved treasury cash. This does not attest arbitrary administrator rewrites of all evidence.

Historical sequential saved worlds remain opt-out; no schema reset, second writer, synthetic wages/materials/clock, or scientific RC3 cohort. Approval requires fresh four-job completed/success CI at the **new combined SHA** and independent QA #189. **HOLD / NO MERGE / NO-RUN**.

## Core #195 — authoritative starter adapter handoff (Economist #194)

Owner import: [Economist PR #196](https://github.com/Blovikos/artificial-civilization-engine/pull/196)
at signed head `c55ff0a7ecbe33d835d29225f7cefb09c8f8e239`,
based on Core #192 `a6b43670206a5859b32f4ceab5af3ba17452fdd7`.
This candidate remains **HOLD / NO MERGE** pending fresh integrated CI and QA #189.

**Problem/invariants:** a mutable `world_events.event_json.actor_character_id` is
not a manager entitlement. Core `_starter` uses the Economist version-1
order-starter binding via `load_production_starter_in_transaction` and
`classify_production_starter_in_transaction` on the already-open Core
`BEGIN IMMEDIATE` connection. The classification invokes strict verification
and shares all owner event predicates, including duplicate start rejection. No second writer, generated wage, choice, event,
resource, clock or biology policy is introduced. The worker's real payroll,
attributed labor, flour output, twelve body carries and same-head loan due
remain causally independent of an **actor-only tamper** of the start-event JSON.

**Tampered actor:** the strict verifier fails; the *Economist owner*
classifier (PR #198 @ `82325b9b0aa1fb4add562b2411b1c32e86406d77`)
accepts only an exact canonical JSON-actor-only alteration whose reconstructed
original digest and **full original owner start-event predicate** pass, including
duplicate-start exclusion, SQL/JSON event identity/time/world/order/recipe/
labor/location and binding/idempotency key. Core does **not** catch or
reinterpret a `ProductionStarterProvenanceError`. On a genuine actor-only
attack, Core passes the authoritative bound starter to the owner fee writer:
the writer independently rejects management entitlement, durably recording
`paid=False, reason=unverified_start_provenance` for the real starter with no
fee transfer; independently valid paid work, materials and 12-body time commit.
The substituted event actor never becomes a beneficiary.

**Other corruption:** invalid order/facility/binding, changed SQL event
identity, digest-only corruption, other JSON field tamper, duplicate event,
or **actor-only tamper combined with a duplicate event** raises the owner's
`ProductionStarterProvenanceError` inside the original shared writer. The
transaction fails without any partial world clock, twelve physical carries,
paid work, wage ledger, grain-to-flour conversion, manager receipt, cash
reservation release or same-head loan default; all remain at the pre-boundary
SQL snapshot. No Core alternative verifier is permitted. A missing V1 binding is an unbound historical order, **not** a recovered
manager. The owner writer requires a nonempty manager argument: Core passes an
explicit `unbound-legacy-order:<order_id>` audit marker (not a character identity).
Owner writes `unbound_legacy_order` unpaid; there is no retrospective
binding, founder fallback or fee. This marker is not an admission of a manager.

**Replay/restart/rollback:** the original Core action/boundary fingerprint,
12-body world CAS and existing owner journal/idempotency constraints are
unchanged. Replay after a paid fee with newly corrupt event is rejected by the
owner fee writer; a previously committed Core boundary can return its
immutable historical receipt without repeating any transfer. A fault after
payroll and fee preparation rolls back work, bodies, clock, materials,
management receipt and credit due together. Migration is additive only;
existing sequential worlds are unchanged. Rollback of deployment means
disable new B admission, preserve durable V1 binding/receipt data and do not
reinterpret unknown old orders as eligible.

**Tests/gate:** Core `test_core_195_production_starter.py` covers event-only
attack with a second eligible manager, original manager/worker identity,
full 12-body time, physical stock conversion, ledger wage, unpaid fee,
legacy unbound, SQL/binding/digest tamper rollback, paid-fee later tamper,
fault restart and replay. Independent original QA #190, #191, #193 and newly imported #197 files
remain byte-identical; their results, full pytest matrices on Python
3.11/3.12 and the independent QA #189 verdict must be checked against the
new final SHA, not predecessor or owner-only runs. No RC3 cohort.

## Core #195 — QA #197 mixed-provenance closure (2026-11-18)

Signed Economist owner API PR #198 SHA `82325b9b0aa1fb4add562b2411b1c32e86406d77`
was stacked directly on Core #192 `6142d1172e42f890fb87ce20e5b99ef806a11807`.
Core imports the owner commits unchanged, replaces its partial digest fallback
with the owner typed classification, and imports independent QA #197 exact
blob `7b9eb9f63d92a1fc27312053c2ed045e32f0c68b` without edits. QA #197
combines actor-only forgery plus duplicate start; the negative checks clock,
all twelve bodies, actual work/payroll/ledger, stock, fee, financial balances,
same-head loan status and boundary receipt rollback. Original #190/#191/#193
are unchanged. Opted-out existing worlds, BIology/Economy laws, payment priority,
and SQLite schema stay unchanged; no additional migration or second writer.
Independent QA #197 also supplies the original bounded offline 12-resident
smoke `tests/test_qa_189_offline_b_twelve_residents.py` (unchanged blob
`597e509ce8ea7ffd4d279bb9928459090987f88b`): one real 100-second
shift split into 40s + 60s, all twelve physical receipts per boundary,
wage/paired ledger, stock, exact-time loan default, save/reload and replay.
This is bounded engineering evidence, NOT a scientific 30-day cohort.
Final combined exact-SHA four-job CI and independent QA #189 are release gates. Until checked, HOLD / NO MERGE.

# Core #178 Biology #183 integration — opt-in physical action slice (draft)

**Status:** EXPERIMENTAL / DRAFT / NO MERGE. Sources: verified
`main@dc132c3285b065a96fc47d2e2625f143c475aac5`,
Core #184 `147ec113e018541cb815199e19e2040b6c3fa1e2`,
and Biology #183 `1989fac9398db3f32e3b7d775d57efad84c9658c`.
Lead #185 is a separate RC3 integration and is not imported. Economy #186 remains an owner dependency.

## Problem, contracts, isolation

Core #184 was intentionally a staged durable start/boundary/replay framework.
Without owner physics it never credited real sleep or drinking. This slice
selects **only** Biology-signed `biology.physical_time.v1` and finite
`biology.finite_drink.v1`, using the exact unchanged owner domain code from
#183. It additionally supplies `biology.activity_completion.v1` and
`core.biology_resources.v1` trusted Core-side writer adapters. A dedicated
physical-only no-obligation adapter `core.biology_no_due.v1` is available
for isolated test/prototype worlds. It is NOT a due/payment implementation
for financially active RC3 worlds. Unknown version or legacy downgrade fails
closed. No policy/observer may call the writer directly.

At explicit migration on a verified opt-in world, Core creates the additive
`core_activity_physical_carry_v1` table and initializes *exactly twelve*
`PhysicalTimeCarryV1` rows, each bound to the persisted actor snapshot
SHA-256. It creates physical interval and Biology completion receipt ledgers,
and a versioned finite-water reservation ledger. Missing, extra, malformed,
foreign, or body-mismatched carry is not interpreted as a default value on
subsequent calls. Existing v0 worlds receive no new physical state or
automatic opt-in migration.

At `advance_to_next_boundary`, one `BEGIN IMMEDIATE` and whole-world/all-12
CAS checks all twelve body+carry anchors. Detached copies receive exactly one
partition-stable `PhysicalTimeEngineV1.advance(body,carry,seconds)` call per
real UTC `[t,u)`; each physical receipt stores cause, range, actor,
hashes, changed adaptation/development and carry. The writer persists world
clock, 12 body snapshots/carries, signed completions, resource debits, causal
events, midnight snapshots, and replay fingerprint together. Failure at any
pre-commit stage rolls back all. Callback delivery is not authoritative.

**Order at u:** passive physical elapsed for all 12; pre-existing progress;
admitted fully-authorized Biology sleep/drink completion with deterministic
`(ends_at,phase_order,actor_id,action_id)` order; domain due callback;
new actor opportunities only after boundary returns. Sleep must have 7200
real seconds, receives the previously signed completion-only +0.25 energy
after ordinary energy loss, never on start/cancel/partial action. The Core
boundary now commits Biology completions atomically rather than postponing
terminal effects to a second transaction. The separate terminal route
remains available for zero-time cancellation and old *fixture-only* tests;
real `complete` outside the boundary is forbidden. A crash between writer
commit and observer receipt replays rather than performs effects again.

## Finite water and real ownership

A `drink` start supplies only a canonical resource claim
`water:<source_object_id>` with the source's *exact* authoritative amount,
plus an exact domain-controlled duration. Under the same SQLite writer,
`authorize_drink` rechecks an existing co-located WorldObject, explicit
millilitre origin/stock/capacity/portion/duration/relief, and public ownerless
or owner-only access. The Core writer stores the immutable owner-checked
`FiniteDrinkReservationV1` but neither debits the source nor relieves thirst
until the exact completion boundary. Two actors may not reserve the last
250 ml. Owner-grant rows are reserved in the schema and read with expiry and
revocation enforcement, but **there is no public grant-issuance API** in
this slice: external trusted owner-consent issuance and actor-observation
gating remain blocked. Provider metadata cannot forge a grant.

At completion `complete_drink` revalidates current source/location/owner/
terms/grants and all other reserved volumes, changes only a detached world
object and actor body, and persists those with the 12-carry CAS and one domain
receipt. Replays cannot double-debit. Cancellation releases the reservation
with zero debit/relief. Legacy `quantity` and direct
`ActionExecutor.drink` are prohibited for v1 sources. No water is created,
converted from legacy portions, replenished or inferred from RC3 fixtures.

Bed claims, when supplied, require a co-located real bed WorldObject with
explicit `sleep_asset_type=bed`, `sleep_capacity_slots`, public ownerless
or actor-owned permission. Unclaimed sleep retains the legacy bedless sleep
semantics; no fictional bed capacity is allocated. One actor may have only
one active action.

## Negative tests and release blockers

`tests/test_core_biology_integration_v1.py` covers twelve genuine 7200 s
sleeps, 07:00 split, 08:00 exact due fixture, passive needs/age of all 12,
finite single stock public/owner-only, stale/partial carry, denial/cancel,
fault after Biology completion SQL, restart and boundary replay.
`tests/test_physical_time_v1.py` proves the owner's partition
stability for nontrivial adaptation/growth profiles. Legacy #184 and all
existing suites remain mandatory. The test-only 07/08 callback is **not**
an economic due/loan proof. More negative cases, including issuance/revocation
of owner grants and two physical SQLite writer races, remain QA tasks.

**HOLD for production**: Economy #186 must furnish signed durable
cash/material reservations honored on *all* debit paths, atomic worker and
conditional manager receipts, exact wage-before-loan due priority; do not
simulate or admit work/harvest/pay/paid food. Core must integrate its due
callback and actor-limited perception while preserving confidentiality.
Unknown opt-in schema, failed grant provenance, unsupported economy action
or mismatched carries fail closed; old serial worlds are untouched.
Independent QA #132 and Lead #175 and exact final-sha 4/4 GitHub Actions
jobs on Python3.11/3.12 are required. No science cohort or paid provider
is authorized. Rollback is to cease B dispatch, never rewrite an opted-in
world as legacy or erase committed receipts.


**No-due safety amendment:** `BiologyNoDueV1.next_due_at` refuses any world
without `core_activity_physical_only_no_economy_v1=1` (integer, not bool).
This marker is not a waiver of the real economy: do not apply it to financially
active worlds or rely on it to skip existing obligations.

# Core resident activity lifecycle v1 — staged implementation contract (#178)

Status: **EXPERIMENTAL / OPT-IN / NOT RELEASED** on branch `core/178-activity-lifecycle-v1`.
Source: `main@dc132c3285b065a96fc47d2e2625f143c475aac5`. Owner decision:
[Lead #178, comment 6973415909](https://github.com/Blovikos/artificial-civilization-engine/issues/178#issuecomment-6973415909).
Related design-only [ADR #174](https://github.com/Blovikos/artificial-civilization-engine/pull/174);
Biology #181; Economist's conditional #178 review and #168/#169.
No frozen RC3 cohort, no real Biology/Economist mechanism, and no legacy dispatch change.

## 1. Problem and ownership

The legacy `WorldSimulationScheduler.run_tick` commits one time-bearing actor action
per world tick. Twelve sequential calls to the old sleep executor do **not**
constitute concurrent sleep. B requires one authoritative UTC head, many
durable independently occupied actors, and one SQLite writer. No model,
provider, observer, or report may start or finish an action or edit body/state
except via a trusted Core dispatcher and domain authorizers.

A **proposal** is voluntary and typed; start is a separately validated
committed transition; a start receipt is not a completion receipt. Real
completion must wait the entire elapsed duration. Cancel releases a
reservation without inventing full-duration care/work/material outcomes.
Neither start nor cancellation advances the shared clock.

## 2. Version gate and migration

A world enables this new API **only** with all these explicit world properties:

- `core_resident_activity_lifecycle_v1: 1` (integer exactly, not true/false);
- `core_activity_physical_contract_v1: <exact adapter version>`;
- `core_activity_due_contract_v1: <exact adapter version>`;
- `core_activity_resource_contract_v1: <exact adapter version>`.

`ResidentActivityLifecycleV1.install_schema(world)` requires an exact
persisted-world match and creates additive, per-world version-1 tables:
`core_activity_schema_v1`, `core_activity_actions_v1`,
`core_activity_claims_v1`, `core_activity_boundaries_v1`,
`core_activity_events_v1`, `core_activity_day_snapshots_v1`.
Existing `world_snapshots`, `character_snapshots`, `action_results`,
`world_events`, and legacy scheduler cursor/snapshots are **not** migrated,
rewritten, or reinterpreted at installation. An absent/unknown version
fails closed. This is a separate unreleased Core interface, **not** a
parallel writer or an automatically enabled scheduler.

To roll back deployment, stop dispatching to this opt-in interface and
retain its tables/receipts for investigation; do not roll back a persisted
opted-in world into the legacy runner. No lossy automated downgrade.

## 3. Contract surfaces

`start(ActivityStartV1, world, all12)` requires a stable action ID,
actor/world, action kind from an explicit allowlist, positive duration, UTC
start equal to authoritative head, phase ordinal, and canonical resource
claims. It writes an active action, exclusive occupancy and capacity-bounded
resource reservations, a causal event, and the start receipt **atomically**.
It consumes **zero** virtual seconds. Rights and capacity are obtained inside
`BEGIN IMMEDIATE` from an owner-supplied trusted `ActivityResources`
adapter, never a resident's asserted stock quantity. No overbooking across
active claims is permitted. For now resource claims are a Core hold ledger;
future owner-signed adapters must reconcile this with real inventory, wages
and physical access in the SAME SQLite transaction before real starts are enabled.

`advance_to_next_boundary(ActivityBoundaryV1, world, all12)` may advance
only to the earliest of active action end, trusted due event, unresolved
opportunity, next UTC midnight, explicit horizon, or 2035-01-31 00:00 UTC.
It rechecks all active reservations and actor rights under the writer.
All 12 bodies are advanced exactly once for the real `[t,u)` interval
by an owner-injected partition-stable `ActivityPhysicalTime` adapter;
world clock/tick, 12 bodies, time-progress and due receipts, causal boundary
event, replay ledger and (at midnight) 12 individual daily snapshots
share **one** transaction. No historical day data are filled retroactively.

At `u`, an ending action is **due for separate terminal settlement**:
elapsed time alone never awards sleep benefit, food, water, production or
payroll. A still-active action with end <= head blocks further time advance.
A due or unresolved appointment already at the head also blocks advance.
Neither a missing trusted adapter nor a failed settlement can be represented
as success.

`complete_or_cancel(ActivityTerminalV1, world, all12)` is a zero-time
terminal transition. For completion it requires exact end time, all-12 CAS,
and stable order `(ends_at, phase_order, actor_id, action_id)`. A signed
`ActivityCompletion.complete` must apply actual domain effects and return
durable owner receipts inside the *same transaction* before marking complete.
For cancellation it releases occupancy/reservations without completion
effects; it cannot be backdated after the elapsed end. No full sleep credit
or free wage on decline/cancel. For safe rollback the adapter operates on
cloned actor/body/world objects; no original in-memory mutation is published
until commit. A terminal result is immutable for the action ID.

A `core_activity_events_v1` entry is a developer-side causal audit record,
NOT resident memory. The new event ledger is not yet integrated with
`SQLiteStore.list_events` or the public actor-limited observer. This
boundary must be reviewed before release; never disclose global SQL/actor
plans to a resident provider.

## 4. Replay and concurrency

- The first start for an action ID fixes a canonical SHA-256 request
  fingerprint. Exact replay returns the original durable receipt; changed
  request, kind, duration, actor, resource claim or foreign world rejects.
- Boundary IDs are per-world unique and bind start head, tick, horizon,
  and concrete adapter versions. Exact replay returns the original receipt
  without re-running physical/economic time, including after restart.
- A terminal operation ID and outcome bind immutable terminal receipt;
  conflicting terminal replays and second completion/cancel reject.
- All non-replay mutations compare the exact world JSON and exactly the
  unique `resident-000` to `resident-011` persisted character snapshots
  inside `BEGIN IMMEDIATE`. A partial population or mismatched world aborts.
- A partial unique index prevents two active actions for one actor. Per-resource
  reserved sums and trusted capacities prevent independent actors from
  simultaneously claiming the last lawful unit. A concurrent second writer
  must recheck after the first commits. SQL exception rolls back all writes.
- Core's causal event ID binds world/cause/kind; no observer receipt is
  authoritative. Absence of an observer delivery cannot re-execute an action.

The new writer does **not** call `SimulationEngine.sleep` repeatedly and
does not modify `WorldSimulationScheduler`/legacy `SQLiteStore.commit_step`.
The future dispatch adapter must route opted-in B worlds exclusively to this
writer and forbid mixing in legacy serial/quiet-time advances.

## 5. Signed-contract gates (intentionally closed)

**Biology #181:** old adaptation/development is not partition stable
(`7200 != 3600+3600` for nontrivial fatigue/stimulus). Accordingly,
`APPROVED_PHYSICAL_CONTRACTS` is empty; production time advance fails
closed. Tests can explicitly use `fixture_mode=True` with a fake additive
12-body adapter, not a scientific physiology claim or production setting.

**Economist:** the owner **ACKed** Lead's new B precedence in
[#178 comment 6973585997](https://github.com/Blovikos/artificial-civilization-engine/issues/178#issuecomment-6973585997):
eligible pre-existing production progress, then fully reserved completion
and payroll, then pre-existing discrete dues (shipping, freight, loan,
ecology), then fresh opportunities. With treasury 100 minor, an already
fully reserved wage of 100 minor completes first; the same-head loan of
100 minor defaults without repayment. **The financial implementation
remains BLOCKED**, not the order itself: no writer-safe cash reservations
cover every debit path and no atomic manager-pay receipt yet.
`APPROVED_COMPLETION_CONTRACTS` is empty, so production action completion
is blocked. Any completion/due exact tie also fails closed absent
fixture mode. The test-only completion hook writes no wages/material/rest.
A production integration must reserve spendable payroll cash, protect
competing resource debits, reconcile manager post-work pay inside the writer
and persist owner receipts (not auto-grant wages).

**Opportunities and finite resources:** future trusted owner adapters must
distinguish due obligations from voluntary appointments, capacity, actor
permissions, location, finite inventory and concurrent access. No additional
water or food is minted. No sleep invitation becomes involuntary; occupied
actors may miss opportunities without free time.

**CI and QA:** test-only contracts demonstrate exact [06,08) shared head
and [06,07)+[07,08) split with 12 bodies, lossless reservation/replay,
resource conflicts, multiwriter CAS, rollback/fault injection, final midnight
snapshot and Jan31 cutoff. They do NOT establish partition-invariance of
real Biology, 100-minor payroll/loan precedence, real finite water, or
full end-to-end Research RC3. Those are release blockers for Lead #175
and independent QA #132. No prospective study run is authorized.

## 6. Release/acceptance roadmap

1. Biology #181 signs and proves a partition-stable body-time adapter with
   nonzero adaptation/development; no silent coefficient changes in Core.
2. Economist signs same-time wage/loan ordering, owner-safe source and
   financial reservations and one-writer completion/due callbacks.
3. Core integrates these without duplicating the scheduler; prove 12 genuine
   completed sleeps in 7200s, due at 07:00, canceled rest zero reward,
   finite owned water, 08:00 work/rest conflict, payroll/default ties,
   SQLite restart and full day-history plus actor-limited observer privacy.
4. Independent QA validates negative suite; verify all four
   `paid-food-fast` and full `test` Python 3.11/3.12 jobs **on final SHA**.
   Then request Lead integration review. No direct merge or paid LLM.


## Subsequent independent Biology-only integration candidate (#187, 2026-11-18)

The APPROVED_* sets and production-disable statements above describe the *staged
#184 SHA*, not the later draft #187. Candidate #187 explicitly enables the
signed Biology #183 physical contract **only** for `sleep` and finite `drink`,
completing those inside the same SQLite boundary before due settlement.
Financial actions and the Economist #186 transaction writer remain disabled.
The 07:00/08:00 synthetic due tests do not prove loan/payroll semantics.
See `CORE_BIOLOGY_LIFECYCLE_INTEGRATION_V1.md`. #187 requires independent QA
and final CI before it can supersede this staged release HOLD.

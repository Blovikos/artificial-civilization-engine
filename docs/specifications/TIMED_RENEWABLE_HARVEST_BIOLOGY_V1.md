# Biology & Ecology: time-bearing finite renewable extraction v1

Status: **stacked draft**, Issue #97, depends on Core PR #102 / Issue #95.
Source: `main@0895e27e346f5dba24d6e6648c0d40b73ed1ee64`,
Core `63195823fe34a0240f736b49e989584bca05223e`.
Ownership: Biology controls resource physics and bodily feasibility, Core the shared
clock, action routing and SQLite step, Economist organization and paid labor.

## 1. Causal model and world entities

A voluntary, explicitly proposed `harvest_renewable` action requests a finite
integer quantity from a geographically bounded source, credited to an existing
organization's local stack. No autonomous scheduler or free meal is created.

The authoritative source is the existing `renewable_sources.source_json`:
`source_id`, `world_id`, `location_id`, `resource_type`, `unit`,
`capacity`, `available_quantity`, `opening_quantity`,
`regeneration_per_day`, and `last_advanced_day`. Units are physical scenario
units (e.g. kg), always indivisible positive integer quantities in v1.
`renewable_regeneration` is the immutable per-source daily flow journal.
`renewable_harvests` is an immutable receipt per source/organization/day.
`organization_resources` records the exact same quantity and unit as a
local organization-owned stack. `inventory_cost_minor=None` explicitly means
**unknown cost basis**, not zero; extraction does not create money.

At every valid checkpoint:

```
0 <= stock <= capacity
opening_quantity + SUM(regeneration.generated_quantity)
                 - SUM(renewable_harvests.quantity) == stock
credited organization stack.quantity == extracted quantity
```

No resource is created from event text, a proposed action, or a forged source.

A regeneration journal is valid only when its **ordered exact day keys** are
`0, 1, ..., last_advanced_day` (or empty for `-1`). Each checkpoint has
an integer nonnegative finite flow, day 0 generates exactly zero, and later
entries may not exceed the source's configured regeneration-per-day. The
`(source_id, day)` primary key prohibits duplicates. Both the domain's
read-only source audit and the timed authorization/settlement recheck these
conditions; a COUNT/SUM-equivalent future-day forgery is **not** a real
regeneration checkpoint. The balance equation alone cannot authenticate a
corrupted day index, so **both** sequence and balance must pass.
The in-connection transfer `RenewableResourceEngine._harvest_in_connection`
is shared with the historic instantaneous API. The new adapter invokes it
only from `TimedHarvestAuthority.settle(connection, ...)` under Core's
`BEGIN IMMEDIATE`; it does not issue a second `BEGIN`, `COMMIT`, or clock step.

## 2. Explicit physics, units, provenance

The old `WorldState.schema_version=1` and character/source formats remain
valid. Timed extraction requires **scenario opt-in** via two persisted keys
in `WorldState.properties` (not resident-generated proposal parameters):

```json
{
  "timed_harvest_epoch_utc_v1": "2033-01-03T00:00:00+00:00",
  "timed_harvest_physics_v1": {
    "grain|kg": {
      "seconds_per_unit": 900,
      "max_duration_seconds": 14400,
      "labor_intensity": 0.5,
      "minimum_health": 0.3,
      "minimum_energy": 0.1,
      "maximum_hunger": 0.9,
      "maximum_thirst": 0.9,
      "maximum_acute_fatigue": 0.9
    }
  }
}
```

These values are a **test fixture**, NOT human biological measurements,
recommended economic tuning or default worldwide parameters. The deployment
must select and justify them before opt-in. Each resource type and unit
combination requires separate explicit configuration; no guessed fallback.

`HarvestPhysicalPolicy` rejects missing/extra fields, booleans as integer
parameters, nonfinite floats, and values outside these ranges:

| Parameter | Units | Constraint |
| --- | --- | --- |
| `seconds_per_unit` | virtual seconds per physical unit | integer 1..86400 |
| `max_duration_seconds` | virtual seconds | integer 1..86400 |
| `labor_intensity` | dimensionless load | finite float (0,1] |
| `minimum_health`, `minimum_energy` | normalized body state | finite float [0,1] |
| `maximum_hunger`, `maximum_thirst`, `maximum_acute_fatigue` | normalized body state | finite float [0,1] |

Positive harvest duration is `requested quantity * seconds_per_unit`, not
specified by the LLM. Overlong or cross-day work is rejected rather than
fractionally settled. The UTC anchor describes a **virtual calendar coordinate**,
not another clock. `local_day = floor((world.simulation_time - anchor)/86400s)`
must match the proposed day and the source's **already persisted** daily
regeneration checkpoint. No regeneration occurs automatically during harvest.

Actor preflight requires health/energy/hunger/thirst within explicit gates,
an opt-in `physical_condition` profile to measure acute fatigue, and a
predicted post-harvest state within the same gates. The dry-run copies the body,
applies existing `NeedsEngine.advance` and
`PhysicalAdaptationEngine.advance`, then uses existing
`PhysicalAdaptationEngine.record_labor` for effort. No bespoke hunger or
medical constants are added. The accepted action updates the actual body
**only once** in Core, in the same shared interval that advances every world
resident. Ordinary needs increase hunger and thirst and decrease energy;
the actor additionally pays intensity-dependent energy and fatigue.
The capacity test is conservative and deterministic, **not** medically validated.

## 3. Local authority, conservation and provenance

`authorize(world, actor, request, store)` reads the persisted resource,
opening balance and journals and validates:

- source/actor/org in same world, actor actually co-located with source;
- organization ACTIVE and actor an existing founder or manager via
  `OrganizationEngine._manager` (unpaid administrative extraction only);
- active organization facility at source;
- true virtual day equals request day equals last ecological checkpoint;
- no prior same-org/day receipt for this source, source has positive sufficient
  stock, and finite balance reconciles;
- explicit matching physics, positive bounded duration and body feasibility.

`settle(connection, pre_world, pre_actor, request, terms, end_at, action_id)`
performs the same validation again under the Core lock, refuses changed terms
or completion time, and debits/credits exact material quantities. It inserts
`renewable_harvests`, `organization_resources`, and one
`natural_resource.harvested` event with:
`source_id`, `harvest_id`, `organization_id`, `facility_id`,
`day`, `quantity`, `stack_id`, `resource_type`, `unit`,
`correlation_id=action_id` and the actual completion timestamp.
The returned Core `TimedHarvestReceipt` includes immutable event/receipt/
stack IDs; Core verifies its persisted event before accepting the action.
New timed IDs are deterministically derived from world+action ID, but Core's
action ledger is the **authoritative replay defense**.

If domain checks fail at preflight, the existing Core rejected-action tick
may elapse; no harvest-specific time or exertion is charged. If DB settlement
or later action-result insertion fails, Core rolls the **entire transaction**
back (world time, every body, material, receipts, memories, actions and cursor).
An exact replay returns the saved result without reapplying anything; changed
proposal with same action ID raises. The alternative legacy `harvest()` remains
instant, explicitly a technical limitation and never silently reinterpreted.

## 4. Core contract delta proposed for review

Core #102 v1 authorization initially contains only `duration_seconds`;
there is no way to apply **exertion** to the harvest actor. Stacked #97 proposes
one additive optional field:

```python
TimedHarvestAuthorization(
    duration_seconds: positive_int,
    labor_intensity: float | None = None,
)
```

Core's harvest route passes non-None trusted intensity to the already
existing `ActionExecution.body_effects["labor_intensity"]` path, and no other
body path is added. Core's fake-domain examples keep the None default.
Production `TimedRenewableHarvestAuthority` **always** returns a positive
configured intensity. This wiring change is **pending Core review**; it is
not represented as an agreed common contract until approved.

## 5. Compatibility, rollout and research

No new SQLite schema migration or version bump is required: core v1 adds
its request/receipt ledgers; existing renewable and organization tables stay
unchanged; the only new configuration is additive world JSON properties.
Worlds missing the opt-in keys and bodies missing a physical-condition profile
are readable and continue using legacy mechanics, but **timed extraction denies**.
Disabling authority injection also disables new timed harvest without dropping
historical receipts. On process restart Core reloads persisted world and full
population and checks action ID history before any new preflight.

Core's common clock remains serial. Cross-day harvest, direct worker rights,
contractual wages/payroll, paid extraction, competing labor claims, injury,
dose-specific metabolism, sub-unit physical quantities and automatic overnight
source renewal are outside this v1. Ecosystem replenishment continues through
the already existing explicit daily `advance_day` operations.
No paid-food relief or livelihood coefficients were altered to force survival.
No LLM calls are required.

Biology tests cover real finite stock and inventory, all-body virtual time,
actor exertion, co-location, manager rights, zero and excess stock, invalid
params, future exhaustion, uncheckpointed day, day crossing, opt-in-old snapshots,
voluntary refusal, journal corruption, mid-transaction failure, changed replay
and crash/restart. Core #102's separate fake authority suite remains required.

**Release gates:** final stacked SHA must pass `paid-food-fast` and full
`test` on Python 3.11 and 3.12; since shared engine is involved, rerun a
relevant *offline* matched study with fixed policy before any scientific claim.
No sustainability conclusion follows from unit tests or one seed.

## 6. QA P2 journal tampering and research protocol boundary (2026-11-17)

The QA #99 P2 reproducer replaced a genuine day-0 journal row with day 999
while preserving COUNT=1 and SUM=0. The original material-balance check
therefore accepted a nonexistent checkpoint. The revised check traverses
the persisted ordered day indices, rejects missing/future/negative/duplicate
checkpoints and invalid day-zero/over-rate growth, then reconciles opening +
regeneration - harvested = stock. Checks happen at preflight **and again in
Core's existing BEGIN IMMEDIATE** before any source debit/owned-stack credit.
Independent tests cover a valid two-day journal, malformed indices, the
database duplicate-day key and an injected corruption after authorization:
on settlement error, world/body/time/material receipts are rolled back.
A preflight refusal follows Core's existing 60-second ordinary rejected-action
tick, but receives no accepted harvest interval, additional labor fatigue,
material movement or financial credit. This distinction must remain explicit
in the Research A5 protocol. Old snapshot schema remains v1; no guessed
journal rows or source balances are backfilled.

Research #96 / preregistration PR #101 freezes up-to-6-unit harvest at
**3600 seconds and exactly 0.10 extra actor energy per accepted action**.
Those fixed-per-action terms cannot be represented for *every* positive
quantity by v1's strictly amount-proportional seconds-per-unit and the
existing energy formula `min(0.5, intensity * (seconds/3600) * 0.12)`.
A *possible, uncalibrated experimental mapping* for a **six-unit action only**
is `seconds_per_unit=600`, `max_duration_seconds=3600`,
`labor_intensity=5/6`. It yields 3600 s and nominal extra actor energy
0.10 for 6 units, but shorter amounts take 600 s/unit with proportional
extra energy (1/60 per unit), plus ordinary shared-time needs costs and
nonlinear acute-fatigue changes. This is **not physical validation** and not
a protocol-compatible implementation of the frozen fixed-action treatment.
Research/Lead must explicitly approve a versioned *pre-outcome* amendment
or request a separately reviewed Core/biology fixed-action contract.
No 96-world treatment run or wage/worker-rights implementation is authorized
by this patch.

## 7. Pending inter-domain decisions

- **Core #95 / PR #102:** approve trusted optional exertion field and its
  existing body-effects hook; validate shared-time and PR #88 compatibility.
- **Economist #98:** confirm founder/manager authority for unpaid extraction
  versus worker/employment authority for future paid harvest; choose exact
  inventory owner, financial cost basis, wage/event references and atomic
  payroll location. Biology does not create compensation or employment.
- **Research #96:** fix control vs. time-bearing intervention, effort config,
  seeds, observed clock, food constraints, and material/physiology outcome
  measures before causal interpretation.
- **Lead Architect:** decide whether and how to handle harvest crossing
  virtual-day boundaries and checkpoints; v1 deliberately refuses it.

## 8. QA #111 harvest-index integrity P2 (2026-11-17)

A distinct fault injection modified only the indexed
`renewable_harvests.day` from 0 to 999. The immutable-style `harvest_json`,
physical debit and aggregate harvested quantities remained unchanged. Before
this correction, the SQL same-firm/source/day uniqueness lookup missed the
original claim, while the material balance summed the unaffected JSON and
accepted a second authorized harvest. A paid worker would also receive a
second wage under the integrated Economist callback.

The Biology receipt validator now checks **each persisted receipt's**
`harvest_id`, `source_id`, `organization_id` and `day` columns against
the corresponding `RenewableHarvest` JSON; validates receipt world and source,
nonnegative day no later than `last_advanced_day`, and logical
source/organization/day uniqueness. Invalid JSON fails closed. Both canonical
receipt identity and opening + bounded regeneration - extracted = closing
material conservation are necessary. The shared validator runs during
timed authorize, under Core's existing `BEGIN IMMEDIATE` at settle, during
legacy extraction and replay, and in `audit_source`. A corrupt indexed
source reassignment also fails balance reconciliation for the original source.
The SQL unique index remains an additional defense, not a replacement for
the provenance check.

No new schema, backfill, money generation, world clock, compensation logic,
scientific parameters or Core transaction was added. Historical valid JSON
receipts remain readable unchanged. A preflight refusal retains Core's ordinary
rejected-action tick (not free absolute time); a settlement exception rolls
back the Core action completely. Independent QA must still validate the paid
harvest stack from Economist #109, including all twelve bodies, same-day
competing organizations, no second wage, and SQLite fault rollback. Frozen
Research v1 A0–A5 is unaffected and still requires prospective agreement.

## 9. Core rejected-harvest CAS integration (Issue #121; stacked candidate)

The canonical Core #102 parent has advanced to `5ffb2c5074130446e5a8d697df52428370804440` by integrating
reviewed Core #114; this is not merged into `main`. All new
`harvest_renewable` attempts (accepted, denied, invalid/malformed, or
without injected trusted authority) now require one complete, unique,
actor-matching, same-world persisted population and a pre-step world
snapshot. `TimedHarvestPreconditions` are checked for **every new
attempt** under the same Core `BEGIN IMMEDIATE` before any mutation.
The authorization/settlement pair remains trusted and does not bypass CAS.
For accepted actions only, Biology settles the original finite source
and stack/receipt after revalidating ordered regeneration, exact SQL
`harvest_id/source_id/organization_id/day` ↔ canonical receipt JSON,
logical per-organization/day uniqueness and material balance. Existing
physiology policy and body-effects wiring remain unchanged.

An ordinary valid preflight denial creates exactly one Core normal
60-second rejection tick for all 12 in the study fixture, but no harvest
labor intensity, extra harvest interval, owned material or wage. Incomplete
or stale world/population CAS, settlement failure and changed replay
raise/rollback with **zero newly persisted** time/body/material/receipt.
Exact persisted action replay remains immutable and read-only. These rules
require real actor/world snapshots and do not backfill historic worlds
or introduce new SQLite schemas. Separate Econ #109 and independent QA
#117 integration are pending; neither 3.11/3.12 final-head checks nor
Research v2 approval may be presumed from this note.

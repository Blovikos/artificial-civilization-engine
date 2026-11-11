# Finite Natural Inputs and 30-Day Household Economy v1

## Objective
Check whether a **physically bounded** environmental resource can replenish over virtual days without creating money or silently replenishing organizations' private inventories. Integrate regeneration, manager-authorized local harvesting, real payroll-funded production, public household demand, physical purchased-food consumption and daily material/ledger conservation.

## Source and extraction
A trusted world setup registers a natural source at an existing location: resource type, unit, finite capacity, initial available units, nonnegative daily regeneration rate. Daily `advance_day` is sequential and idempotent; day zero has no free bonus growth, later days increase stock by at most both the rate and remaining capacity. Each day has a durable regeneration journal and a causal world event. No source exceeds capacity. Skipped days are rejected rather than assuming time passed.

Only a locally present founder/manager of an active organization with an active co-located facility may harvest. A single source/org/day receipt is replay-idempotent and rejects parameter changes. The SQLite IMMEDIATE transaction debits the world source and credits a new owned organization resource stack of exactly the harvested units. The new inventory has `inventory_cost_minor=None` because unpriced extraction labor and the natural endowment **do not imply zero economic cost**. Harvest receipts and events are durable; unauthorized/over-capacity attempts roll back.

This is **not** unconstrained resource creation. Ecological generation is an explicit exogenous world inflow bounded per source and day; extraction is a real stock transfer. The source itself is world-owned, neither a bank nor another firm's private inventory.

## Multi-day deterministic experiment
`python -m app.experiments.renewable_economy --output <unused-directory> --days 30 --seed 77` runs three worksite enterprises across three settlements, once-per-day bounded regeneration/extraction and existing authoritative labor, production, local offers and household purchase/consumption. It uses existing `work_opportunities`, `HouseholdDemandMarket`, `EnterpriseEngine` and `audit` rather than direct SQL salary manipulation or injected final outcomes. No external model requests are enabled. The experiment refuses overwriting prior results.

Each day reconciles total money through the existing double-entry auditor. Company plus household commodity stocks must equal initial stock **plus immutable actual extracted amounts** plus net completed production conversion minus physically eaten recorded flour. Each ecological source separately reconciles opening + documented regeneration - documented harvest = closing, with a finite cap. Daily telemetry records real accepted work, retail purchases, purchased flour eaten, unfulfilled local needs, replenishment and extraction. The experiment never equates initial capital with earned revenue.

## Scope limits
Regeneration rate is deterministic scenario ecology, not emergent seasonality, rainfall, soil exhaustion, property law or competing external extraction agents. Extraction itself has no wage payment and therefore unknown inventory cost; full operating profit and 90-day endogenous financial sustainability remain unproved. Household demand and employee attendance are bounded scenario policies, not free-form autonomous cognition. Labor authorizations, cash transfers, sales, stock reservations and individual local visibility remain authoritative in their existing services. Only Python 3.11/3.12 CI successes establish delivery.

## Provenance-hardening invariant

The ecological source stores its setup-time `opening_quantity` independently of mutable current stock. Audit compares this persisted opening directly against actual regeneration and harvesting journal totals, rather than reverse-solving an opening value from the potentially corrupted closing stock. Missing historical provenance makes the audit fail closed. This also rejects physical stock beyond the finite environmental capacity.

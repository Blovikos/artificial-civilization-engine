# Local extraction policy and source reality: preventing the false renewable signal

## Source audit (17 November 2026)

The completed [30-day harvest-readiness study](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43983257373)
observed 90 opportunities (three company managers times 30 days) with **zero
harvested units**. Each opportunity was classified `own_stock_at_target`:
the existing private `NeedsAwareHarvestProvider` only asks to replenish
the *manager's own locally stored input stock* to one recipe batch. With
20 opening grain units per milling company, the actor has no reason to
harvest while early jobs still work. Late in the run, the manager becomes
physiologically unable to harvest (co-occurring severe hunger), even if a
later need for raw input emerges. Therefore source regeneration to capacity
does **not** imply actual extraction; this is not evidence that
`RenewableResourceEngine.harvest` is disconnected.

The [day-five paid buyer priority study](../experiments/ANALYSIS_DAY_FIVE_BUYER_PRIORITY_SEEDS77_88.md)
confirmed separate real resource allocation problems. Moving worker
purchase invitations first postpones the day-five food cliff to day ten,
but does not automatically feed the managing extractor.

## Explicit larger owned stock target

`harvest_reserve_batches=12` expands the *target* to 24 locally owned input
units (two input units per real food milling recipe). This is a **research
opt-in**, not the default policy, and produces neither free stock nor
government funding. Each manager still must locally perceive a real
finite source, independently consent to extraction based on their own
energy/hunger/initiative, and pass normal organization authorization.
`IndividualHarvestScheduler` still calls `RenewableResourceEngine.harvest`
for each positive decision, with existing idempotent receipt reconciliation.

Previously this option permitted only 1–3 batches; this changes just the
scenario validation to 1–12. It does not relax the real domain
`HarvestOpportunity.desired_local_quantity <= 30`, daily source capacity,
regeneration, or individual refusal gates. Fixed scenario recipes consume
two owned units per batch. A target of 24 can trigger harvesting while
managers are still able; it cannot cure inadequate food distribution or
guarantee continuous extraction after hunger becomes severe.

## Controlled causal protocol

```bash
python -m app.experiments.early_local_harvest_study \
  --output early-harvest-results --days 30
```

The protocol compares **16 actual worlds**: seeds 77 and 88; initially
fatigued/rested; sorted/worker-first voluntary *postwork* buying opportunities;
reactive one-batch reserve against anticipatory twelve-batch reserve.
Inside each pair all initial resources, prices, wages, workforce, real
private care time, stock, cash and purchase choices are held fixed. The
comparison counts per-day accepted actual harvest units, manager-only
decision barriers from observer snapshots, bodily work availability,
purchased and consumed flour, severe-hunger person-days and the last
production/purchase/harvest day. Any result that fails real cash,
production-stock conservation or actual source receipt reconciliation
is invalid.

This study does **not** artificially grant farmers permission to work
while starving, skip a harvest transaction, or replace the full economic
model with unlimited edible ecology. Production remains constrained
by individually chosen labor and finite input and food stock.

## Factorial listing flags are connected, but totals may coincide

Source and regression tests verify distinct code paths for:
`prework_flour_listing` (makes a genuine manager proposal before labor),
`keep_afternoon_flour_listing` (permits a second manager proposal with a
distinct idempotency key), and `afternoon_fresh_flour_only` (restricts
postwork retail proposals to actually produced inventory stack IDs).
See `tests/test_prework_paid_food.py`, especially
`test_early_listing_moves_manager_decision_and_food_into_the_same_morning`,
`test_two_listing_windows_preserve_morning_sales_and_consider_after_work_stock`,
and `test_afternoon_fresh_flour_listings_use_committed_production`.
Identical 30-day work/food totals under these flags do not demonstrate
disconnected flags if no new feasible stock or solvent customers
appeared in that window. Use the existing per-phase offers and genuine
paid-order counters to distinguish a connected, unexercised path
from an actual wiring regression.

## Verification

A short real paid-market world checks that only the explicit large goal
produces legitimate positive manager harvest proposals and committed
source receipts. Negative controls prove starving/low-energy/low-initiative
actors cannot be overridden; invalid targets fail before world creation.
GitHub Actions must finish full Python 3.11/3.12 regression and the
sixteen-world long experiment before merge or claiming the economics
are fixed.


## Completed empirical result

[30-day study](../experiments/ANALYSIS_EARLY_LOCAL_HARVEST_30DAY.md) successfully measured 16 worlds in [Actions 43989906200](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43989906200). The proactive target generated 6–19 genuine source-reconciled units in initially rested worlds, but no extraction at all when actors started fatigued. Only worker-first/rested worlds converted earlier harvest into one or two extra real shifts, and their last work day moved from 10 to 11. All late ten-day work and food outcomes remained zero. [Dual-Python CI](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43989906050) passed 585 tests per version. These observations do not justify changing the default or claiming food security.

# Wage-to-food circulation: first causal-bottleneck audit v1

## Research motivation

The confirmed 30-day seed-77 regeneration-1 firm-survival experiment had
5 real paid meals, 6 completed work orders, 169 severe-hunger person-days,
85/90 firm-days with no new sale, no cash-pressure warning and no production
pause. Firm cash alone did not explain the sparse flow of meals.

This stage asks a narrower question: **where is a purchase impossible, versus
possible but not chosen**, and what worker/production limitations accompany it?
It is an observer-only diagnostic, not a unilateral household subsidy.

## Purchase opportunity categories

Before each day's ordinary voluntary household purchasing phase, the observer
uses the *same* actor-owned `AutonomousHouseholdScheduler._request` interface
that an individual household policy would receive, across the real enrolled
residents. Each individual is assigned to one exclusive category:

- `not_hungry`: physiological hunger below the existing 0.4 choice threshold.
- `already_owned_paid_food`: hungry but already owns genuinely paid flour.
- `no_local_flour_offer`: hungry, no own food and no positive-quantity, local
  flour listing.
- `unaffordable_local_flour`: hungry, no own food, at least one local flour
  listing exists, but its actual price exceeds that buyer's real wallet.
- `affordable_local_flour`: hungry, no own food, at least one real listing can
  be afforded with the buyer's actual wallet.

These categories are **opportunities, not completed purchases or proven
consent**. One seller offer may be visible to several buyers, so visible
quantities are not summed as available stock. Affordability does not use
publicly announced maximum demand prices as a substitute for actual personal
cash.

The observer aggregates counts and total cash, never writes an individual
wallet table into the report and never passes other people's wallets to a
resident, manager or LLM. Every authoritative purchase, meal, wage and
production order still goes through its original transaction.

## Production and wage diagnostics

Daily aggregate measurements already emitted by `work_opportunities` remain
authoritative: issued opportunities, voluntary declines, physiology-related
refusals, unavailable production and real completed work. The report
`wage_food_circulation` adds summed reachability person-days, these named
work barriers and actual paid orders. A household opportunity is not a
guaranteed purchase: provider choice, shared inventory, time and subsequent
transaction rejection may prevent settlement.

## Reproducible ecological study

`python -m app.experiments.wage_food_circulation_study --output circulation-study --days 30 --seed 77 --regeneration 0 --regeneration 1`

This launches independent real ACE worlds with the same seed, initial capital,
finite public pantry of **zero food**, individual work/harvest/recovery,
local paid-food and real daily physics. Only ecological regeneration (drought
0 versus scarcity 1) differs, not wages, subsidies, LLM models or baseline
prices. Every world must reconcile its total cash, enterprise treasury
bridges, zero public endowment and paid-order journal count.

The dedicated offline workflow `.github/workflows/wage-food-circulation.yml`
runs this 30-day two-ecology study on the **dedik** `ace-heavy` VPS on
relevant PRs, with archived real underlying reports; manual 60/90-day
variants are opt-in. All standard Python 3.11/3.12 fast/full CI remains
independent, on EPYC/dedik, with no user laptop or paid API calls.

## Limits and next decisions

These are descriptive, time-ordered, actor-local reachability observations,
not identification of universal structural causation. In particular,
a listed local product can sell out before a later buyer reaches it; aggregate
budget and inventory summaries cannot prove an individual action's motive.

The resulting relative proportions will direct the next *mechanism*
investigation — whether it is genuine physical supply, local distribution,
absent employment, worker hunger, or personal purchasing power. ACE will not
mint wages, force meals or add public food to improve an indicator.

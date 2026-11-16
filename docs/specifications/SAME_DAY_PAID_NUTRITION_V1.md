# Same-day paid meals, private choice and prethreshold nutrition v1

## Motivation and exact scope

The prior [30-day work-to-food pipeline study](../experiments/ANALYSIS_EXECUTABLE_WORK_FOOD_30DAY_SEEDS77_88.md)
recorded thirty bodily-unready work opportunities in each world's last ten
days, with no completed shifts or paid meals. It did not prove what originally
caused hunger and exhaustion. There is also a concrete scheduling restriction:
residents who buy real flour after work in the retained-paid-food mode cannot
ordinarily eat until the following morning.

This stage adds a **single opt-in opportunity**, not extra food: after
afternoon local market purchases, the same individual may independently
choose to eat their *personally purchased, carried, verified* flour.
`AutonomousHouseholdScheduler.run_afternoon_paid_meals` asks only that
resident's ordinary `HouseholdRequest(opportunity="meal")` provider. The
provider can decline and has no hidden world-wide wallet, food or worker
information. The request passes through the existing authoritative
`SimulationEngine.step(eat_owned_flour)`, real hunger precondition and paid
food provenance. Each accepted food action advances shared simulation time
and everybody's physiology. It does **not** artificially restore energy,
create wages, force labor or change seller stock without a real purchase.

Morning and afternoon use one authoritative
`household_food_consumption(world,actor,day)` constraint. A distinct
deterministic afternoon action ID and its own auxiliary status checkpoint
allow safe crash replay without a second food debit or double time passage.
A failed SQLite stock/consumption transaction rolls back together with
physical and world-time updates. The existing morning routine, paid shopping
and default scenario are unchanged. This option requires individual
households and real time-bearing paid morning care.

## Phase-resolved, actor-owned observations

An independent `nutrition_readiness_audit=True` option samples true
actor-local purchase views at two meaningful simulation moments: before
the morning market and after the afternoon market, before the new meal.
It reports **anonymous, observer-only** group counts for not hungry,
already personally owning paid food, local affordable listed food,
unaffordable local food, or no local food offer. Workers are independently
counted as approaching the current hunger work gate (0.75 to 0.90),
beyond that gate (over 0.9), below the current 0.2 energy gate, or
physically ready for work (by current needs thresholds). One buyer can
be both hungry and exhausted; these body metrics are not an exclusive
causal partition. No actor identifier, offer ID, exact private wallet or
individual cognition is present in the observer report. It never becomes
agent context, a forced preference or an additional action.

## Reproducible matched experiment

```bash
python -m app.experiments.same_day_nutrition_study \
  --output same-day-nutrition --days 30
```

Seeds 77 and 88, each with fatigued and rested starting states, compare
unchanged next-morning-only nutrition against the additional voluntary
afternoon consumption opportunity. Each pair is repeated under two explicitly distinct **matched** retail schedules:
prework-first shopping with fresh-output afternoon listings (historical
fixture), and afternoon-first shopping with locally offered stock available
after work. The second schedule tests whether the new action is exercised
when real afternoon acquisitions exist. This yields **16** isolated
12-resident/3-firm worlds (2 seeds × 2 initial states × 2 retail schedules ×
2 meal policies). The schedules are not pooled to infer one overall treatment
result. The pairwise difference remains the same-day meal option alone. All arms retain the same fixed starting money
and company inventory, no public food, finite ecological resource flow,
actual funded production and hiring, morning paid market, autonomous
purchase/meal decisions, world-time recovery and firm cash discipline.
Only **one** experimental flag changes within a pair.
The workflow archives only an aggregate JSON summary, not private
SQLite actor histories. Work, wages, real food sales, meals, severe-hunger
days, time-bearing rest, production gates and two-phase local food
opportunities are measured separately and reconciled against conserved
money and physical stock.

The outcome can be positive, negative or null. Moving meal timing does
not guarantee additional available flour, rescue hungry workers, or
restore a self-sustaining economy. Conclusions must be written only
after actual offline runs and Python 3.11 / 3.12 Actions succeed.


## Measured sixteen-world outcome

The [completed offline study](../experiments/ANALYSIS_SAME_DAY_PAID_NUTRITION_30DAY.md) activated real afternoon meals under afternoon-first shopping, but measured **worse** 30-day work, total paid meals and severe-hunger counts than the matched next-morning arm. Under prework-first shopping the new choice was never used and had no effect. This is a genuine negative/null result in the two fixtures, not a proof that the policy must always fail. The result motivates isolating serial care timing and actor physiology before further interventions.

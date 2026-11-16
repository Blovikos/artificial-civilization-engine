# Executable work-to-food pipeline audit v1

## Why now

Matched 30-day experiments found zero renewable harvesting, work and paid meals
over the final ten days, despite managers reporting adequate own recipe stock.
Doubling their input buffer and moving real voluntary rest did not restore
the cycle. This stage instruments the actual work gate sequence before
making another intervention.

## What is observed

With `work_food_pipeline_audit=True`, the renewable experiment reads the
authoritative SQLite store immediately before every actual scenario work
opportunity. The observer distinguishes active employment, an active
recipe-matching facility, worker and manager co-location, sufficient
organization payroll funds, new-order permissions, free production capacity,
locally unreserved inputs (net of production reservations, active enterprise
offers and offered/funded freight), and worker bodily readiness.

Each work attempt is assigned **one** precedence-based descriptive primary
reason while retaining all simultaneous failed gates. Unknown is not failure.
Passing every gate is only `ready_for_choice`: the worker may refuse and
the authoritative step may reject or fail. The existing work scheduler
continues all real production reservations, worker decisions, cash transfers,
world-time progression and paid meals. The observer executes no SQL writes
and retains only anonymous in-memory daily aggregates. Other agents and
provider contexts never receive the observer's global report.

The report joins the independent stages: actual issued work opportunities,
committed production, finished local offers, observed actor-local affordable
food, purchases and paid flour consumption. They are **not** one population;
counts cannot be added to conclude a unique root cause. The diagnosis
does not create a new psychology model or a fixed work obligation.

## Repeatable experiment

```bash
python -m app.experiments.work_food_continuity_study \
  --output work-food-results --days 30
```

Seeds 77 and 88 each exercise both an initially fatigued and rested
12-person/3-firm world. All four retain the existing money, finite
ecology, opening stock, real payroll, purchases and time-consuming private
food/rest actions. Results are written as `renewable-report.json` per
world and a public aggregate `summary.json`. The separate offline Actions
workflow archives only the aggregate, not the private SQLite worlds.
This is an observational comparison, not a randomized causal experiment.

## Validation and limitations

Focused tests exercise the overlapping and unknown gates, fail-closed
input validation and real short-run conservation. Full Python 3.11/3.12
Actions CI is mandatory before merge. Existing scenario work uses a
100-minor-unit wage and the 0.2 energy / 0.9 hunger cutoffs; this
diagnostic is deliberately scoped to those current rules and must change
if they do. It cannot forecast a future shift, infer a hidden wallet,
guarantee an offer's availability later, make everyone act simultaneously,
or establish a causal effect from a single observed correlation.

# Executable work-to-food continuity — four-world 30-day baseline

**Verified 2026-11-17.** [Offline observational workflow 43967259689](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43967259689) completed successfully, including the full four-world protocol. [Full Python 3.11/3.12 suite 43967259378](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43967259378) completed with **569 passed on each version**.

## Method

This study is observational: one identical 12-resident/3-firm scenario is run for 30 virtual days on seeds 77 and 88, each with a fatigued and initially-rested population. The experiment retains genuine worker choice, time-bearing recovery, authoritative production, stock reservation, wallets/payroll, local offers, paid meals and audited conservation. No new intervention, money grant, food grant, teleportation or forced work is introduced by the observer. The complete anonymous per-world aggregate is available as the [Actions summary artifact](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43967259689); per-actor SQLite snapshots are not published by that workflow.

## Measured late-period result

For **each of the four worlds**, the final ten days contained thirty observed workplace attempts (three per virtual day):

| Initial condition | Seed | Observed workplace gates | Structurally/body-ready for choice | Primary category: worker body unready | Completed work | Paid meals |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Fatigued | 77 | 30 | 0 | 30 | 0 | 0 |
| Initially rested | 77 | 30 | 0 | 30 | 0 | 0 |
| Fatigued | 88 | 30 | 0 | 30 | 0 | 0 |
| Initially rested | 88 | 30 | 0 | 30 | 0 | 0 |

In these final days the *primary* named work gate was the worker's physical readiness (hunger above 0.9 or energy below 0.2, per existing scenario thresholds), rather than contract, co-location, cash, material or facility. This is not a claim that those other factors never matter or that hunger alone caused all losses. The descriptive primary category does **not** rule out co-occurring barriers. The snapshot precedes the worker's individual voluntary choice and the real domain operation. The current protocol uses serialized world time.

## Interpretation and next controlled hypothesis

The experiment located an observable late-stage obstruction of the labor-to-wages link: in all these worlds workers were not physically ready to accept a shift. Earlier work may still have stalled for different reasons, and absent wages, food distribution, and lost worker energy may form a feedback loop. The two seeds reproduced the same late-stage aggregates; do not count them as proof of broad generality or statistical independence.

The next useful test should inspect **which genuine paid or already-owned meals and restorative actions are possible before physiological thresholds are crossed**, and distinguish lack of accessible paid food from absence of funds, absent listings and voluntary refusals. Then compare a strictly matched, legal scheduling or affordability change, *only after* measuring the relevant gap. Do not override a worker's own decision, fabricate nutrition, or give a person other households' wallet or hidden firm information. The existing read-only per-stage counts offer the baseline.

## Reproduction

```bash
python -m app.experiments.work_food_continuity_study --output work-food-results --days 30
```

This is a measured result for this fixture, not a general human psychology model, proof of sustainable economics, or demonstration of a successful repair.

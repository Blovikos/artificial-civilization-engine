# Longitudinal firm survival under real scarce-food markets v1

## Research question

A valid firm recovery policy may have correct individual transitions yet fail to
improve an economy. This experiment compares identical seeded **authoritative
ACE worlds**, not just unit-test fixtures, across 30, 60 or 90 virtual days.
The only intervention is turning on the opt-in firm-local crisis strategy.
We compare market activity, individual food access, financial pressure and
observed production pause/resume transitions.

## Matched research design

`python -m app.experiments.firm_survival_study --output firm-survival --days 30 --seed 77 --regeneration-per-day 1`

Both scenarios use `renewable_trial` with the same seed, horizon, initial
capital, finite zero-unit public food pantry, ecology regeneration parameter,
individual work/harvest/recovery, private wage-funded purchases, timed meals,
physical fatigue and coordinated labor market.

- **Baseline:** `adaptive=True,firm_cash_discipline=True`. Managers can
  cautiously adjust their own quote from previous audited sales/cash.
- **Recovery:** the same simulation with `firm_crisis_management=True`.
  A manager may voluntarily pause new production after two verified negative
  operating cash periods plus cash pressure; it may resume on verified two
  nonnegative periods, real new sales and pressure relief. The authoritative
  loan-default rules retain precedence.

No model provider is used: this is an **offline, deterministic policy causal
comparison**, not a claim about a paid LLM's behavior. The same initial
conditions are enforced; agent decisions and downstream consequences may
diverge when treatment changes managerial policy. Neither arm gets additional
money, free food, forced production or privileged world knowledge.

## Day-by-day audits

Each arm writes the raw `renewable-report.json`, including real per-firm,
per-day committed ledger closes. `firm-survival-comparison.json` reports:

- Actual paid orders, transaction revenue, individual consumed flour,
  completed work, hungry person-days and treasury shortages.
- Firm-days with real sales, no new sales, an audited cash-pressure warning,
  or a negative period operating cash delta.
- Authenticated manager pause/resume events, firms still voluntarily paused
  at the end, last-day firms under cash pressure, summed final treasuries.
- Treatment-minus-baseline metric differences for explicitly comparable
  metrics, never cross-world private firm UUID matching.

The observer checks continuity of daily closes, monotonic cumulative sales and
wages, the exact day-to-day net treasury ledger delta, every firm cash bridge,
preserved overall cash, zero new funding and no public pantry food. Results
are **observer-only**. No firm, worker or resident can read these aggregate
cross-world reports. No financial health, social welfare or equilibrium is
asserted from positive revenue alone.

## Reproducible GitHub Actions experiment

`.github/workflows/firm-survival-longrun.yml` runs a real **30-day matched
pair** on the dedicated `ace-heavy` Windows VPS when study code/tests/workflow
change in a pull request. The artifact includes the comparison and both
authoritative underlying reports. The workflow can also be manually dispatched
for 30, 60 or 90 days, seeds 77/88 and ecology 0/1/2. It is offline and never
uses an API key. It does **not** route to the user laptop, and the separate
fast/full Python 3.11/3.12 suite must pass regardless of the study outcome.

Fast CI tests include a genuine two-day paired scenario and synthetic
observer-report corruption/replay validation. Longer simulations are isolated
from ordinary pytest to avoid expensive accidental execution on all workers.

## Known limits

An enterprise may survive with low cash yet valuable unknown-cost inventory.
Cash-flow movement is not book profit and warnings are not legal insolvency.
Initial corporate money and finite resource endowment preclude claims of
self-starting economies. A 30-day result is not proof of universal sustainability
or that treatment is beneficial under other seeds, climate or agent providers.
The research does not inject debt defaults or guarantee actual pause/restart
events: an event count of zero is an observable outcome, not a failed workflow.

## First verified 30-day cohort (2026-11-12)

The [offline 30-day Actions run #43197281623](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43197281623) completed successfully for seed 77, regeneration 1 and zero public food. Both baseline and recovery arms produced identical observed metrics: **5 paid orders, 475 minor RUB in paid revenue, 5 paid meals, 6 completed work units, 169 severe-hunger person-days, 175 person-days hungry without paid food, 85 of 90 firm-days without a new sale, 6 firm-days with negative operating cash, zero cash-pressure days, and zero voluntary production pause/resume events**. Combined closing firm treasury balances were 7,255 minor RUB in both arms. All money and enterprise cash bridges reconciled. The full observer and raw reports are archived in that workflow artifact.

**Interpretation:** the opted-in crisis policy was *not activated* in this cohort. Equal measured outcomes are not evidence that the strategy would have no effect under genuine repeated cash pressure. The observed shortage of transactions and continuing hunger despite existing firm treasury funds motivates a subsequent wage/food purchasing-power and supply-circulation diagnosis. The experiment does not establish net profitability or a universal cause of hunger.

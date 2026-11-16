# Matched private livelihood plans: 30 days, seeds 77 and 88

**Date:** 2026-11-17  
**Source:** [GitHub Actions run 43960981440](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43960981440)  
**Raw reports:** [archived JSON and logs](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43960981440/artifacts/14273627367) (14-day artifact retention).  
**Runner:** self-hosted Linux, Python 3.11, deterministic offline providers; no paid models.

## Design

Each seed (77, 88) was run for 30 virtual days with two paired policies:
the existing deterministic reactive household/work/recovery policy and the
optional `PrivateLivelihoodPlanner` with committed, actor-owned experience.
The other flags, initial endowments, pricing and renewal rates were held
constant within each pair. The study generated 12 world runs: 2 seeds ×
3 scenarios × 2 policy arms. The same fixed population size (12 residents,
3 enterprises), opening household allocation (95 minor RUB for each
scenario-selected recipient) and no public meals applied across comparisons.

The ordinary scenario has renewable input rate 1 and six opening flour units
per mill. The resource-scarcity scenario has renewal rate 0 and two opening
flour units per mill. The workforce shock terminates the first worker contract
on day 15 while retaining the ordinary resource parameters. All arms use
paid local shopping, real timed rest, labor-driven production and the existing
own-firm cash discipline.

## Results

All figures below are **per one 30-day world**. For every reported measure,
seeds 77 and 88 produced the same aggregate values in these scenarios. This
is a reproducibility observation, *not* evidence of independent stochastic
replications.

| Scenario | Completed work | Paid flour purchases / meals | Severe-hunger person-days | Last 10-day work / paid meals | Difference: planner − reactive |
| --- | ---: | ---: | ---: | ---: | ---: |
| Ordinary | 5 | 17 / 17 | 163 | 0 / 0 | 0 on every measured metric |
| Scarcity | 1 | 5 / 5 | 175 | 0 / 0 | 0 on every measured metric |
| Workforce shock | 5 | 17 / 17 | 163 | 0 / 0 | 0 on every measured metric |

Aggregate work-plan overrides were **zero** in every planner arm. The
planner still formed persistent private intentions and observed many genuine
shortages:

| Scenario | Food-focus resident-days | Work-focus resident-days | Rest-focus resident-days | Witnessed local food gaps | Recorded private experiences |
| --- | ---: | ---: | ---: | ---: | ---: |
| Ordinary | 151 | 0 | 6 | 163 | 202 |
| Scarcity | 163 | 0 | 6 | 175 | 186 |
| Workforce shock | 149 | 0 | 7 | 163 | 201 |

These count plan snapshots and durable memories, not successful transactions.
The reactive arm did not record equivalent opt-in experiences, so the raw
memory-count difference is an instrumentation difference, **not** a welfare gain.

No new ecological harvesting occurred in these six scenarios even though
the ordinary/shock worlds used renewal rate 1. The observation is consistent
with an upstream scarcity and bodily-readiness bottleneck: the planner
cannot buy absent food, extract while physically disallowed, or create
jobs/production. It does **not** prove exactly which individual gate caused
the zero harvest or zero late-period production; that requires a causal
actor-opportunity audit before changing the policy.

All worlds preserved opening and closing money totals, had no simulated
funding during the observation window, no fabricated public provisions,
and reconciled firm treasury cash bridges. The paired policy did not cause
measured improvements or regressions under these startup conditions.

## Interpretation and next experiment

The private decision layer is functioning and persists evidence, but it
does not solve the demonstrated shortage of executable livelihood
opportunities. Do not lower physical safety checks, force residents to
harvest, mint inventory, or treat a remembered shortage as proof of an
available offer. The next milestone should instrument **actor-local viable
harvest, paid work, and food-acquisition opportunities** at the time
decisions happen, then test a bounded real intervention that addresses
a demonstrated binding constraint. Long-run gain is not established by
these null comparisons.

Exact reproduction (from a clean checkout of the tested PR):

```bash
for seed in 77 88; do
  for scenario in ordinary scarcity workforce; do
    python -m app.experiments.livelihood_plan_study \
      --seed "$seed" --days 30 --scenario "$scenario" \
      --output "results/${seed}-${scenario}"
  done
done
```

The scenario output folders preserve both authoritative `renewable-report.json`
files and the aggregate comparison report. They are audit data and must
never be used as resident-private decision inputs.

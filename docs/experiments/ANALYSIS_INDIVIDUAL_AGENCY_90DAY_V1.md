# Individual work, local extraction and food under 90-day scarcity — field evidence

## Reproducibility and CI

GitHub Actions [43112136608](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43112136608) completed successfully on both **Python 3.11** and **Python 3.12**, main commit `3a469b9ac631d94df28ee1e7a0b623b6a435a384`. Each runner executed the full tests, baseline 30-day/90-day experiments, plus these two opt-in 90-day scenarios:

```bash
python -m app.experiments.renewable_economy --adaptive --individual-households --individual-work-and-harvest --days 90 --seed 77 --regeneration-per-day 1 --output <new-path>
python -m app.experiments.renewable_economy --adaptive --individual-households --individual-work-and-harvest --days 90 --seed 88 --regeneration-per-day 0 --output <new-path>
```

| Scenario | Completed paid production | Real food purchases | Declined work opportunities | Unfulfilled household decisions | Skipped extraction attempts | Cash conserved |
|---|---:|---:|---:|---:|---:|---|
| Seed 77, scarce regeneration (1/day) | **5** | **4** | 265 | 266 | 270 | Yes |
| Seed 88, drought (0/day) | **5** | **4** | 265 | 266 | 270 | Yes |

Source: GitHub Actions process stdout, verified on both Python versions. Daily trace and material audit are available in the job's uploaded `civilization-smoke-py3.11` / `civilization-smoke-py3.12` artifacts. Each experiment ran exactly 90 virtual days. A refusal or failed purchase is a truthful outcome, not a test failure.

## Finding

**Local decision-making creates a severe coordination failure in this setup.** When managers and workers may individually refuse, initial production quickly stalls. Under the deterministic configurations used, the scenario records no extraction during the 90 days; prior versions mechanically orchestrated extraction and worker opportunity acceptance and thus reported much higher sales. Because both stress cases have essentially identical outcomes, this pair cannot establish quantitative sensitivity to ecological regeneration when personal refusals dominate earlier in the causal chain.

This result is **not** proof that all autonomous ACE inhabitants starve, nor proof of independently adaptive survival. It reveals a missing feedback loop: managers and workers must be able to maintain their own nutrition/rest, learn from repeated rejected opportunities, choose whether/when to work and harvest, and coordinate locally. The harness currently provides household food choices only to designated worker buyers, not every enterprise manager. Actor initiative and body thresholds are deliberately conservative and may cause the initial collapse; inspect per-agent traces before assigning a single cause.

Cash balance and material-flow conservation passed. That proves safety/consistency of these recorded actions, not sustainability or simulation realism.

## Next correctness-first work

1. Record a private, causally auditable explanation per worker/manager/day for declining work or extraction, without exposing other people's wallets or minds.
2. Enable ordinary actor-driven paid purchases and bodily care for managers as well as workers. Avoid scenario-granted nutrition and avoid omniscient role assignment.
3. Provide observable shift/job notices and bounded location knowledge to resident choice; validate accepted actions with the ordinary engine and its existing movement requirements.
4. Run paired control/agent trials over several seeds, normal/scarce/drought regrowth, and at least 90 days, reporting failures, food access and per-firm operating capital instead of inferring general sustainability.

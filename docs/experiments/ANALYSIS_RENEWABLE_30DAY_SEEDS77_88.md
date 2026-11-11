# Finite renewable-input local economy: 30 days, seeds 77 and 88

## Verified execution
GitHub Actions [43106628262](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43106628262), commit `259401c390ea362641f3ae8073a4bfe5cb116b23`, completed successfully for **Python 3.11** and **Python 3.12**. Both matrix jobs ran all tests and also executed these separate real scenario commands:

```bash
python -m app.experiments.renewable_economy --days 30 --seed 77 --output <new-folder>
python -m app.experiments.renewable_economy --days 30 --seed 88 --output <new-folder>
```

| Seed | Calendar days | Completed production work | Paid household orders | Money reconciled |
|---|---:|---:|---:|---|
| 77 | 30 | 90 | 90 | yes |
| 88 | 30 | 90 | 90 | yes |

Counts are sourced directly from the GitHub Actions process stdout on both Python versions, not projected or synthesized. The scenario has three businesses and one attempt per business per virtual day, so 90 completed jobs and orders correspond to all 90 opportunities in each seed. Per-day source audits assert bounded ecological stocks and full regeneration/harvest reconciliation; experiment code separately checks per-resource commodity identity and fully balanced monetary totals every day.

The ZIP artifacts `civilization-smoke-py3.11` and `civilization-smoke-py3.12` from [the same run](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43106628262) include both `renewable-report.json` files and the ordinary 2-day civilization smoke reports. All monetary spending is real ledger-backed wage money, not a household credit injection during the run.

## What this demonstrates
- Initial enterprise inventory is finite, while separate environmental sources regenerate **at most** their configured cap and daily rate. Extraction transfers those real units into company stock with explicit unknown historical economic cost.
- Companies can repeatedly finish paid production, sell at posted local prices, and meet persistent worker household demand under a deterministic bounded scenario policy over 30 days without fresh scenario funding.
- Purchases and the actual resource consumption are tracked separately. Personal flour consumption reduces privately owned paid-for stock instead of creating goods.
- Source balances, product transformations and the cash ledger are checked for consistency each day.

## What this does **not** prove
A 30-day cash- and material-conserving scenario is **not** proof of a profitable, autonomous or indefinitely self-sustaining civilization. Initial enterprise funding, public finite natural resource growth, deterministic employee attendance/manager selling rules, scripted household preferences, unpriced extraction labor and cost-unknown natural stock remain external assumptions. Profit after financing, transportation, wear, interest, ecology and actor-adapted behavior has not been established. The seeds differ in scenario state but not in the fixed behavioral policy. Future testing should stress insufficient regrowth, depleted treasuries, failed production, relocation, seasonal yield changes, competing harvesters and longer 90-day horizons.

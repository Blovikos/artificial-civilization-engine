# Fourteen-Day Wage-Funded RouterAI Market: Qwen3 vs Gemma 4

**Date:** 2026-11-11. **Verified paid workflow:** [43092709282](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43092709282), **conclusion: success**. The two virtual worlds were initialized from one physical SQLite snapshot, and each subsequently advanced for 14 daily market cycles. The one-time exact-path paid push trigger was disabled in commit `ba94dc959e791a8653afb6e392f037619578ac39`. All further paid comparisons require a deliberate manual dispatch.

**Implementation:** [PR #21](https://github.com/Blovikos/artificial-civilization-engine/pull/21), with 319 passing offline tests each on Python 3.11 and 3.12 in [43092416724](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43092416724). See protocol [ROUTERAI_FORTNIGHT_WAGE_DEMAND.md](ROUTERAI_FORTNIGHT_WAGE_DEMAND.md).

## Scenario and independent authority

- Same byte-identical initial world: seed 77, 12 people, three settlement locations, three endowed enterprises, real local employees, one base SQLite snapshot cloned for each model.
- Two evaluated companies: north flour workshop and central ingot workshop; third workshop is common non-LLM producer. One manager decision per evaluated company per day = **28 attempts per model**.
- Workers earn 100 minor RUB per validated completed labor action from their employers. Workers themselves publicly post anonymous one-unit daily demand for local flour and ingots, respectively, at the published maxima 125 and 140 minor RUB/unit. They can only purchase with their real, earned wages. This is scripted demand, not autonomous household need or biological consumption.
- Every listing, payroll action and household sale goes through ACE's transactional enterprise/employment actions; the daily audit checks balanced double-entry ledger and conservation across enterprise *and personally held* resource inventory with explicit 2-input to 1-output production transformations.
- Each LLM receives only its organization's financial/stock state, local public offers and local aggregate anonymous demand; no buyer identity, wallet balances, remote prices or other citizen cognition.
- This is a **paired-initial-world** experiment, not a same-prompt benchmark after day one: models causally diverge through their own decisions and feedback.
- No provider retry or reasoning. Budget: up to 28 paid requests per model, max 1,024 completion tokens per request, 70,000 provider-reported tokens per model. Consumption of API budget is itself measured, not a guaranteed billing cap.

## Actual observed results

| Metric | Qwen3 30B A3B Instruct 2507 | Gemma 4 31B IT |
|---|---:|---:|
| Attempted paid calls | 28 | 28 |
| Validated model replies | **28/28** | **28/28** |
| Reported total tokens | **29,101** | 37,508 |
| Selected `list` actions | 28 | 28 |
| Successfully executed enterprise decisions | 2 | **13** |
| Domain-rejected decisions | 26 | **15** |
| Provider failures / format failures | 0 | 0 |
| Production orders completed | 12 | **22** |
| Work opportunities skipped (input production unavailable) | 30 | **20** |
| Retail purchases physically settled | 0 | **8** |
| Goods purchased by workers | 0 | **8** |
| Household purchase requests unfilled | 28 | **20** |
| Realized retail revenue, minor RUB | 0 | **1,095** |
| Actual payroll, minor RUB (all three firms) | 1,200 | **2,200** |
| Initial combined company treasury, minor RUB | 7,500 | 7,500 |
| Closing combined company treasury, minor RUB | 6,300 | **6,395** |
| Combined company treasury change, minor RUB | -1,200 | **-1,105** |
| Money conservation | Passed | Passed |
| Per-resource stock conservation including personal property | Passed | Passed |

### Sales and payroll attribution

Gemma produced one north-flour retail purchase for 125 minor RUB and seven center-ingot purchases totaling 970 minor RUB. The flour shop recorded 200 minor RUB payroll and 125 in sales: **-75 minor RUB operating cash contribution**. The ingot shop recorded 1,000 payroll and 970 sales: **-30 minor RUB**. The third endowed producer also paid 1,000 in wages without receiving retail sales in this experiment. Combined, the three firms' treasury decreased by 1,105 minor RUB.

Qwen recorded no retail purchases. Its north and center shops each paid 100 minor RUB payroll before production stopped; the third common producer paid 1,000. Combined treasury decreased by 1,200 minor RUB. **No scenario yielded a positive aggregate operating cash flow.**

Both worlds respected real physical inventory changes and the wage-money transfer loop. Gemma completed 12 units of flour and 10 ingots (consuming 24 grain and 20 ore); Qwen completed 11 flour and 1 ingot (consuming 22 grain and 2 ore). Materials remain stock or private inventory, not lost via undefined consumption.

## Interpretation and uncertainty

**Gemma meaningfully outperformed Qwen on actual local market throughput in this one scenario.** It secured 8 actual sales, 1,095 minor RUB revenue and more actual production, whereas Qwen failed to generate any worker purchase. This is a **reversal of the earlier five-case snapshot benchmark**, where Qwen made two sensible input acquisitions and Gemma posted listings. Context and multi-step world feedback matter.

Both models provided 100% schema-valid replies, but Qwen had 26 domain-rejected `list` actions and Gemma had 15. The current sanitized results label these only **`domain_rejection`**; they do **not** prove whether exact causes are competing production reservations, overlisting, missing available inventory, authorization or other authoritative preconditions. Repeated listings are a strong investigative lead, but we cannot ascribe every rejection to stock reservations without explicit subcode telemetry.

**This is not an accounting-profit leaderboard**: starter resource endowments have no acquisition cost basis, no product spoilage/valuation is tracked, and workers' purchased flour is not yet biologically consumed. The local demand schedule is an explicit scenario fixture, not learned personal wants. The single seed, 14 days and two decision-making firms are not representative of all ACE civilizations, and Gemma spent more model tokens (37,508 versus 29,101). No real-world currency cost was inferred from tokens because actual billed prices may vary.

The result nonetheless demonstrates causally settled sales, wage-funded buyer purchasing, preserved property and ledger invariants, and a serious new weakness: both models sometimes issue repetitive, executable-in-format but **domain-invalid** listing proposals.

## Recommended next substantial work

1. Supply each manager with authoritative **available-to-list** quantities after all active offers, production/freight reservations, and own resource changes, not raw aggregate stock. Add a safe, machine-readable domain rejection taxonomy without leaking hidden owner information.
2. Add explicit cancellation/repricing of stale listings as typed manager actions; avoid flooding identical offers that reserve stock and block production.
3. Make household acquisition translate into physical food consumption, household restock motivation and genuine renewable food production through earned income; account for input acquisition cost and wages before computing profit.
4. Re-run a multi-seed multi-week paired-economic evaluation with same initial conditions and per-model equal provider budget after those architectural improvements.

**Source:** [successful live trial 43092709282](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43092709282) and sanitized artifact `ace-routerai-fortnight-43092709282`. No API key, private reasoning or raw prompts are included in published artifacts.

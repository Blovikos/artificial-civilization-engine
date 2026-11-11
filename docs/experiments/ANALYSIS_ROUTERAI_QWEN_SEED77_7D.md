# RouterAI Qwen3 30B A3B Instruct: matched seven-day ACE field experiment

**Date:** 2026-11-11. **Workflow:** [GitHub Actions 43086733538](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43086733538) — completed **successfully** on Python 3.11. The one-time paid trigger was authorized for this experiment only and disabled immediately after completion. The manual workflow remains available.

## Configuration

- Seed 77; 40 inhabitants; eight enterprises; three settlements; seven **authoritative virtual days**; twelve nominal ticks/day; fully integrated economy including paid production and finite endowed food/water; state persistence and halfway restart.
- Independent deterministic policy world versus independently initialized RouterAI world using `qwen/qwen3-30b-a3b-instruct-2507`, the no-reasoning chat-completions model; identical nominal inputs.
- Strict paid ceiling of **three attempted API requests** and **15,000 reported tokens** (not a hard financial billing cap). This run used **3 calls and 2,090 provider-reported tokens**.
- Both worlds performed ledger, per-resource conservation, and finite provision audits. Success does not imply a stable self-sustaining economy.

## Measured metrics

| Metric | Deterministic baseline | RouterAI Qwen3 |
|---|---:|---:|
| Actual simulated days | 7.008 | 7.002 |
| Completed production orders | 16 | **20** |
| Paid work actions | 16 | **20** |
| Skipped work opportunities | 40 | **36** |
| Skips: manager absent | 36 | 36 |
| Skips: worker absent | 0 | 0 |
| Skips: production unavailable | 4 | 0 |
| Enterprise purchases | **4** | 0 |
| Successfully executed enterprise decisions | **14** | 3 |
| No-action enterprise decisions | 0 | 0 |
| Rejected enterprise decisions | 5 | 16 |
| Breakdown of rejections | `domain_rejection: 5` | `budget_exhausted: 16` |
| Remote model requests | 0 | **3** |
| Validated remote model responses | n/a | **3** |
| Provider-reported tokens | 0 | **2,090** |
| Format repairs / invalid replies / empty replies | n/a | **0 / 0 / 0** |
| Food consumed in livelihood scenario | 26 | 25 |
| Water consumed in livelihood scenario | 70 | 71 |
| Total organizational treasury balance (minor RUB) | 18,400 | 18,000 |
| Aggregate systemic money conservation | **Passed** | **Passed** |

In the baseline, 16 actual production orders transformed 16 grain and 16 ore into 8 flour and 8 ingots, respectively. With Qwen, 20 orders transformed 20 grain and 20 ore into 10 flour and 10 ingots. Aggregate resource stock is conserved **after accounting for these real conversion recipes**, not by naïvely holding each aggregate unit constant.

The Qwen world completed a quarter more production orders (20 vs 16); this finding **cannot be causally attributed to Qwen economic superiority** without more investigation. Altered action duration, timing, scheduler order, and local organizational decisions may shift work opportunities in small deterministic-seed worlds.

## Technical conclusions

1. The RouterAI endpoint worked with the separately configured `ROUTERAI_API_KEY`; all three model replies validated against the enterprise-decision schema, all three authorized resulting operating actions, and no JSON repair or raw reasoning replay was necessary.
2. Sixteen downstream scheduler encounters in the paid world were rejected **solely because the three-call budget had already been reached**. They are not invalid output, domain rejection, HTTP failure, or "no action" decisions. An exhausted budget is a distinct evaluation artifact.
3. The three successful Qwen actions were **not purchases**. Aggregate telemetry presently cannot determine whether they were listings, reserve assessments, or other allowed action types. Do not fabricate a transaction count or precise action types.
4. The deterministic world made four inter-enterprise purchases, compared to zero in Qwen's capped world. The outcomes are **not equal-opportunity decision experiments**, because the deterministic policy continued to operate after Qwen's small, intentional API budget was depleted.
5. No residents commuted via the new voluntary attendance planner; manager absence remained at 36 missed opportunities in both runs. Material endowments are finite. Thus the trial does not establish a self-sustaining autonomous civilization.

## Recommended next experiment

- Evaluate provider decisions **offline against a saved, privacy-bounded set of identical firm observations**, with the same number of decision opportunities and cost/latency/JSON validity metrics for Qwen and Gemma; every accepted proposal must still be checked against the authoritative ACE domain policy.
- For full world comparisons, use enough budget to cover the intended opportunity count or explicitly **fall back to deterministic actions on model budget exhaustion**, recording fallback separately; don't interpret `budget_exhausted` as a model decision.
- Track accepted action type, real offers and purchases, and firm-level objective changes through sanitized per-action audits; avoid logging hidden reasoning or unrelated residents' private state.

**Evidence:** [GitHub Actions comparison](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43086733538). Earlier [paid smoke](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43085917987) used the same Qwen model with two correct responses; this seven-day experiment is a distinct, three-call run.

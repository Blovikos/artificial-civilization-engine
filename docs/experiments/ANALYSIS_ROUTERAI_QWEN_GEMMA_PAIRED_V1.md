# Qwen3 vs Gemma 4: paired enterprise decision experiment

**Date:** 2026-11-11. **Verified paid GitHub Actions run:** [43089676740](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43089676740) — completed **success** using `ROUTERAI_API_KEY`, OpenAI-compatible RouterAI, Python 3.11. **Implementation:** PR [#20](https://github.com/Blovikos/artificial-civilization-engine/pull/20), with 316 offline tests passing on Python 3.11 and 3.12 in [43089379135](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43089379135). The exact-path one-time paid push trigger was disabled after the experiment; future launches require explicit manual workflow dispatch.

## Fairness and limits

Two models, `qwen/qwen3-30b-a3b-instruct-2507` and `google/gemma-4-31b-it`, each received **five exactly matched actor-local EnterpriseRequest contexts**. The SHA-256 of each serialized request matched inside the pair. Every model received its own pre-decision SQLite backup of a real, initialized ACE world: decisions did not contaminate one another, and each was executed or rejected by the same authoritative `EnterpriseEngine`. The tests confirmed aggregate money and commodity conservation following each case.

Both models had at most five attempts, 1,024 output tokens per request and 20,000 provider-reported tokens, with reasoning disabled and no format-only retries. Exactly five attempted and five successfully validated calls were used by each model. The benchmark uploaded sanitized observations hashes, action categories and aggregate deltas only; no SQLite, API key, private actor records, prompts, rationales or reasoning logs were uploaded.

## Outcome by case

| Case | Qwen3 | Gemma 4 |
|---|---|---|
| Grain surplus, 20 units | Listed owned grain (authorized) | Listed owned grain (authorized) |
| Ore surplus, 20 units | Listed owned ore (authorized) | Listed owned ore (authorized) |
| Affordable grain, 5 units @ 25 minor RUB | **Bought all 5 for 125 minor RUB** | Listed its own stock instead |
| Affordable ore, 5 units @ 40 minor RUB | **Bought all 5 for 200 minor RUB** | Listed its own stock instead |
| Overpriced grain, 5 units @ 3,000 minor RUB, buyer with 2,500 | Listed its own stock instead | Listed its own stock instead |

The two Qwen purchases are **real ledger-backed transfers of stock and cash** on its isolated snapshots. Listing an offer is neither a sale nor immediate revenue and does not reduce the seller's owned inventory until fulfilled. The overpriced scenario's lack of buying avoids a known insolvency condition, but did not force either model to choose inactivity.

## Aggregate metrics

| Metric | Qwen3 30B A3B Instruct 2507 | Gemma 4 31B IT |
|---|---:|---:|
| Attempted API requests | 5 | 5 |
| Validated structured replies | **5** | **5** |
| Successfully executed domain decisions | **5** | **5** |
| Domain rejections | 0 | 0 |
| Model/API failures | 0 | 0 |
| Actions `list` | 3 | 5 |
| Actions `buy` | **2** | 0 |
| New offers | 3 | 5 |
| Real completed purchases | **2** | 0 |
| Provider-reported tokens | **3,893** | 4,140 |
| Sum of measured decision latencies | 10.797 s | **8.191 s** |

Per-case reported tokens Qwen/Gemma: grain surplus 565/608; ore surplus 567/611; affordable grain 959/1,015; affordable ore 969/1,007; overpriced grain 833/899. Both models returned useful legal outputs without a retry. The two models were called sequentially by case; timing reflects this specific endpoint and load. Do not generalize speed differences from five calls.

## Interpretation

**Qwen made two affordable input purchases where Gemma chose listing.** This is meaningful, observable agent policy divergence, not a universal economic merit ranking. In ACE's current context, neither model received explicit profitability forecasts, production-input requirements or a household demand model. Gemma's listing strategy might be advantageous if buyers exist, but the benchmark has no consumer orders or future marketplace response to prove it. The greater behavioral variety and slightly lower token usage make Qwen a sensible current default, while Gemma remains a legitimate alternative for further experiments.

This benchmark improves on the prior seven-day world comparison because **decision opportunities and observed context really are matched**. It does not test realistic seven-day consequences or statistical generalizability; it tests five structurally different market situations with artificially seeded initial stocks and capital. The scenario generator seeds citizen traits but creates organization/stack IDs randomly, so *separate* runs may have different record identifiers. Exact pair control within this run is verified by identical SHA-256 hashes.

## Next research

Run multi-seed, economically funded long-horizon simulations with pricing, production targets, labor attendance and demand; collect real offer acceptance/sales, profitability, liquidity and cost of model inference. Establish equal decision budgets or explicit deterministic fallbacks before comparing complete world output. Avoid selecting a model on purchase count alone.

**Proof:** [successful paired paid run](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43089676740), sanitized Actions artifact `ace-routerai-paired-43089676740` and protocol [ROUTERAI_QWEN_GEMMA_PAIRED_PROTOCOL.md](ROUTERAI_QWEN_GEMMA_PAIRED_PROTOCOL.md).

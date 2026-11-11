# ACE Civilization v2 — first long-horizon findings (seed 77)

**Evidence:** GitHub Actions run [43018162273](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43018162273), completed successfully on November 11, 2026, Python 3.11.18. The workflow input was `days=90`, seed `77`, population `40`, eight enterprises, three settlements, `ticks_per_day=12`, deterministic provider with no external LLM calls. Source revision: `565d7f40090fb035a0b563469418b3fa7e26cdf1`.

## Observed totals

| Measure | Opening | Final / total |
|---|---:|---:|
| Inhabitants | 40 | 40 |
| Active enterprises | 8 | 8 |
| Economic accounts | 17 | 17 |
| Initial resource units (grain + ore) | 160 | 152 stock/transit units including processed output |
| Completed organization production orders | 0 | 8 |
| Recorded paid-work actions | 0 | 8 |
| Enterprise purchases | 0 | 3 |
| Accepted enterprise operating actions | — | 7 |
| Rejected operating actions | — | 0 |
| Work opportunities accepted | — | 8 |
| Work opportunities skipped | — | **712** |
| Organizational treasury balances, minor RUB | 20,000 | 19,200 |
| Complete ledger transactions | 8 | 19 |
| Net of all system and non-system balances | 0 | 0 |
| LLM provider calls | — | 0 |

Recorded transformation: 80 units of grain become 72 grain + 4 flour; 80 ore become 72 ore + 4 ingots. Four batches of each recipe consume 2 input units to produce 1 output unit. The reduction of eight aggregate units is therefore explained by eight committed recipes, **not lost stock**.

## Critical time-axis confounder

The workflow requested `90` reporting intervals, but recorded `1088` authoritative world steps and an elapsed virtual time of **355.009 days**. This happened because the old runner used a fixed number of `ticks_per_day` scheduler invocations as a substitute for elapsed world time, even though ACE actions are duration-based; additional explicit worker actions also advance the world. As a consequence, the run **cannot legitimately be interpreted as a 90-virtual-day outcome**. All above numbers belong to that 355-day virtual exposure.

## Interpretation and hypotheses

Eight completed production orders and three enterprise purchases prove that the integrated pipeline can perform labor, stock conversion, wages and trade while financial and material invariants hold at checkpoints. They do **not** demonstrate a sustainable production cycle: only 8 of 720 scripted daily production opportunities were accepted (~1.1%). The previous run did not record reasons for the remaining 712: likely candidates include absence of workers or managers, insufficient enterprise cash, missing stock, and rejected work. Their relative contributions are not inferable from that run and should not be invented.

The original scenario contains finite initial raw material without autonomous replenishment, household consumption or long-term demand. No conclusion about profitability, population welfare or robust civilizational survival is warranted.

## Corrective and comparative plan

1. Run the integrated horizon by **authoritative virtual clock** rather than scheduler invocation count, and reinitialize/restart by calendar time.
2. Include mutually exclusive opportunity rejection reasons: `worker_absent`, `manager_absent`, `insufficient_treasury`, `production_unavailable`, `work_rejected`.
3. Keep per-material/units and balanced-ledger invariant checks at actual virtual calendar checkpoints.
4. Compare the corrected **7-day** deterministic baseline and opt-in Nemotron run with identical seed, population, enterprises, recipes, initial resources and limited model calls. This isolates enterprise decision-provider differences more faithfully, although model latency, stochastic replies and non-deterministic UUIDs still obstruct bit-for-bit trace reproducibility.
5. Do not escalate to expensive 90-day LLM experiments until both time semantics and structured model response reliability are verified. Real provider execution uses GitHub Actions secret only and must be manually dispatched.

This document is a historical analysis of completed run `43018162273`. Future results must not silently overwrite or reinterpret its recorded duration.


## Controlled live rollout

To run exactly one limited real-provider comparison without relying on the workflow-dispatch API, the merged workflow recognizes one specifically named trigger marker on `main`, `.github/experiment-triggers/civilization-nemotron-seed77-v1.txt`. Ordinary commits do not match this path. The one-shot trigger uses seed 77, 7 authoritative virtual days, five maximum API attempts and at most 40,000 reported tokens; the manual workflow remains available with selectable 3/5/10 attempts. The marker must not be added until branch CI passes and main includes the updated workflow. Adding it is an actual live-network action; report success only after that Actions run finishes.

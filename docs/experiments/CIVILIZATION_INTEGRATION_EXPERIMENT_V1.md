# Civilization Integration Experiment v1 — proposed test protocol

## Why this is a separate gate
Unit and integration tests prove specific rules, not that a small civilization can sustain itself over simulated months. A full test must be **reproducible**, **auditable**, **quantitative** and **non-prescriptive**: agents are not required to profit, cooperate or form an ideal society. Failures must distinguish engine faults from legitimate economic collapse.

## Proposed synthetic world (not yet a runnable fixture)
- 3 settlements, connected by a small known-route network with topology that can change.
- Initially 30–50 persistent residents, heterogeneous in needs, skills, memories, knowledge, location, capital and preferences.
- 6–10 enterprises: raw material producers, processors, shops and carriers; explicit productive recipes, stock, facility capacity, wages and transport obligations.
- Initially finite resources, explicit inventory ownership and zero hidden monetary minting. Any external resource replenishment is an explicit scenario mechanic with event provenance.
- 90 virtual days at first, extended to 365 when reliable. At least 3 deterministic seeds with identical configuration, plus alternate conditions testing robustness.

## Harness to build in later stage
1. Structured, version-controlled world scenario file, explicit initialization ledger and seeded deterministic providers. Record git commit, Python version, scenario checksum and seeds.
2. Headless batch runner that advances the normal WorldSimulationScheduler and optional systems, never bypassing domain actions. Use checkpoint/restart halfway through one run.
3. Periodic independent snapshot audit: cash conservation including system and escrow accounts; double-entry ledger balancing; ownership and inventory conservation (including active reservations and transit); no duplicate event/application/action/transaction IDs; worker existence and wage correctness; virtual-time causality; no private cognition leakage to other actors.
4. Aggregate every virtual day: living population, active contracts, employment participation, units produced/consumed/traded/transferred, stockouts, idle capacity, unfilled needs, unmet demand, transaction prices, revenue, payroll, obligations, missed deliveries, insolvency and business shutdowns. Measure social network activity only when those subsystems are enabled.
5. Generate JSON/CSV metrics, timeline/event samples, a machine-readable run manifest and concise human-readable diagnostics. Persist artifacts in CI for inspection.
6. Counterfactual runs: remove one supplier, close a transport edge, interrupt carrier staffing and create a buyer cash shortfall. Check whether effects propagate through valid observed dependencies instead of scripted outcomes.
7. Run a small (<5-minute target, to be calibrated) smoke experiment in CI for Python 3.11/3.12, and a distinct longer experiment for economic/behavioral analysis with recorded CPU, memory and event throughput.

## Acceptance criteria, not guaranteed social outcomes
**Always required:** 0 unauthorized cross-location transfers; 0 duplicated cash/stock; 0 invalid negative spendable balances; 0 causal timestamp regressions; 0 data corruption after restart; 0 actor access to private unrelated memories; 0 inconsistent ledger and escrow settlement.

**Diagnostic rather than pass/fail:** survival of firms, mean welfare, wages, trade volume, inequality, efficiency, migrations, business profitability and institutional emergence. A society can fail economically without the engine failing.

**Reproducibility:** same seed + scenario + deterministic provider + version should produce matching canonical state/event checksums. Alternate seeds should show explainable outcome variation.

## Current state
This is a proposed protocol, **not** a claim that a 90-day world was run. The first automated smoke harness should be implemented after remote freight and financial obligations are stable, with scenario, baseline metrics and performance budgets established before any broad scaling.


## First executable slice

The runnable CLI in `app/experiments/civilization.py` implements seeded three-settlement initialization, stock/currency conservation audits, middle-of-run persistence restart, daily metrics and an opt-in bounded enterprise provider using OpenRouter Nemotron. The default offline CI smoke covers a small scenario. This does not yet cover the complete full-community agent/labor/production causal experiment specified above. See `OPENROUTER_NEMOTRON_RUNBOOK.md` for setup and modes.

# Civilization Integration Experiment v2 — Staffed Economy

## Scope

The existing three-settlement scenario gains an **optional** `--integrated-economy` path that uses the real ACE employment, organization production, economic ledger, and world scheduler code. This is not a separate mocked economy or a guarantee of healthy outcomes.

## Causal cycle

1. Each founding enterprise has an existing workshop, initial owned resources, and balanced treasury funding. Scenario creation recruits a distinct co-located resident via a real job posting, worker application, accepted contract, membership and currency wallet.
2. At the beginning of each test day, a deterministic opportunity policy checks **actual worker and manager location**, treasury affordability and available owned input stock. It may propose an organization production order, with all existing reservation checks.
3. The worker's `work` proposal goes through `SimulationEngine.step`. Within its authoritative transaction: elapsed time, physiology, work records, wage transfer and productive labor are committed; completion consumes reserved inputs and creates output.
4. The ordinary `WorldSimulationScheduler` advances independent resident behavior, locally visible enterprise decisions, deliveries, loan installments and all optional systems already enabled by the harness.
5. Market strategies can offer surplus processed goods and buy available local goods with treasury reserves; a successful sale is still separately validated and ledger-settled.
6. After each configured day, independent audits confirm financial double-entry and total-money conservation. Organization stock and in-transit resource quantity are compared against opening endowments **adjusted by the real recipe outputs minus real recipe inputs for completed orders**.

## Telemetry

`daily_metrics.csv` includes actual virtual time and elapsed days, production completion count, actual work-record count, actual enterprise purchase count, money and inventory balances. `manifest.json` adds aggregate accepted/skipped work opportunities and completed orders, alongside existing LLM usage and provider validity metrics. The existing restart-halfway behavior reconstructs the scheduler, world and inhabitants from SQLite and uses stable workplace contracts.

## Reproducible smoke and broader experiment

Offline GitHub Actions for Python 3.11/3.12 execute the original deterministic two-day baseline **and** a two-day integrated scenario with a seeded local workforce. These prove rule consistency but do not imply that the 90-day long-horizon experiment has already been run.

Example longer deterministic scenario:

```bash
python -m app.experiments.civilization --days 90 --residents 40 --enterprises 8 --ticks-per-day 12 --seed 42 --integrated-economy --database data/civ-v2.sqlite3 --output data/civ-v2-report
```

Never overwrite an existing database file. All real OpenRouter calls remain optional; `--provider openrouter` uses the existing small call/token limits and environment secret.

## Intentional limits

The workplace opportunity policy is deterministic and **scenario-defined**, not a newly emergent worker preference, periodic payroll or fully autonomous staffing negotiation. A worker who leaves the facility can no longer be compelled to work. Resource depletion, absenteeism, insufficient treasury, invalid stock, sickness/needs and market fragmentation can reduce production. These are legitimate causal outcomes, not automatic test failures. No scheduled household consumption, family dynamics, wages tied to output market value, vehicle movement, resource regeneration, or full social/economic sustainability assertions are added by this stage. Actor-specific knowledge and transaction boundaries remain authoritative.


## Manual 90-day GitHub experiment

The workflow `.github/workflows/civilization-integration-v2.yml` is manually dispatched with a seed (42, 77 or 123) and a horizon of 7, 30 or 90 virtual days. It uses 40 residents, eight organizations and 12 ticks/day with no LLM calls or secret. Reports are uploaded as `manifest.json` and `daily_metrics.csv`. Successful completion proves tested invariants, not sustainable autonomous social behavior. A 90-day run is not claimed until the manual workflow actually completes.

Resource conservation is audited per `resource_type:unit` in addition to aggregate totals, including in-transit goods and recipe-specific consumed and produced materials.


## Clock-corrected horizon and paired provider evaluation

The old fixed-count scheduler loop was a clock-label approximation: action duration is variable, and explicit work actions also advance the world's time. The seed-77 run requested 90 days but advanced 355.009 virtual days. The corrected integrated experiment checks the authoritative world clock against its target, records calendar checkpoints, restarts at the actual midpoint, and enforces a tick safety cap. It classifies why each scheduled paid-work opportunity was skipped rather than attributing all inactivity to an inferred cause. The manual-only Nemotron comparison runs a matched 7-day deterministic and live-provider experiment with the same seed and bounded 3/5/10 API attempts. It exposes only aggregate metrics, not prompt data or keys. [Read the initial findings](ANALYSIS_SEED77_90D.md).


## Attendance and economic intention experiment

A bounded scenario-level policy can recommend one actor-specific, personally learned hop toward the workplace when livelihood/needs/schedule support attending. `SimulationEngine.step` authorizes the real movement; a separate action validates work and production. No route knowledge or income from other characters is exposed. The enterprise model is provided nonbinding opportunity hints based solely on public local offers and owned stacks. The [v1 specification](../specifications/VOLUNTARY_WORK_ATTENDANCE_V1.md) lists evidence and limitations.


## Initial work attendance evidence and finite-provision experiment

The first seed-77 seven-day experiment [43023376108](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43023376108) found 0 commute attempts: 80 actor-days refused due to health or needs, and 8 lacked a learned route. This extension endows each settlement with finite public food/water and executes a bounded personal eat/drink decision through the real ACE engine before attendance selection. Outcomes report actual consumed units and independently check no uncaused resource increase. The scenario still needs physical recovery and route-learning economics for sustained employment.

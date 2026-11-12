# Cross-seed / ecological local-price robustness matrix v1

## Purpose

A single matched 95-versus-120-minor-RUB price experiment can show how asking-price
policy affects paid sales, actual earned-wage nutrition, firm liquidity and hunger
*in that particular run*. It does not establish whether an apparent improvement
is robust to different actor decisions, the deterministic seed or ecological supply.

`python -m app.experiments.price_regime_matrix --output price-regimes --days 30 --seed 77 --seed 88 --regeneration 0 --regeneration 1`

Runs four independent **matched pairs**, eight authoritative offline simulations:
each control and treatment retains the same seed, regeneration and finite starting
capital, and differs only in initial firm asking-price policy. No free public food
is seeded, no money is added during the run and all underlying per-pair enterprise
cash bridges must reconcile. Defaults use seeds (77, 88), regeneration (0, 1),
30 days and price policies (95, 120). The bounded maximum is eight paired runs
of 2–90 days. This is a manually launched research experiment, not a required
large PR smoke suite.

## Report contract

Each pair has its own `baseline/renewable-report.json`,
`treatment/renewable-report.json` and `price-comparison.json` from the previous
verified stage. The matrix writes `price-regime-matrix.json` with one record
per seed/regeneration, the exact **treatment minus baseline** difference of all
real measured metrics, and per-regeneration totals with positive/negative/zero
pair counts. Separating regeneration regimes avoids burying ecological reversals
in a single global average. The reports are observer outputs, not additional
world knowledge supplied to resident or enterprise decision providers.

This stage explicitly does **not** declare causal mediation, universal price
elasticity, confidence intervals, equilibrium, solvency or societal
self-sufficiency. A seller's *initial* quote may be repriced by the existing
bounded treasury policy; public maximum stated willingness to pay is not an
individual buyer's wallet. Initial cash, world ecology and genuine wage-backed
market spending remain fully authoritative.

Automated tests isolate orchestration, exact aggregations, audit rejection,
input bounds and the no-overwrite safety contract. The earlier integration
test exercises real 12-day matched paid-food physics and settlement. Both
Python 3.11 and 3.12 full GitHub Actions suites are required before merge.

# Matched local retail price and wage-cashflow sensitivity v1

## Research question

The bounded renewable-food economy has real wage income, finite enterprise treasuries, verified purchased food and local enterprise offers. Its default deterministic retailer quotes 95 minor RUB for flour, while the work opportunity pays a scenario worker 100 minor RUB and an independently verified manager may earn a 20 minor RUB service fee. This creates a possible affordability-versus-business-cash tradeoff; it is **not** evidence that price alone causes the long-horizon collapse. Any price increase can also exclude buyers who earned only 100 minor RUB.

## Controlled intervention

`renewable_trial(..., adaptive=True, adaptive_initial_price_minor=N)` permits an opt-in initial asking price of 1–125 minor RUB, with the previous 95 default unchanged. The existing `AdaptiveEnterpriseProvider` still sees only enterprise-owned resources, its own treasury, public local demand ceilings and its own offer data. It cannot see or directly set a household wallet, physiological condition, privately purchased food, or future payroll. Price proposals still pass through authoritative enterprise validations; retail sales still debit a real buyer wallet, move physical stock and credit firm cash in a balanced transaction. An existing low-treasury price adjustment in the provider remains in effect; the parameter is *initial asking price*, not a guaranteed executed unit price.

`python -m app.experiments.local_price_experiment --output ... --seed 77 --days 90 --baseline-price-minor 95 --treatment-price-minor 120` runs a pair with otherwise matching deterministic seed, ecological regeneration, zero public food endowment, individual labor/harvest choice, real paid-food physical time, private daily nutrition/rest, real manager compensation and finite starting enterprise capital. It produces the two full per-simulation reports plus `price-comparison.json`.

## Outcomes and boundaries

Comparison reports real completed production, paid retail transactions, revenue, purchased food consumption, severe-hunger person-days, absent versus unaffordable local offers, physiology-driven work refusal, employer treasury shortages and last production/transaction dates. It does not assert the treatment is better, nor does it give an agent the investigator's global report. The experiment rejects any fresh money, replenished public meals or failed cash-bridge reconciliation. More revenue per sale is not equivalent to household affordability, higher aggregate sales or enterprise profitability. Initial enterprise capital and natural resources are explicitly endowed and sustainability cannot be inferred from 12 or 90 virtual days.

The trial is deterministic and provider-neutral; no external LLM is required. Regression tests cover the independent policy value, demand ceiling, private field exclusion, invalid scenario prices and matched 12-day zero-public-food physical and financial audits. Python 3.11 and 3.12 Actions are required before claiming a verified implementation.

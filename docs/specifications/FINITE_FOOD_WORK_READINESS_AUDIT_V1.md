# Finite community food dependency and work-readiness attribution v1

## Problem

Earlier sequential eat-then-sleep experiments improved output, but always began with 72 free community meals. That is a finite subsidy: without a zero-endowment comparison, the experiment cannot establish market-funded nutrition or enterprise self-sufficiency. Initial reserves must be a controlled experimental variable rather than an implicit success condition.

## Authoritative scenario contract

`--community-meals-per-location N` (0–240, default 24) is accepted only with `--finite-community-food`; the default preserves previous scenarios. At world creation the exact same N units are assigned to each of the three public locations, with an explicit world-object provenance. N=0 means no public meal can be consumed; an eat proposal cannot create one. All replenishment remains forbidden; real SimulationEngine eat actions alone debit meals, with daily object conservation checks. The report records N and actual opening/closing provisions. No wages, free inventory or food are added by this feature.

The existing paid household market and real organization production continue without intervention. When an actual production opportunity is available the experiment counts it. A separate physical-refusal tally captures actual individual refusal when energy is below 0.2 or hunger is above 0.9; other refusals are counted separately. Production unavailability and insufficient payroll capital remain separately reported. These are **experiment observations**, not private data made available to employer decision providers. The work policy and real labor authority are unchanged.

## Evidence gate

Run matched 90-day scarcity (seed 77, ecological regeneration 1/day) and drought (seed 88, regeneration 0/day) with same sequential care, day-10 voluntary departure, accepted local recruitment, and independent paid household choice, but with 0 and 24 initial public meals per settlement. Report completed production orders, real paid purchases, bodily and other refusals, accepted hires, spent money, physical food and public stock balances. Python 3.11 and 3.12 CI must succeed before completion. **Do not claim market-funded sustainability merely because money is conserved.** Even 90 days can be insufficient to show a self-supporting food system.

## Measured outcomes (Python 3.11 and 3.12 verified)

[Actions #43134385837](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43134385837) ran paired 90-day worker-departure scarcity and drought tests. At 0 free public meals per location, both scenarios completed 3 real orders and 2 paid purchases; at 24 meals per location (72 total), scarcity completed 17/11, drought 20/14. Each had one actual departure and one consensual replacement, no injected money, and conserved financial totals. Removing public food reduced real sleep actions from 410 to 252. The food transfer's effect is causal for this controlled policy comparison, but neither outcomes nor monetary conservation prove an independent self-financing food economy. PR CI completed successfully on both Python versions; post-merge CI is still a separate gate. [Analysis](../experiments/ANALYSIS_FINITE_FOOD_DEPENDENCY_90DAY_V1.md).

# Individual food reserve planning, locally bounded cognition v1

## Motivation and boundary

Previously, the resident's rule policy only sought food after hunger had already risen. This made the real market a purely reactive emergency response, even when an affordable, locally known food offer and earned personal cash were available. Persistent planned ownership can support later independently chosen physical meals, but must not add free resources, hidden income or omniscient price forecasts.

## Private planning policy

`FoodReservePlanningProvider` is an interchangeable, deterministic provider with a preferred `reserve_days` of 1–3 and optional `minimum_cash_minor` protected liquidity. Its `HouseholdRequest` contains only its own `hunger`, spendable own wallet, carried **provenance-verified already purchased** flour, local active offers, current virtual day and whether the actor is considering a **meal** or **purchase**. A meal opportunity consumes personal food only if hunger has reached the existing biological threshold; purchasing is not permitted in that opportunity. A purchase opportunity compares owned units to the desired finite reserve and selects the cheapest currently observed local flour, only when real cash is sufficient **after keeping protected balance**. A purchase can occur before the actor feels hungry and transfers exactly one paid unit through the existing transactional `EnterpriseEngine.purchase` authority. It never guarantees future income or provisions. This is an individual *rule-based* forward policy, not a learned model or a claim of full intertemporal utility optimization.

All purchasing choices use the existing once-per-character-per-local-day outcome ledger. Daily meals still use the separately deterministic, replay-safe paid `SimulationEngine.step` and real physical world time. Purchases are not scripted endowments. Default nonplanning household behavior and all historical economy modes remain intact. The `--household-food-reserve-days` option may be enabled only with `--individual-households --paid-morning-care --paid-food-world-time`, and the protected money setting is optional. Every day logs aggregate actual carried paid reserve, not inferred intentions, in `daily[].food_reserve_units`.

## Experiment

Two independently seeded 90-day ecological worlds (scarcity seed 77 regeneration 1/day and drought seed 88 regeneration 0/day), 12 residents and three real enterprises each, compare exactly matched default reactive households against a two-day reserve provider, with identical personal time-bearing meals, postpaid-meal voluntary sleep, worker departure and local replacement. Both worlds start with **zero public community meals**, but retain scenario initial company assets and ecological inputs. Report actual completed orders, paid purchases, physical rest, final stock reserve, conservation checks, and any failures of productive continuity. Showing more purchases alone or high household stock is not proof of sustained success. No outside money, forced employer behavior, extra food production or LLM dependency is allowed.

## Tests and release

The fast Python 3.11/3.12 gate checks anticipatory buying before hunger, real offer stock and cash debits, positive reserve limits, cash preservation, separate meal/shop opportunities, no wallet leaks, replay, and a small paired zero-pantry integration. Full matrix then runs once for each Python version, before PR merge and again on main. Record the measured result, including a possible lack of improvement. Successful full Actions status is required to mark this stage complete.

## Stocked market with morning and afternoon listings

The existing two-unit reserve policy can use the early buying window even while sated or already carrying one paid unit. The same daily acquisition checkpoint applies across both windows. Meals still require the actor's independent choice and debit of physically owned flour.

Run `python -m app.experiments.food_reserve_window_study --output reserve-study --seed 77 --days 30`. At each quote (25 and 95 minor RUB), compare reactive buying and two-unit reserves with afternoon-only access and with prework access. Arms share the opening stock, zero public meals, opening wallet allocation and fresh-output afternoon listing policy. The comparison reports completed work, hunger, spending outcomes, carried reserves and actual paid meals on mornings with no offer anywhere in the world. The global no-offer measure is conservative and does not count every morning in which an individual lacked a local offer. The two seeds run offline in Actions.

# Economic food-access bottleneck audit v1

## Purpose

Recent zero-public-pantry comparisons demonstrate verified time-consuming paid meals, finite enterprise capital, genuine local orders and a protected-cash food-reserve policy, but they do not yet explain why production and trade fall to single digits within 90 days. This audit measures the **separate observational constraints** of physiological need, individual money and current local food supply before introducing any new money, minimum purchases, guaranteed work, price subsidy or forced enterprise decision.

## Authority and privacy

`classify_food_access` operates only in an investigator-owned reporting path. It can individually read `HouseholdRequest` objects produced by the existing strict `AutonomousHouseholdScheduler._request`, containing that person's own actual wallet balance, bought-and-carried (purchase-provenance validated) flour, hunger and locally visible active market offers. The result **must** contain only aggregate integer counts, not actor identifiers, wallet balances, purchase histories, employment IDs or private health values. There is no new information provided to any worker, manager, enterprise strategy or LLM.

A hungry resident (hunger ≥ 0.4) is counted either with already-owned paid flour, or without it. Residents without food are partitioned into: **no local active sellable flour offer**, **a local offer exists but the resident cannot afford one unit after keeping explicitly protected cash**, and **at least one local offer is currently affordable**. The categories are mutually exclusive, checked by an audit invariant. Severe hunger is separately counted at ≥ 0.75. Positive `remaining_quantity`, unit `units`, resource type `flour` and the resident's current location are required before an offer counts; an apparent affordable offer is not a guarantee that another simultaneous resident won't buy it first.

The scenario writes `daily[].household_access`, and summarizes exposure in `household_access_summary.person_days_*`, as well as `last_production_day` and `last_paid_purchase_day`. Days are 1-indexed. An absent last day means no matching event. The summary reports *end-of-day observational access*, not intent or reasons for private decisions. It must not be used as a secret omniscient information channel for resident providers.

## Verification and interpretation

Test classifications with forged remote, nonstocked and expensive offers, separate cash reserve, duplicate actor exclusion, proper split totals, private output and a real 12-day zero-public-food trial whose money and material audits remain enabled. Long 90-day seed 77 scarcity and seed 88 drought controls already exist in CI, including the new paid household reserve policy. Audit must never mutate those runs. CI should run focused Python 3.11/3.12 gate before the full economic suite once.

Measured person-days of absent offers versus unaffordable offers **identify candidate bottlenecks, not causal attribution**: published demand, employer payroll and individual work refusal remain independent processes. Follow-up causal experiments should change only one market or wage policy at a time and compare production, hunger, stock and conservation with matched seeds. Money conservation alone is not sustainability.

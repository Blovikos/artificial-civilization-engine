# ACE Livelihood & Attendance: Measured Seven-Day Field Results (Seed 77)

Date: November 11, 2026. Both experiments used 40 residents, eight enterprises, three settlements, identical seed 77, seven authoritative virtual days, no external LLM requests.

| Metric | Before provisioned livelihood | With finite food/water and calibrated consumption |
|---|---:|---:|
| GitHub Actions | [43023376108](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43023376108) | [43025188710](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43025188710) |
| Final outcome | Success | Success |
| Actual virtual days | 7.009 | 7.008 |
| Committed production orders | 8 | 16 |
| Accepted paid work opportunities | 8 | 16 |
| Skipped work opportunities | 48 | 40 |
| Worker absent | 44 | 0 |
| Manager absent | 4 | 36 |
| Production unavailable | 0 | 4 |
| Work rejected | 0 | 0 |
| Commutes attempted / accepted | 0 / 0 | 0 / 0 |
| Declined attendance for bodily needs | 80 | 36 |
| Unknown workplace route | 8 | 0 |
| Public food consumed through optional self-care | 0 | 26 |
| Public water consumed through optional self-care | 0 | 70 |
| Scheduler ticks | 36 | 473 |
| Provider API calls / tokens | 0 / 0 | 0 / 0 |

Both seven-day runs include halfway SQLite restart and standard ledger/material invariants. A first attempt to add food/water using five-minute actions [43024667225](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43024667225) **failed** the virtual-time tick safety cap; meal duration was calibrated to thirty minutes, drinking to fifteen minutes, and the bounded maximum increased to 192 ticks per virtual day. This explains why richer personal activity needs a different performance budget; the failed run is not hidden.

## Interpretation

Finite local sustenance and need-driven choices **coincided with doubling paid production from 8 to 16** in the matched scenario and eliminating worker-absence skips. These are observed results, not a proof of a general causal law: changes to the quantity and duration of actions can also change the world scheduler's round-robin trajectory. Most remaining skipped jobs are now due to **manager absence**, not missing workers.

Crucially, the policy **did not produce any commute** in either run. This means we have not yet demonstrated successful long-distance voluntary attendance. The improvement came from keeping workers locally able to satisfy needs and act, rather than from new route-following behavior. No relocation or teleportation was used.

The 96 recorded self-care consumptions are real authoritative eat/drink actions decrementing finite public world-object stock. The public endowment is a scenario initial condition, not resource replenishment; it will be exhausted unless the economy eventually produces food and water.

## Next engineering questions

1. A real individual schedule/commute planner that can combine sleep, known local route discovery, paid attendance and voluntary manager duty without making health secondary to money.
2. Replace free public endowments with earned-income access to food/water, replenished through explicit production and trade, preserving resource and money conservation.
3. Keep parallel economic and behavioral models empirically distinct. Real Nemotron's validated `no_action` calls should be addressed with more actionable local opportunities and measured live retesting, not by forcing transactions.
4. Perform multiple actual 90-day seed comparisons with quantified survival, production, resource scarcity and performance.

## Boundaries

This is still a developer-seeded experimental livelihood policy, not an emergent autonomous family/household economy or a full self-sustaining society. Do not attribute the doubled production to commuting: recorded commutes remained zero.

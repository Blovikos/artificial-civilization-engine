# Measured genuine early local harvest and manager physiology — 30 days

**Completed on 17 November 2026:** [16-world genuine study, GitHub Actions #43989906200](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43989906200), `early-harvest-anonymous-summary`; code commit `58b30af3`. [Full Python 3.11 / 3.12 Actions #43989906050](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43989906050): **585 tests passed on each version**. No synthetic funded wages, edible inventory, harvest receipts or forced resident choices.

## Exact intervention

For seeds 77 and 88, initial fatigue false/true, and voluntary postwork customer turns sorted/worker-first, match two worlds that differ **only** in the manager's personally perceived desired locally owned production input reserve:

- **Reactive:** 1 recipe batch = 2 units of owned local grain or ore.
- **Anticipatory:** 12 recipe batches = 24 units of locally owned grain or ore.

Each of the 16 actual worlds ran 30 virtual days. Finite public pantry is empty; local input deposits each start with two units and replenish one per day up to six; all personal and company transactions and worker sleep/needs use existing authorities. Manager must satisfy private energy, hunger, initiative, locality and source-stock checks. Only real settled extraction counts. Both source-receipt totals and daily decision-audit proposed units reconcile with committed extraction.

## Outcome per 30-day world

| Starting condition | Buyer opportunity sequence | Seed | Harvested, reactive → anticipatory | Completed shifts, reactive → anticipatory | Paid food, reactive → anticipatory | Severe-hunger person-days, reactive → anticipatory | Last productive day |
| --- | --- | --- | ---: | ---: | ---: | ---: | --- |
| Rested | Sorted | 77 | 0 → **11** | 11 → 11 | 10 → 10 | 164 → 164 | 5 → 5 |
| Rested | Sorted | 88 | 0 → **19** | 11 → 11 | 10 → 10 | 164 → 164 | 5 → 5 |
| Rested | Workers-first | 77 | 0 → **6** | 21 → **22** | 20 → **21** | 154 → **153** | 10 → **11** |
| Rested | Workers-first | 88 | 0 → **9** | 21 → **23** | 20 → **22** | 154 → **152** | 10 → **11** |
| Fatigued | Sorted | 77 / 88 | 0 → 0 | 6 → 6 | 5 → 5 | 169 → 169 | 5 → 5 |
| Fatigued | Workers-first | 77 / 88 | 0 → 0 | 11 → 11 | 10 → 10 | 164 → 164 | 10 → 10 |

Paid food means both actual purchases and meals here; these totals match within each arm. Both initial-fatigue seeds matched aggregate outcomes; **the rested seeds did not** once actual harvest opportunities became executable.

## Causal interpretation

The old source of zero harvest is demonstrably not a disconnected or broken `RenewableResourceEngine.harvest`: its domain and source receipts are functional. The reactive manager targets two input units while initially owning twenty. By the time the food firm meaningfully reduces its initial stock, the manager frequently cannot perform extraction because of starvation. Moving the *target* to 24 yields real harvest at actual local renewable deposits if the manager is physiologically ready and willing. Seed 77 also has **30 co-observed low-initiative manager-day blockers**, while seed 88 has none in the rested sorted sample; after activating the choice, the random seed makes a measurable difference.

All initially **fatigued** arms harvested zero even under the larger target. The manager's energy or hunger gates prevent a positive proposal. This is a substantive negative finding: a target alone cannot restore health or grant workers and managers additional edible flour. In rested sorted arms, extra input does not produce a single extra shift because food purchasing remains ordered against workers. With worker-first buying, the larger reserve yields only **one or two additional shifts** and postpones the last work/purchase day from 10 to 11. The final ten days still have zero work and zero meals in all sixteen worlds.

A basic upper bound demonstrates why market timing and harvest reserves cannot sustain this fixture alone. Each of two flour mills begins with **20 grain**. Each corresponding local source begins with **2 grain**, and adds at most **30 more** over the observed 30 days (one per day, with finite capacity). Thus even under perfect ongoing harvesting each mill has at most **52 total grain units** or **26 flour units** at the current 2:1 conversion. Together the two mills can offer no more than **52 portions** over the 30 days, far short of even one daily meal for the two milling workers and two managers (120 person-days), and further residents also exist. This is an *optimistic* bound, not a guarantee: voluntary work and harvest, manager nutrition, trade location, and transaction conditions lower realized supply.

## About the apparently nonfunctioning sales-window flags

`prework_flour_listing`, `keep_afternoon_flour_listing`, and `afternoon_fresh_flour_only` are wired to separate actual decision/idempotency/production-provenance paths. Existing integration tests explicitly show prework manager proposals and sales, a second postwork manager decision with distinct key, and fresh-only listings sourced solely from committed production. The previous factorial's identical welfare totals across several configurations therefore indicate **no marginal sale was executed** in those matched situations, not that these configuration flags were ignored. See `tests/test_prework_paid_food.py`, particularly the three named early-listing, two-window and fresh-only tests.

## Recommended next integrated stage

The next experiment should address **real manager food access and the role of the physical care clock**, then develop livelihood-sufficient local production and replenishment (not just change buyer order or give free grain). Keep the manager's private consent, work attendance, real payment, input conservation and explicit agricultural labor/time accounting. True concurrent rest remains a separate opt-in branch and cannot be assumed to fix all scarcity. Do not mark the overall 30-day hunger problem solved on the strength of early positive harvest receipts.

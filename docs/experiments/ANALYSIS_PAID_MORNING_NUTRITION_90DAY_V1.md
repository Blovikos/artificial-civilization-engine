# Market-funded next-day nutrition before work — controlled 90-day comparison

The new policy is validated by [GitHub Actions #43138533215](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43138533215), successful for Python 3.11 and Python 3.12. Both versions report identical outcomes. The controls and treatments run 90 virtual days with 12 characters, three enterprises, individual wages, genuine local purchased-food provenance, actor-private food preferences, voluntary sleep, independently accepted replacements after a day-10 departure, independently chosen production, finite ecology, and no **public** pantry endowment. Both compare an identical seed and ecological regeneration rate; only private paid-food consumption scheduling changes.

| Ecology | Food consumption policy | Initial public meals | Real production orders | Paid purchases | Individual sleep actions | Worker exits | Local hires | Money conserved |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Seed 77, scarcity (regeneration 1/day) | Immediately after buying | 0 | 3 | 2 | 252 | 1 | 1 | yes |
| Seed 77, scarcity (regeneration 1/day) | Retain purchased flour for pre-shift meal | 0 | 6 | 5 | 252 | 1 | 1 | yes |
| Seed 88, drought (regeneration 0/day) | Immediately after buying | 0 | 3 | 2 | 252 | 1 | 1 | yes |
| Seed 88, drought (regeneration 0/day) | Retain purchased flour for pre-shift meal | 0 | 6 | 5 | 252 | 1 | 1 | yes |

## Causal interpretation

The agent's **existing** owned, purchased, provenance-verified flour is kept overnight rather than consumed after a purchase; a new independently selected morning meal is debited by the preexisting transactional `HouseholdDemandMarket.consume_owned_flour`. Importantly, the experiment applies the daily hunger checkpoint before that pre-shift meal. This produces an observed doubling of paid production and more than doubling of paid purchases in both tested scenarios, without inserting public food or money. It demonstrates a *timing-sensitive* food-to-work feedback in the current economic model, not an engineered guaranteed production outcome. Earned wages and actual local offers remain prerequisites, and hunger or exhaustion may still prevent voluntary labor. The total paid rest count did not increase, so the improvement should not be attributed to more sleep.

## Honest limits

The world still begins with scenario-endowed enterprise capital and ecological inputs; zero **public** food is not zero economic endowment. Consumption of paid flour uses a validated transactional inventory/event mechanism but, unlike consumption of world-object public food, does not advance the simulation clock or account for meal duration. The policy still does not let a character eat *then* voluntarily rest again after the morning private meal: regular individual sleep decisions occur before the daily hunger update. There is no proof of economic stability beyond 90 days, nutrition for all residents, generally autonomous economic planning or self-financing long-term households. The next technical stage should integrate paid resource-stack eating as an authoritative duration-bearing world action, then evaluate private actor-level food/rest scheduling and circulation without extra minting.

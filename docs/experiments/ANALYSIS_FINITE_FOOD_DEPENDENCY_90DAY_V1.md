# Dependence of workforce recovery on finite public food — 90-day controlled trial

## Experimental setup

[GitHub Actions #43134385837](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43134385837) tests PR #38 on Python 3.11/3.12. The seed 77 scarcity and seed 88 drought worlds share 12 residents, three employers, real wages and company balances, a genuine worker departure on day 10, separate local voluntary recruitment, actor-private sequential food/rest, ecological input regeneration fixed to 1/day or 0/day, and physically audited public resources. The only initial-treatment parameter is public food per village: **zero** or **24** at each of three villages (72 total). Public meals cannot regenerate or be invented during simulation. Personal paid-food purchases remain legally transacted through the standard marketplace.

| Ecology and seed | Public meals initially | Completed orders | Paid purchases | Physical sleep actions | Public meals eaten | Real departures | Real rehires | Cash conserved |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Scarcity, seed 77 | 0 | 3 | 2 | 252 | 0 | 1 | 1 | yes |
| Scarcity, seed 77 | 72 | 17 | 11 | 410 | 72 | 1 | 1 | yes |
| Drought, seed 88 | 0 | 3 | 2 | 252 | 0 | 1 | 1 | yes |
| Drought, seed 88 | 72 | 20 | 14 | 410 | 72 | 1 | 1 | yes |

These figures are confirmed in the completed Python 3.12 matrix; Python 3.11 and final main CI are separate release gates. Unit tests also cover exact zero and small nine-meal endowments, nonnegative food stocks, money/material audit, and typed invalid scenario arguments.

## Interpretation and next research step

In this model, giving workers the *opportunity* to eat and then sleep substantially improves voluntary productive activity, but that recovery is **subsidy-dependent**: remove the finite original pantry and the previous gains disappear, despite the labor contract, local hiring and earned-income mechanisms remaining functional. The design must next close the paid-food / actor-private bodily-care loop: enable actors to obtain their own locally produced and legitimately purchased food in time to recover before work, without relying on free meals, giving food or cash for free, bypassing real action duration, or forcing providers to act. Investigate incentives and food access using paired 0-endowment controls and actor-visible market offers. These simulations do not establish clinical physiology or perpetual sustainability.

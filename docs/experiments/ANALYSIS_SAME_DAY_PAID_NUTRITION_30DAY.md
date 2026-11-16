# Matched same-day paid nutrition and work readiness: 16 thirty-day worlds

**Observed on 2026-11-17.** [Completed offline GitHub Actions run 43975133771](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43975133771), with sixteen real 30-day SQLite worlds and an anonymous summary artifact. [Specification](../specifications/SAME_DAY_PAID_NUTRITION_V1.md).

## Protocol and causal limitations

For seeds **77** and **88**, a 12-person, 3-firm local economy started in either an initially **fatigued** or **rested** bodily condition. Two *within-schedule* matched arms differed only by whether an independently offered, real time-bearing afternoon paid-food action was available after actual local shopping. The first schedule (`prework_first`) retained the earlier prework market and only freshly produced flour was eligible for afternoon re-listing. The second (`afternoon_first`) left buying until the afternoon and permitted ordinary existing flour stock to be listed then. Each schedule thus had eight worlds; total **16**. Comparing the two schedules to each other would change multiple variables and is not an isolated treatment estimate.

All worlds preserved the same initial company stock, household liquidity and zero public food within each pair; money was conserved, company treasury bridges reconciled, and the existing finite material conservation assertions remained active. No food, cash or worker readiness was granted by the experimental option. An afternoon food action still required verified personally purchased flour, adequate hunger, voluntary approval, and a successful authoritative one-meal-per-person/day settlement that advances everybody's world time.

## Observed outcomes

The numbers are **per individual 30-day world**, not sums across two seeds. Seeds 77 and 88 reproduced the same listed aggregate values.

| Market schedule | Initial condition | Meal option | Paid meals in 30 days | Afternoon paid meals | Completed work | Severe-hunger person-days |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| Prework-first | Fatigued | Following morning only | 17 | 0 | 5 | 163 |
| Prework-first | Fatigued | Additional same-day choice | 17 | 0 | 5 | 163 |
| Prework-first | Rested | Following morning only | 22 | 0 | 11 | 158 |
| Prework-first | Rested | Additional same-day choice | 22 | 0 | 11 | 158 |
| Afternoon-first | Fatigued | Following morning only | 19 | 0 | 8 | 155 |
| Afternoon-first | Fatigued | Additional same-day choice | 13 | 13 | 2 | 167 |
| Afternoon-first | Rested | Following morning only | 26 | 0 | 15 | 148 |
| Afternoon-first | Rested | Additional same-day choice | 14 | 14 | 3 | 166 |

**Prework-first:** the option was legal but unused. There was no measured improvement in paid meals, work or severe hunger, so it cannot be described as an effective intervention under this fixture.

**Afternoon-first:** the option genuinely activated: all 13 or 14 paid meals in the option arm were same-day afternoon actions. However, compared with its matched next-morning baseline, it **reduced** real completed shifts and consumed paid meals and **increased** severe-hunger person-days. For initially fatigued residents the differences were −6 shifts, −6 paid meals and +12 severe-hunger person-days. For initially rested residents: −12 shifts, −12 meals and +18 severe-hunger person-days. These are negative experimental findings, not implementation failures. Neither schedule had any work or paid meals in its final ten virtual days.

## Interpretation

A second available meal window is not equivalent to more food or preserved worker readiness. In the serialized world, moving meals forward changes *when* personal hunger is reduced, *when* the same day's food allowance is spent and the elapsed world time experienced by other inhabitants. These mechanisms are entangled; the matched intervention tests the **whole optional real meal opportunity**, but its measurements do not isolate elapsed-time congestion from food timing or market depletion. The shared-clock design is an acknowledged model limitation, not grounds for quietly making consumption zero-time.

The next stage should measure the time and nutritional effects of **all consecutive actor-specific care choices** before critical worker gates. Evaluate whether an explicitly causal time-scheduling change could make rest and paid food compatible with labor without violating physical time, consent, stock and cash conservation. Do not hard-code productive shifts or interpret repeated aggregate seed values as statistically independent evidence. The new phase-resolved local opportunity audit remains observer-only and must not leak private knowledge to residents or manager providers.

## Reproduce

```bash
python -m app.experiments.same_day_nutrition_study \
  --output same-day-nutrition --days 30
```

The command creates sixteen separate authoritative worlds and one `summary.json`. The CI artifact contains only the anonymous summary, not the SQLite databases with resident-specific state.

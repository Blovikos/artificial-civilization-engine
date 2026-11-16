# Harvest readiness, recovery ordering, and recipe buffers — paired 30-day study

**Reviewed 2026-11-17.** [Merged implementation PR #84](https://github.com/Blovikos/artificial-civilization-engine/pull/84) · [Completed Actions study 43963592022](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43963592022) · [Raw trial JSON and logs (14-day retention)](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43963592022/artifacts/14274359234).

## Method and limits

The experiment compared three deterministic offline policies for **30 virtual days**, at seeds **77 and 88**, under both deliberately fatigued and initially rested conditions. Each arm used a 12-person/3-firm community, the same locally funded and stocked start within its matched group, genuine limited-resource harvesting, production, wages, purchases and time-bearing sleep. The three policies were: `sorted` (original voluntary care ordering, one recipe input batch as local target); `workers_first` (worker care opportunities first, managers later, still sequential authoritative actions); and `buffered_local_supply` (ordinary care ordering, two known recipe input batches as own-firm stock target, with all physical source constraints unchanged). This comprises **12 independent world outputs** but two seeds exhibited identical *aggregate* economic results, so do not interpret them as statistically independent evidence of general effects.

Each actor-local harvest opportunity was classified from the actual manager's observable source, own-firm local stock, physiological condition and initiative at the moment of decision. The primary reason is a descriptive partition, **not** proof of a unique causal bottleneck. The report also counts co-occurring conditions. Raw actor observations are retained only in the world store and never given to other providers.

## Matched outcomes

Numbers below are for a **single 30-day world**; both seeds reproduced these aggregate outcomes.

| Initial state | Policy | Real harvest | Completed work | Paid purchases / paid meals | Severe-hunger person-days | Real sleep actions |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Fatigued | Sorted baseline | 0 | 5 | 17 / 17 | 163 | 180 |
| Fatigued | Workers first | 0 | 0 | 12 / 12 | 168 | 180 |
| Fatigued | Two-batch local target | 0 | 5 | 17 / 17 | 163 | 180 |
| Initially rested | Sorted baseline | 0 | 11 | 22 / 22 | 158 | 0 |
| Initially rested | Workers first | 0 | 11 | 22 / 22 | 158 | 0 |
| Initially rested | Two-batch local target | 0 | 11 | 22 / 22 | 158 | 0 |

No arm harvested additional natural resources, and **all arms recorded zero harvesting, completed work and paid meals in the last ten virtual days**. The rested initial condition produced more work and meals than the fatigued start, but those two initial conditions are not a paired randomized treatment of individual psychology.

For **all 90 local manager opportunities per 30-day arm**, the firm's already owned raw-material stock reached the applicable target (including the two-batch target). This is the descriptive primary reason for not proposing more harvest; raising the target to two recipe batches changed neither extraction nor later livelihood outcomes.

Among the fatigued sorted-baseline opportunities, low energy co-occurred 54 times and severe hunger 78 times; after scheduling workers' care first, low energy co-occurred only 7 times, while severe hunger co-occurred 81 times. Seed 77 also recorded low initiative in 30 of 90 opportunities; seed 88 did not, despite matching economic aggregates. Thus manager fatigue was **not** the only observable barrier. Lower measured manager fatigue did not translate into more harvest or wages.

Changing care order in fatigued worlds reduced completed work from 5 to 0, paid meals from 17 to 12 and increased severe-hunger person-days from 163 to 168. Both care variants still committed 180 real sleep actions; their timing mattered within the serialized world. In initially rested worlds, the order had no measurable economic effect because no sleep was chosen.

## Causal interpretation and recommendations

These measured null and negative results contradict the hypothesis that simply ordering workers' sleep earlier, or holding a two-batch buffer instead of a one-batch buffer, would restore livelihood activity **in this fixture**. They do not show that resource buffering or scheduling can never help other worlds. The owned-input stock already met both targets, so the source shortage/harvest heuristic was not the immediate binding reason for this world's late-period production and food collapse.

The next useful stage is to audit **executable production, attendance, staffing and food retail opportunities** over virtual time: distinguish available recipe inputs, an available and physically capable worker, authorized and cash-funded payroll, finished output, and reachable local affordable offers. Study a matched intervention only after demonstrating where the continuing work–wage–food loop actually breaks. Keep historical per-actor decisions private, preserve real world time and cash/physical conservation, and do not force productive activity.

All runs passed their conservation and firm cash-bridge assertions. [Full Python 3.11/3.12 test run](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43963591841) also succeeded with **565 tests on each version**, including the bounded new harvest-feasibility and replay regressions. This is a study of the specified world setup, not a proof of full ACE ecological or economic sustainability.

## Reproduction

```bash
for seed in 77 88; do
  python -m app.experiments.harvest_recovery_order_study \
    --seed "$seed" --days 30 --output "results/${seed}-fatigued"
  python -m app.experiments.harvest_recovery_order_study \
    --seed "$seed" --days 30 --rested-initially \
    --output "results/${seed}-rested"
done
```

The output contains matched aggregate comparisons and separate authoritative SQLite worlds and detailed `renewable-report.json` files. Observer reports must not become an actor's private perception.

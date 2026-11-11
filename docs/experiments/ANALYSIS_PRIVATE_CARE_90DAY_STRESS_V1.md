# Voluntary local eating and sleep: paired 90-day crisis experiment v1

## Verified evidence
PR [#34](https://github.com/Blovikos/artificial-civilization-engine/pull/34), squash merge `0490d6c65f6bf6af839261a720ae4e15423f77d1`. GitHub Actions [43122917204](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43122917204) finished **successfully on Python 3.11 and 3.12**. Both runners produced the same reported aggregate values. Daily source and monetary/physical conservation checks, existing legacy experiments, and four additional matched 90-day scenarios completed. Their JSON records are uploaded with each matrix job's `civilization-smoke-py3.11` or `civilization-smoke-py3.12` artifact.

Conditions: twelve residents, three enterprises, one known workplace/source per enterprise, individually chosen work/harvesting and purchased-food decisions, employer shift discipline enabled. Stress begins with the **same explicit 0.15 energy** for the six worker/manager participants. Each town starts with exactly **24 unowned public food units** (72 total world initial endowment), with no replenishment or extra monetary funding. Worker/manager care is the only factor switched on and off within a seed. The initial village endowment is a controlled intervention resource, **not** a proof of endogenous production.

| Scenario | Resident self-care | Paid production jobs | Real retail orders | Accepted sleep actions | Public food consumed | Source extraction skips | Money conservation |
|---|---|---:|---:|---:|---:|---:|---|
| Seed 77, scarce regeneration 1/day | disabled | 0 | 0 | 0 | 0 | 270 | yes |
| Seed 77, scarce regeneration 1/day | enabled | 3 | 2 | 178 | 72 | 270 | yes |
| Seed 88, drought regeneration 0/day | disabled | 0 | 0 | 0 | 0 | 270 | yes |
| Seed 88, drought regeneration 0/day | enabled | 3 | 2 | 178 | 72 | 270 | yes |

These are raw CI experiment metrics rather than predicted values. The read-only source audits and daily double-entry and commodity conservation checks passed; explicit public-provision accounting also checked each accepted `eat` against a matching reduction in finite world stock. Meal consumption never created a private retail purchase, and sleep never directly minted energy: it used the ordinary time-consuming `SimulationEngine.step` physiological effect. Physical actor steps' elapsed time was excluded from the separate daily hunger checkpoint to avoid double counting.

## Interpretation and negative results
The care policy makes a measurable difference under initial exhaustion: some characters voluntarily eat/rest and three genuine jobs and two paid purchases become possible where no work or trade happened in the matched controls. **It is still a near-total economic failure** across the full 90 days. All 72 public meals were consumed in the care runs, with no renewal. All 270 potential local extraction opportunities per trial were skipped, so ecological differences did not meaningfully change production; fixed manager initiative, available local roles, treasury and unaddressed bodily needs remain potential bottlenecks. No warnings/dismissals were recorded in these runs because most absences had protected reasons or work availability constraints.

This is evidence of a bounded, causally consistent *individual* physical choice mechanism, not a self-sustaining economy, higher social welfare, autonomous job discovery or guaranteed rehabilitation. Interpreting the 3 vs 0 jobs as a general effectiveness estimate would be unjustified: two deterministic seeds under very specific conditions are not randomized counterfactual research across policy families.

## Next engineering dependency
- Give enterprise managers a legitimate personal income and self-care path, without redirecting company funds privately or making hypothetical profits spendable.
- Integrate local public re-opened job notices and worker applications from actor decisions into crisis trial cohorts, not an omniscient scenario rehiring all by fiat.
- Generalize time and physiology accumulation across mixed work, rest, travel, social and food actions, eventually with overlapping concurrent activities.
- Expand several seeds, household roles and longer-term ecological/psychological dynamics; measure actual production recovery, retained funds, consumption and welfare.
- Keep GUI observational and replayable, with private actor knowledge boundaries; the engine and events should not depend on GUI or LLM providers.

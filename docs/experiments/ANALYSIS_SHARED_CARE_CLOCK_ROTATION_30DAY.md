# Real shared-clock care exposure and rotated voluntary order — measured result

**Protocol:** [GitHub Actions run 43979492940](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43979492940), successful (16 separate 30-day worlds). [Full dual-Python CI run 43979492833](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43979492833), **579 tests passed on Python 3.11 and 579 on Python 3.12**.

## Controlled comparison

Each 12-resident, 3-firm world retains the same money, locally owned inventory, ecology, private decision providers, authoritative actions, food and rest duration. One paired arm invites each worker/manager to voluntary care in a fixed order, and the other *rotates the invitation order each day* without changing consent or advancing time differently by decree. Seeds 77 and 88; initially fatigued and rested starts; next-morning paid meals versus optional same-day afternoon meals. Results below are **per-world**, repeated for both seeds, not totals across two supposedly independent successes.

| Starting condition | Paid meal opportunity | Fixed order: work / meals / severe hunger | Rotating order: work / meals / severe hunger | Total rotating real care time |
| --- | --- | --- | --- | ---: |
| Fatigued | Next morning | 8 / 19 / 155 | **3 / 14 / 160** | 1,321,200 s |
| Fatigued | Extra same-day choice | 2 / 13 / 167 | 2 / 13 / 167 | 1,319,400 s |
| Rested | Next morning | 15 / 26 / 148 | 15 / 26 / 148 | 46,800 s |
| Rested | Extra same-day choice | 3 / 14 / 166 | 3 / 14 / 166 | 25,200 s |

Here *work* counts completed shifts, *meals* personally bought-and-eaten flour, and *severe hunger* person-days over 30 days.

## Interpretation

The matched rotated invitation order did **not** improve the livelihood cycle. It worsened work and nutrition in the fatigued next-morning group by 5 shifts and 5 paid meals and raised severe hunger by 5 person-days. Other pairs were unchanged. The substantial observed time during fatigued care intervals — up to 1,321,200 seconds (367 hours) across 30 virtual days — demonstrates why a model where every private rest action advances *everyone's* physiology sequentially can have significant interference, but this aggregate does not itself prove that serialized care is the *sole* reason for economic collapse.

Actor-specific bodily snapshots are never published, and only authoritative settled action intervals contribute. Rotated care does not fix scheduling in this fixture. Next stage: isolate **genuinely concurrent independent sleep** with a single global interval and one atomic SQLite commit; never shorten individual sleep duration, mint health/food/cash, bypass voluntary choice or reuse old action IDs for different effects. Concurrency must be a separate opt-in experimental path with replay/rollback and conflict checks.

The reproducible command is `python -m app.experiments.care_clock_order_study --output care-clock-results --days 30`.

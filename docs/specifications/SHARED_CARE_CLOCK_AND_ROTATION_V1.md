# Causal shared-clock care exposure and daily rotating opportunities v1

## Motivation and scope

The [16-world same-day paid nutrition study](../experiments/ANALYSIS_SAME_DAY_PAID_NUTRITION_30DAY.md)
found that adding time-bearing food choice was not sufficient to restore work.
Under afternoon-first purchases, it reduced real meals and completed shifts in
that fixture. ACE's current engine serializes individual sleep/eating actions:
each consumes a real interval of **shared** time, and all inhabitants' bodily
needs advance within the same authoritative atomic SimulationEngine step.

Before adding true overlapping independent activity, this stage measures the
actual exposure and tests a legal scheduling policy **without skipping a
single second**. It does not claim simultaneous sleeping.

## Observer-only action interval attribution

With `care_clock_audit=True`, an anonymous per-day observer captures the
three workers' immediate physiological condition *before* and *after* each
actual time-consuming care action. The authoritative action always commits
first; only then can the observer compare worker readiness. It counts:

- Actual elapsed world seconds and worker-person seconds by recovery, morning
  paid food, afternoon paid food and independently chosen post-meal recovery.
- Time spent in other residents' actions versus the worker's own action.
- Crossing from work-ready (energy at least 0.2, hunger at most 0.9) to
  not-ready and back, distinguishing one's own action from another's.
- Worker readiness at start of care, after the voluntary recovery sequence,
  and immediately before the genuine work stage.

Snapshots of individuals are temporary and **never persisted** in observer
reports, included in any resident or company provider context, or used to
change a decision. The observer counts an accepted or rejected committed
step once per action ID, and assigns the step's real elapsed time to every
worker. It cannot grant food, speed up rest, recover energy or change payroll.

The observer covers instrumented individual care actions, not the independent
daily needs checkpoint, regular work action time or every possible
scenario-dependent action. Descriptive temporal crossing during another's
interval is not a proof that this interval was the sole cause of decline.

## Actual causal scheduling intervention

`recovery_order="rotating"` rotates the deterministic **opportunity order**
by one participant per virtual day. Over a six-day cycle each participating
worker or manager is offered care first exactly once. Each individual still
chooses from their private bodily context, and accepted actions run serially
through the same `SimulationEngine.step`. The unchanged `sorted` control
and the older `workers-first` choice remain available. No care is
simultaneous; moving a turn cannot manufacture more available world time.

## Matched 30-day protocol

```bash
python -m app.experiments.care_clock_order_study \
  --output care-clock-results --days 30
```

The study tests sorted versus daily rotating opportunities under both
following-morning and additional same-day **voluntary** paid eating, using
seeds 77 and 88 and fatigued/rested starts: 16 actual 12-resident/3-firm
worlds. Each matched comparison changes only recovery ordering.
All worlds preserve finite ecology, local owned stock, no free public food,
independent decisions, real action duration, real wages, inventory
reservations and company treasury cash. Full per-world SQLite data stays
private; the Actions workflow archives anonymous aggregate JSON only.

The study must compare real completed work, purchased and consumed food,
severe hunger, late-period outcomes, elapsed care intervals and co-occurring
physiological threshold crossings; a negative outcome is valid. Any future
true simultaneous rest/food requires an explicit transactional multi-actor
action model, one global interval, separately validated bodies, correct
commit/replay and conflicts. This stage does **not** simulate it by dividing
duration or granting synthetic recovery.

## Verification

Test individual interval accounting, deterministic rotation and idempotent
observer records; then run a real bounded world to reconcile duration,
worker-person exposure, stock/cash and committed care. Run full Python 3.11
and 3.12 GitHub Actions and the reproducible long-run study before merge.

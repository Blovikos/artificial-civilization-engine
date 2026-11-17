# Atomic overlap of independently chosen sleep v1

## Scope

The [verified serial-clock study](../experiments/ANALYSIS_SHARED_CARE_CLOCK_ROTATION_30DAY.md)
found that rearranging invitations for voluntary care did not rescue paid work
and could worsen food access under identical starting conditions. This next
stage implements **true simultaneous independent sleep** as a narrow opt-in,
not a general parallel engine and not a zero-time action.

Each invited resident makes a separate sleep/no-action decision using only
their personally visible local public food, hunger, energy and health at the
*same already committed pre-sleep world time*. If any actor chooses a public
meal, the batch is rejected without mutating anything; this version's study
has zero public provisions. No global observer information is offered to
providers, and residents are never forced to sleep.

## Domain and transactional authority

For every sleep request, the existing `ActionExecutor.execute` validates
the actual sleep duration, energy restoration and legal action. All accepted
sleeps must have identical duration; every awake bystander experiences the
same interval. A new SQLite batch commit checks the starting world and
**all persisted resident snapshots** against the views used for choice,
then atomically commits:

- One world-clock advance of the full sleep duration, one simulation tick.
- One ordinary `BiologicalEngine` time advance and physical adaptation and
  development of **every** persisted resident.
- The ordinary sleep recovery effect only for personally consenting sleepers,
  after their elapsed physiological needs; no energy for decliners.
- Per-sleeper accepted action results, action events and actor-owned experienced
  memories, plus all physiological events and per-resident daily care markers.
- A durable batch identity with the exact invited/sleeping roster.

No session can commit only some sleepers. Any stale read, already committed
individual sleep, invalid proposal, or SQL failure aborts without changing
world time, snapshots, action results, memory or decisions. A crash after
successful commit is replayed against the durable batch record. Existing
individual sleep action IDs are reused to prohibit the same sleep via the
serial scheduler as well as the batch path.

Only independently chosen sleep is overlapped. Market offers, purchases,
food consumption, jobs, payroll, transport and other state-contending actions
retain their normal serial authorities. The observer reports one elapsed
interval for the whole batch rather than multiplying seconds by sleeper
count, while still counting every actual voluntary action.

## Reproducible matched study

```bash
python -m app.experiments.overlapping_sleep_study \
  --output overlapping-sleep-results --days 30
```

This opt-in `overlapping_sleep=True` experiment compares with unchanged
serial care in sixteen real 12-resident/3-firm worlds (seeds 77/88,
initially fatigued/rested, next-morning/optional same-day food). Within
each pair, only sleep overlap differs. All physical stock, money,
personal paid-food provenance, time-bearing meals, and work decisions remain
authoritative. The 30-day observer compares completed real shifts,
personally paid and eaten food, severe-hunger person-days, late-period
productivity, and actual global care-clock seconds. Repeated seed aggregates
are not independent evidence of population-scale success.

## Verification and limitations

Tests must demonstrate one eight-hour world interval for two independently
consenting sleepers, correct bystander hunger/energy/aging, exact replay,
conflicts with existing serial sleep, rollback even on the second action
result insert, and integration stock and cash conservation. Full GitHub
Actions Python 3.11/3.12 and the matched long-run study must succeed before
merging. This does **not** yet support two different sleep durations,
mid-sleep interruptions, conflict-prone simultaneous actions, individual
travel while sleeping, or true agent realtime multithreading. A strict
single shared interval is used for physically independent same-start sleep.

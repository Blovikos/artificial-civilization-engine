# Biological Age Progression v0

## Scope

This package introduces a deterministic biological-time foundation:

- age is represented in fractional virtual days;
- age advances by the actual elapsed duration of a committed simulation action;
- all inhabitants supplied to the world scheduler age over the same elapsed world time;
- life stages are derived from configurable age thresholds;
- stage transitions are recorded in the world event history;
- body snapshots and transition events are committed atomically with the simulation step.

## Age representation

`BodyState.age_days` is a non-negative floating-point number. One simulated day is 86,400 simulation seconds. Fractional days prevent short actions from being lost through integer rounding.

Age does not depend on the host computer's wall clock.

## Default life-stage thresholds

The baseline categories use these minimum ages:

| Stage | Minimum age (days) |
|---|---:|
| newborn | 0 |
| infant | 30 |
| toddler | 365 |
| child | 1,095 |
| adolescent | 4,745 |
| adult | 6,570 |
| middle_adult | 14,600 |
| older_adult | 23,725 |
| elder | 29,200 |

These are configurable engineering defaults for testing progression. They are not claims about universal human developmental boundaries.

## World configuration

A world may override the defaults through:

```python
world.properties["life_stage_thresholds_days"] = {
    "newborn": 0,
    "child": 3 * 365,
    "adult": 18 * 365,
    "elder": 80 * 365,
}
```

The configuration must be a non-empty mapping of non-empty stage names to finite, non-negative numeric ages. The earliest threshold must be zero and threshold ages must be distinct. Stages are ordered by threshold age, not dictionary insertion order.

## Transition semantics

- A character whose `life_stage` is unset is first assigned the stage matching its pre-update age. If that same update crosses a threshold, the resulting transition is still emitted.
- When an established stage changes after age advancement, a `biology.life_stage_changed` event is emitted at the step completion time.
- The event identifies the character, previous and new stages, resulting age, and elapsed duration.
- A stage change for a non-acting inhabitant is recorded in the same transaction as the acting inhabitant's step.
- If persistence fails, neither the age/stage updates nor their events are published to the caller's live objects.

## Explicit limits

This is a coarse age/stage clock, not a complete biological model. It does not implement:

- prenatal development, conception, pregnancy, or birth;
- sex, genetics, inheritance, or biological variation;
- growth curves, puberty physiology, or individual developmental differences;
- disease, injury progression, frailty, fertility, or mortality;
- automatic changes to cognition, personality, capabilities, or social status.

Those mechanisms must be introduced as separately validated models. A life-stage label does not itself grant or remove abilities.

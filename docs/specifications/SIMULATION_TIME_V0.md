# Simulation Time v0

## Clock semantics

- The world owns its simulation clock through `simulation_time`.
- `simulation_tick` is a monotonically increasing count of committed simulation steps.
- One successful `SimulationEngine.step()` advances the world by exactly `tick_duration_seconds`; the default is 60 seconds.
- Simulation time is virtual and deterministic. It does not advance merely because wall-clock time passes or the process is paused.
- A failed step does not advance the caller's live world clock.
- All observations, events and memories produced during a step are timestamped at the step's start time. The action result is completed at the end time.
- The world snapshot persisted by a successful step contains the new time and tick.

## Why one minute?

It is a deliberately simple initial unit. It gives the engine a consistent ordering and makes tests reproducible without claiming that every future action should take one minute. Later, actions can declare durations and the scheduler can process intervening world events.

## Current limitations

- All actions currently consume one tick, including `wait`.
- There is no autonomous scheduler, sleep cycle, work schedule or background process yet.
- Character age and biological processes do not advance from this clock yet.
- The clock currently uses an aware UTC datetime as its absolute anchor. Local calendars and time zones belong in a later calendar layer.
- This is a simulation clock, not real-time synchronization.

## Verification

Tests cover one-tick advancement, wait advancement, timestamps within a step, persistence of the advanced clock, and rollback after a failed database commit.

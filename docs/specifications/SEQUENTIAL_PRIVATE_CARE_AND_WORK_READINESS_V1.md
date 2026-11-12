# Sequential private food/rest recovery and work readiness v1

## Motivation

Previously an actor's daily care policy could choose only one action: when both hungry and fatigued, eating precluded voluntary sleep on that day. In a finite-food crisis this serialized one-action opportunity may delay physical recovery and productive readiness even when rest would be chosen after eating.

## Mechanism

Optional `--sequential-care` (requires `--individual-recovery`) retains the first individual decision of real local public eating or sleep. Only when the first **actually accepted** action is eating does it ask the same provider for a new actor-private decision based on refreshed body state, without any remote food or other agents' cognitive data. The second action can be `sleep` or `no_action` (a second meal is not permitted), and sleep must execute as a normal `SimulationEngine.step` with its own deterministic action ID and real world-duration, affecting others' clocks and needs. No food, currency, productive output or energy is granted directly by the scheduler.

The first-care decision ledger and additional post-meal checkpoint are persistent; even if the observer checkpoint vanishes after a committed action, `action_results` prevents duplicate physical rest. Existing one-action care mode is unchanged. Follow-up actions may only happen with a recorded first accepted meal, never after private/nonlocal/failed food proposals.

## Evaluation

Compare with and without sequential care for otherwise matched 90-day scarcity/drought and workforce-shock scenarios, maintaining the same seed, initial exhaustion, finite public food, local procurement, voluntary hiring, paid work and cash/material audits. Measure paid work, actual purchases, post-meal rests and losses of physical work readiness. Do not equate additional sleep with economic recovery unless actual verified paid production increases. This model does not establish medically validated rehabilitation or sustainable food supplies.

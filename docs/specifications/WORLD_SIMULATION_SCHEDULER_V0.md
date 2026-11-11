# World Simulation Scheduler v0

## Semantics

A world tick grants exactly one inhabitant an action opportunity. The dispatcher uses stable character-ID ordering and round-robin rotation, so inhabitants receive fair turns independent of input-list order. A tick is not a simultaneous global frame: the action duration defined by the action executor advances the shared virtual clock.

The acting inhabitant's needs are advanced by SimulationEngine as before. When the world runner supplies the complete inhabitant list, every other inhabitant's physiological needs are advanced by the same elapsed duration. The acting character, other character snapshots, world snapshot, events, memories and action result are committed in one SQLite transaction.

After the action commit, the optional social scheduler is invoked at the resulting world time. Its own per-character cooldowns decide who is eligible.

## Limits

- One action is dispatched per tick; this is a deterministic baseline, not parallel or simultaneous action resolution.
- The next-character cursor is stored per world in SQLite in the same transaction as the action step. A recreated scheduler restores the cursor and continues round-robin order. If the next character is no longer active, dispatch resumes from the first character in stable ID order.
- Social checks occur after the action and its time advancement.
- This does not yet model overlapping actions, duration reservations, interruption, or concurrent resource conflicts.
- Callers must supply the complete active inhabitant list to ensure everyone's needs advance.

# First Vertical Slice

**Status:** Implemented as a deterministic prototype  
**Version:** 0.2

## Purpose

Exercise the first end-to-end mechanics without an external LLM provider:

`world state → perception → memory → decision → validation → action → atomic persistence`

## Current demonstration

The demo creates one world, two connected locations, one object and one inhabitant with an exploration goal. The inhabitant perceives only the current location and its visible exits. A deterministic test policy proposes movement, while the executor validates the proposal against authoritative world state.

## Step persistence

A simulation step is prepared against deep copies of the world and character. The engine then writes the world snapshot, character snapshot, events, personal memories and action result in one SQLite transaction. The live in-memory character is updated only after the transaction commits successfully.

If any database write fails, SQLite rolls back the complete step and the caller's live character remains unchanged.

## Action idempotency

Every completed action has a unique action ID stored in the `action_results` ledger. Replaying a proposal with the same ID returns the original result without repeating the action or duplicating its events and memories. A database uniqueness constraint protects against concurrent duplicate commits.

## Run

After installing the project and development dependencies:

```powershell
python -m app.main
python -m pytest -q --basetemp=.pytest_tmp
```

## Important limitations

- The decision policy is deterministic and deliberately simple.
- A goal is seeded by the demo; the inhabitant does not yet invent goals.
- Perception is location-based, not sensory or attention-based.
- There is no time scheduler, autonomous background life, social interaction or multi-agent behavior yet.
- No LLM is called.
- The prototype demonstrates a mechanics pipeline, not human-level agency or consciousness.
- Existing databases gain the action ledger table when `SQLiteStore.initialize()` runs.

## Next engineering work

- Add explicit simulation tick and time semantics.
- Introduce a decision-policy protocol and deterministic test double.
- Add save/restore continuation tests.
- Add an optional provider-neutral LLM adapter that can only return structured proposals.
- Continue expanding one mechanism at a time, with causal and persistence tests.

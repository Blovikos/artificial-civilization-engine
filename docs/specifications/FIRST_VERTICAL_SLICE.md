# First Vertical Slice

**Status:** Implemented as a deterministic prototype  
**Version:** 0.1

## Purpose

Exercise the first end-to-end mechanics without an external LLM provider:

`world state → perception → memory → decision → validation → action → event history → persistence`

## Current demonstration

The demo creates:
- one world;
- two connected locations (a room and a garden);
- one object in the room;
- one inhabitant with an exploration goal.

The inhabitant can perceive objects in their current location and the exits available from that location. The perception layer does not return the contents or description of destinations the inhabitant has not entered.

A simple deterministic policy proposes movement toward the goal's destination if it is among the visible exits. The executor independently checks that the destination exists and is listed as an exit from the current location. Only then does it update the character's position.

## Event sequence

A successful movement step records:
1. `perception.observation_recorded`
2. `memory.recorded`
3. `action.proposed`
4. `action.executed`

The observation is stored as a world event. The personal memory is stored separately and linked to its originating event. A movement memory is marked as direct experience.

## Persistence

SQLite stores:
- world snapshots;
- character snapshots;
- world event history;
- personal memory entries.

The demo database is written to `data/ace_demo.sqlite3`. Local database files are ignored by Git.

## Run

After installing the project and development dependencies:

```powershell
python -m app.main
python -m pytest -q
```

## Important limitations

- The decision policy is deterministic and deliberately simple.
- A goal is seeded by the demo; the inhabitant does not yet invent goals.
- Perception is location-based, not sensory or attention-based.
- There is no time scheduler, autonomous background life, social interaction, or multi-agent behavior yet.
- No LLM is called.
- The event store and state snapshot are not yet committed as one atomic transaction.
- This prototype demonstrates a mechanics pipeline, not human-level agency or consciousness.

## Next engineering work

Before expanding the world, strengthen the vertical slice:
- ensure action execution and event persistence are transactionally consistent;
- add idempotency and duplicate-action protection;
- add explicit simulation ticks and time progression;
- add save/restore continuation tests;
- replace the hard-coded policy with a decision interface and deterministic test double;
- then add an optional LLM adapter that can only return structured proposals.

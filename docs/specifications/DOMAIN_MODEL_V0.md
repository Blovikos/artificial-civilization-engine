# Domain Model v0

**Status:** Initial implementation contract  
**Version:** 0.1

This document describes the first data contracts. They are deliberately small and are not claims that the full human model has been solved.

## Entities

- **WorldState:** authoritative world identifier, simulation time, locations, and world-level properties.
- **CharacterState:** persistent individual identity and references to body, cognition, beliefs, goals, relationships, and memory identifiers.
- **BodyState:** minimal biological state, initially age, health, energy, and location.
- **CognitiveState:** minimal dynamic cognitive/affective state. This is not a complete psychology.
- **MemoryEntry:** an individual memory with explicit provenance.
- **Belief:** a proposition and confidence, with links to supporting memories.
- **Goal:** an individual objective with status and priority.
- **Relationship:** a directional representation of one character's view of another. Reciprocity is not assumed.
- **WorldEvent:** an immutable record of something that happened in the shared world.
- **ActionProposal:** a candidate action, not an executed action.
- **ActionResult:** the explicit result of validation/execution.

## Epistemic provenance

Memory source values:

| Value | Meaning |
|---|---|
| `experienced` | The character directly experienced the event. |
| `observed` | The character perceived it without necessarily participating. |
| `reported` | Another source communicated the information. |
| `inferred` | The character derived a conclusion. |
| `system_record` | System metadata; not automatically available to the character. |

The global event log and personal memory store are separate. A world event is not automatically a memory for every character.

## Action boundary

An `ActionProposal` records intent. It does not mutate the world. A later action executor must check capability, permission, motivation/context, and current world constraints before applying effects.

## Serialization and compatibility

Models use Pydantic v2 and explicit schema versions for world snapshots. Persisted data formats will evolve; migrations must be introduced before incompatible schema changes are made to existing experiment data.

## Current limitations

- No complete perception model or sensory geometry.
- No cognitive reasoning or personality evolution engine.
- No biological simulation beyond placeholder state.
- No action executor yet.
- No multi-agent scheduler.
- No claim of consciousness or human-equivalent cognition.

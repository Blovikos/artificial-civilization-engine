# Social Motivation v0

## Purpose

Represent a character's self-generated social intentions as persistent, evolving state. This is not a mandatory social-needs meter and does not imply that every character seeks company, friendship, or romance.

## Provider interface

An optional `SocialMotivationProvider` receives a bounded, character-specific context:
- the subject's identity and traits;
- the subject's own goals and directional relationship views;
- the subject's current active social motivations;
- bounded recent personal memories.

It returns:
- proposed active motivations;
- IDs of active motivations to complete;
- IDs of active motivations to abandon.

Each proposal contains a flexible motivation kind, optional target character, description, private reason, and intensity from 0 to 1. Motivation kinds are not a closed list: providers may express intentions not anticipated by the engine.

## Identity and lifecycle

An active motivation is identified by the pair `(kind, target_character_id)`. Reassessment updates the existing record and preserves its ID instead of creating duplicates. A motivation can be explicitly completed or abandoned; terminal records remain in character history. A provider must explicitly end a motivation; omission from one assessment does not silently erase it.

A motivation cannot target its own character. Duplicate proposal keys, unknown terminal IDs, contradictory decisions, and malformed provider output are rejected.

## Persistence and memory

The engine works on a deep copy and returns an updated character, events, and private memories. The caller persists them through `SQLiteStore.commit_social_motivation`, which saves the character snapshot, memories, and events in one transaction. The engine itself does not mutate the live character or perform persistence.

Creation, meaningful update, completion, and abandonment each produce a corresponding event and a private experienced memory. Event payloads contain identifiers and bounded structured values; private reasons are kept in the character's own memory.

## Deliberate non-goals

- No universal social need or mandatory interaction quota.
- No automatic motivation without a configured provider.
- No automatic messaging, movement, or other action.
- No assumption that a motivation is rational, healthy, or achievable.
- No direct changes to affection, trust, or other relationship values.
- No production LLM provider or claim of psychological validity.

This is an extensible intention layer. A later decision/scheduling stage can decide whether a motivation should become an actionable goal and whether the character has a feasible opportunity to act.

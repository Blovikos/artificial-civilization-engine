# Autonomous Social Initiative v0

## Purpose

Connect a character's existing social motivations to the existing dialogue decision and communication pipeline. A motivation can inform an initiative, but it never forces an action.

## Decision context

The dialogue provider now receives the actor's active social motivations alongside that actor's own traits, goals, relationship views, recent memories, and currently available co-located candidates. This allows a replaceable provider to decide whether to initiate contact, reply, or do nothing while considering the actor's own intentions.

A dialogue decision may optionally cite one active `motivation_id`. The engine validates that the motivation belongs to the actor and is active. If it names a target character, the chosen recipient must match that target. The motivation reference is recorded in the resulting social interaction event as `source_motivation_id`.

## Autonomy and constraints

- A provider may choose `no_action`, even when a motivation exists.
- A character may initiate spontaneously without citing a motivation.
- A targeted motivation cannot be used to contact a different character.
- Only currently available, co-located characters are dialogue candidates in this version.
- The system does not move characters toward distant targets, guarantee a response, or force reconciliation.
- Reply decisions may also cite a motivation, but the same ownership and target checks apply.
- No provider is enabled by default; no production LLM integration is included.

This package adds motivation-aware decision context and provenance. It does not yet implement physical approach, finding someone elsewhere in the world, or social opportunity discovery.

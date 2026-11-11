# Relationship Continuity v0

## Purpose

Record the continuity and direction of direct interpersonal communication without imposing universal psychological effects.

## Relationship metadata

Each directional relationship stores:
- `first_interaction_at`: timestamp of the first recorded direct message;
- `last_interaction_at`: timestamp of the latest recorded direct message;
- `initiated_interaction_count`: messages initiated by the subject toward the target;
- `received_interaction_count`: messages received by the subject from the target.

The subject's and target's records remain separate. One character may have a different interaction history from the other's perspective if future interaction types are added or records are initialized at different times.

## Message integration

A successfully delivered direct message updates both participants' relationship metadata and creates one `SOCIAL_INTERACTION_RECORDED` world event. The recipient still receives the message as a private reported memory; the sender does not gain an artificial memory of their own message.

The message, sender snapshot, recipient snapshot, recipient memory, interaction event, and optional conversation update are persisted in one SQLite transaction. A duplicate message ID or persistence failure does not mutate either live character.

Callers may supply `occurred_at` to align interaction history with virtual simulation time. If omitted, UTC wall-clock time is used for backward compatibility. A future world-level communication coordinator should pass the world simulation clock explicitly.

## Deliberate non-goals

- No automatic increase in familiarity from message count.
- No automatic decay of trust or affection during inactivity.
- No universal effect of message frequency, message direction, or conversation length.
- No inference of friendship, conflict, intimacy, or social meaning from raw counters.
- No claim that this is an empirically validated psychological model.

The metadata is infrastructure for later actor-specific interpretation, temporal relationship models, conflict accumulation, and reconciliation.
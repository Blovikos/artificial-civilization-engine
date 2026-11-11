# Social Conflict v0

## Purpose

Identify interpersonal conflict episodes from the independent perspectives of participants in a direct interaction. The system does not assume that disagreement is necessarily conflict, that both sides perceive the same event similarly, or that conflict implies hostility or violence.

## Assessment

An optional `SocialConflictProvider` receives a separate `SocialConflictContext` for each participant. The context includes:
- the shared interaction content and event identifiers;
- the subject and target identities;
- the subject's own traits, goals, and relationship records;
- the subject's recent personal memories.

It does not expose the other participant's private memories, goals, beliefs, or internal assessment.

Each provider response returns:
- `perceives_conflict`;
- `perceived_severity` from 0 to 1, explicitly subjective;
- the participant's stance;
- a private note.

A participant who does not perceive conflict must return zero severity.

## Episode creation

A structured `SocialConflict` episode is created when at least one participant perceives conflict. It stores both perspectives, including a non-conflict perspective where appropriate. The shared record contains a neutral topic excerpt and interaction provenance; private notes are kept inside the participant-specific perspective and are not copied into the global event payload.

Only participants who perceive conflict receive a private experienced memory. One `SOCIAL_CONFLICT_IDENTIFIED` event records the episode and identifies which participants perceived it.

## Persistence and failure behavior

Message delivery, participant snapshots, recipient memory, reaction/conflict memories, interaction events, relationship events, and conflict episodes are committed in the same SQLite transaction. Invalid provider output or persistence failure aborts the entire delivery; working character copies are not applied to live characters.

Conflict episodes can be retrieved by ID or listed by world and optional status.

## Deliberate non-goals

- No automatic conflict detection without a configured provider.
- No universal assumption that disagreement is conflict.
- No global severity score that overrides individual perspectives.
- No automatic aggression, retaliation, relationship damage, or violence.
- No automatic accumulation, escalation, resolution, forgiveness, or reconciliation yet.
- No claim of empirical psychological validity.

This is an extensible conflict-perception and event-recording foundation. Later stages can model persistence over time, recurring disputes, negotiation, reconciliation, and unresolved tension without hard-coding a single social outcome.

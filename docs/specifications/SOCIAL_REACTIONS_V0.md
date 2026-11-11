# Social Reactions v0

## Purpose

Provide an optional mechanism for modeling how each participant personally interprets a shared interpersonal outcome. It does not prescribe a universal emotional response.

## Inputs

Each assessment is actor-specific and includes:
- subject and target identities;
- shared outcome facts (accepted or declined, requested object);
- subject's traits and goals;
- subject's own relationship records;
- subject's recent personal memories.

The other participant's private memories, goals, beliefs, and internal reasoning are not exposed.

## Output

A provider returns bounded deltas (each between -0.1 and +0.1) for:
- familiarity;
- trust;
- affection;
- respect.

The provider may include a private note for the subject's own memory. The same note is not shared with the other participant.

## Application

The engine applies each reaction to a directional relationship record. The two participants are assessed independently and may react differently. Values must remain within [0, 1]; invalid changes abort the response before persistence.

Relationship snapshots, reaction memories, reaction events, ownership state, and request resolution are persisted in one SQLite transaction.

## Defaults and limitations

The feature is opt-in. Without a configured provider, there are no automatic relationship changes. The provider is a replaceable interface; no production LLM is included. This is an experimental decision interface, not a validated psychological model. It currently reacts to ownership request acceptance/refusal and, when explicitly configured, direct messages. Generalized interpretation of other event types, long-term relationship dynamics, and evidence-based calibration remain future work.


## Direct message integration

`SocialReactionEngine.assess_interaction()` accepts a shared interaction kind and content, then builds a separate context for each participant. `CommunicationEngine` can be configured with an optional reaction engine. When enabled, each participant independently interprets the same message from their own traits, goals, relationship records, and recent personal memories. Their relationship deltas, private reaction memories, and relationship-update events are persisted atomically with message delivery. Without a configured engine, message delivery remains descriptive and does not change social scores.

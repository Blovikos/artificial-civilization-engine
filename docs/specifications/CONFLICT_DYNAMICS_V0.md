# Conflict Dynamics v0

## Purpose

Allow an already identified conflict episode to change through later interactions between the same participants. The system records participant-specific tension, recognition, stance, and resolution without assuming that both sides experience the same trajectory.

## Provider interface

An optional `ConflictDynamicsProvider` receives a separate context for each participant:
- the current direct interaction;
- the conflict topic and identifier;
- the subject's own current tension and resolution state;
- the subject's own stance and private note;
- the subject's traits, goals, relationship views, and bounded recent personal memories.

The provider returns:
- `tension_delta` in the bounded range [-0.25, +0.25];
- `recognizes_conflict`, allowing a previously unaware participant to recognize the dispute later;
- `resolution_action`: maintain, resolve, or withdraw;
- optional updated stance and private note.

The engine clamps resulting tension to [0, 1]. A resolve or withdraw decision sets that participant's tension to zero. Resolve means the participant considers the dispute settled; withdraw means they disengage without necessarily reconciling.

## Episode lifecycle

A later direct message between the same pair updates existing active episodes rather than creating duplicate episodes for every message. The two participants are assessed independently. A participant may become aware of a dispute later, experience rising or falling tension, resolve it, or withdraw.

An episode remains active while at least one participant's perspective remains ongoing. It becomes resolved when all perspectives are terminal and at least one participant explicitly resolves it. If all participants are unaware or withdraw, it becomes abandoned. These are episode bookkeeping rules, not claims that either person feels forgiveness or renewed affection.

## Events, memory, and persistence

Meaningful changes produce a `SOCIAL_CONFLICT_UPDATED` event; terminal transitions produce `SOCIAL_CONFLICT_RESOLVED`. Event payloads contain identifiers, participant IDs, status, and tension values, but not private notes. Each participant may receive a separate experienced memory from their own assessment.

Updated conflict records, messages, participant snapshots, memories, and events are persisted in the same SQLite transaction. Invalid provider output or a persistence failure aborts the message delivery and leaves live participant objects unchanged.

## Deliberate non-goals

- No automatic time-based decay or escalation.
- No conflict update without a configured provider.
- No assumption that withdrawal means forgiveness or resolution.
- No forced reconciliation, relationship-score change, aggression, or violence.
- No resolution based solely on the other participant's decision.
- No empirically validated psychological claims.

The current integration advances conflicts during direct messages between the same pair. Future work may generalize this to observed events, group disputes, negotiations, mediation, and long-term unresolved grievances.

# Dialogue Cognition Interface v0

## Scope

This increment introduces a provider-independent boundary for dialogue decisions. A replaceable provider receives a bounded, actor-specific context and returns one structured choice:

- \`initiate\`: start a conversation with one available co-located inhabitant;
- \`reply\`: send a turn to another participant in an active conversation;
- \`no_action\`: do not send a message.

The engine validates the choice against the current world/session constraints before delivery.

## Context and knowledge boundaries

The request contains the acting inhabitant's own recent memories, goals, traits, relationship views, and (when replying) a bounded recent conversation window. Candidate data is limited to identity and the acting inhabitant's relationship view. It does not expose another inhabitant's private memories, beliefs, goals, or internal state.

Candidates are supplied by the caller and must be in the actor's world and current location. For replies, candidates must also belong to the active conversation.

## Provider contract

\`DialogueProvider.generate(request)\` returns a \`DialogueDecision\`. The protocol is independent of any LLM vendor or runtime. Tests use a fixed provider; no external model calls, credentials, network access, or provider SDK are introduced.

## Execution

A validated initiation creates a persistent two-person conversation and delivers its first turn. A validated reply appends a sequential turn to the existing session. \`no_action\` makes no persistent change.

The engine rebuilds context before execution and rejects a stale or changed decision rather than blindly delivering it.

## Limitations

- No production LLM provider is included yet.
- The engine is invoked by its caller; there is not yet a world scheduler that autonomously decides when every inhabitant should consider speaking.
- Candidate discovery/attention, hearing, interruptions, non-verbal communication, language learning, and group-address semantics are not modeled.
- The provider's text is not treated as a verified fact or a change to world state.
- This interface does not establish consciousness or human-equivalent understanding.

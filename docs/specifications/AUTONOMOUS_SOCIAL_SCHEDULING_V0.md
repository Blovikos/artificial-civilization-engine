# Autonomous Social Scheduling v0

## Scope

This increment introduces periodic, persistent opportunities for inhabitants to consider social contact. It does not make social contact mandatory: the dialogue provider can choose \`no_action\`.

## Scheduling

- Each inhabitant has an independent persisted social-check timestamp.
- The default interval is 900 simulation seconds (15 minutes), configurable at construction.
- A character is evaluated at most once per interval, including across process restarts.
- Character processing order is deterministic by character ID.
- A scheduler cycle receives the current inhabitants and simulation time from its caller.

## Candidate and conversation selection

Only inhabitants in the same world and current location are considered as candidates. If an active conversation in that location has a latest message addressed to the acting inhabitant, that session takes precedence and only its currently present participants are offered as reply candidates. Otherwise the character may consider initiating a new conversation.

The scheduler does not expose another character's private memories, beliefs, or goals. The dialogue provider receives the actor-specific context assembled by DialogueEngine.

## Execution and limits

A selected initiation or reply is validated and delivered through the existing DialogueEngine and CommunicationEngine. A no-action decision creates no message or conversation.

This is a callable scheduler service, not yet a continuously running world loop. The application/world runner must call \`run_cycle(characters, simulation_time)\` as simulation time advances. The interval uses simulation time, not wall-clock time.

## Known limitations

- Candidate discovery is currently co-location based; no long-distance messaging, phones, or communication networks.
- A character may be offered one active incoming conversation per check cycle (the most recently active addressed session).
- Social check claims are persisted before provider execution to prevent repeated calls; a provider failure therefore waits until the next interval before retry.
- No production LLM provider, hearing/attention model, interruption handling, or natural-language understanding is included.

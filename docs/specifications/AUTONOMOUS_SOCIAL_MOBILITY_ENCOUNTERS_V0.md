# Autonomous Social Mobility & Encounters v0

## Purpose
Connect an inhabitant's own social opportunity discovery to authoritative movement and a mutually assessed encounter.

## Flow
1. The inhabitant's SocialOpportunityEngine receives only its learned map, active social motivations, relationship records, known acquaintances, and bounded personal memories.
2. The provider may propose a known reachable destination, a known acquaintance, or no action.
3. The mobility scheduler validates the proposal and computes the next route edge using only the inhabitant's learned map.
4. Movement is executed through SimulationEngine.step, so authoritative exits, travel duration, virtual time, physiological progression, events, and persistence remain in force.
5. At the destination, inhabitants co-located in the same simulation location are eligible for an encounter assessment. A named target must be known to the actor and actually present there.
6. Each participant receives a separate EncounterRequest containing only their own traits, relationship view, and recent memories plus the other participant's identity and current location.
7. Both participants must independently choose engage. Only then is a persistent conversation created and the first message delivered. A decline or ignore produces no message and the other participant's private decision is not disclosed.
8. The delivered message is recorded through the existing communication pipeline, preserving relationship continuity and optional social reaction/conflict integrations where configured.

## Persistence and scheduling
- Per-character mobility cooldowns are stored in SQLite.
- The scheduler is optional and can be supplied to WorldSimulationScheduler.
- Default cooldown is one virtual minute, matching the default world tick; callers may configure another interval.
- A mobility cycle performs at most one movement edge. Each later eligible cycle asks the opportunity provider again; continuing toward the same destination depends on that provider retaining the intention. Persistent travel intentions are a later extension.

## Invariants
- No global population directory or other inhabitants' private cognition is included in the actor's opportunity context.
- No route may use an edge absent from the actor's learned map.
- The authoritative action executor validates actual exits.
- No teleportation, forced interaction, or guaranteed reciprocity.
- Encounter assessment is symmetric in structure but independent in data and decision.
- engage requires a non-empty opening message; decline and ignore cannot contain one.
- A failed or declined encounter does not change relationship scores by itself.
- This v0 models co-location at a simulation location, not physical visibility, hearing, distance within a location, crowd density, or continuous travel.

## Provider contracts
- SocialOpportunityProvider.discover(SocialOpportunityRequest) -> SocialOpportunityDecision
- EncounterProvider.assess(EncounterRequest) -> EncounterDecision

Both are provider-independent protocols; no specific LLM vendor is required.
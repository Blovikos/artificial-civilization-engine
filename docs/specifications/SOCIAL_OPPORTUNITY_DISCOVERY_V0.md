# Social Opportunity Discovery v0

## Purpose

Allow an inhabitant to consider socially relevant places beyond the current location without granting omniscient access to the world population or map.

## Context

The replaceable provider receives only:
- the actor's current location and personally learned location/exit map;
- people already represented in the actor's relationship records or personal memories;
- the actor's active social motivations;
- a bounded window of the actor's own memories.

It receives no global population catalogue, other inhabitants' private state, or hidden location contents.

## Decision and validation

The provider may suggest a visit to a location, optionally naming a known acquaintance and/or active motivation, or choose no action. The engine validates that the destination is reachable through the actor's known map, that a named person is already known to the actor, and that a cited motivation is active and target-consistent.

A discovery result is a proposal only. It does not move the inhabitant, create a meeting, reserve another person's time, or imply that the target is present or willing to interact. Physical navigation and encounter resolution remain separate future mechanisms.

## Limitations

- Acquaintance discovery is identity-based and intentionally conservative; it does not infer people from arbitrary prose.
- No time-of-day, venue suitability, occupancy, or probability model is included yet.
- The provider is replaceable and no production LLM is configured by default.

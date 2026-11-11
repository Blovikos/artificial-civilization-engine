# Learning from Navigation Failures v0

## Purpose

A character's learned map can become stale when the authoritative world changes. This increment lets a character revise a previously observed route after a concrete failed movement attempt.

## Behavior

When a movement action is rejected with the structured failure code `target_unreachable`, the simulation removes that destination from the character's learned exits for the character's current location.

The rejected attempt is still stored as personal experienced memory with its action, failure code, target, and location provenance.

The policy therefore stops routing through that edge. It does not permanently blacklist the destination: if a later direct observation exposes the exit again, `KnowledgeEngine` adds it back to the learned map and the character may reconsider the route.

## Boundaries

- Only the specific failed edge from the current location is removed.
- Other characters' maps are unaffected.
- The character does not learn why the passage became unavailable; it only learns that the attempted transition was rejected.
- The authoritative world remains the source of truth and validates every movement.
- This is a deterministic map-revision rule, not general causal reasoning or a full belief-revision system.

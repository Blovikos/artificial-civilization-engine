# Belief Revision v0

## Purpose

A character should distinguish a currently held proposition from a proposition that was once supported by direct evidence. The system must revise current claims without erasing the historical evidence that produced them.

## Current behavior

Direct observation of a visible object creates a structured belief:

- `subject_id`: observed object identifier;
- `predicate`: `current_location`;
- `object_value`: location identifier;
- `source_memory_ids`: personal observation memories supporting the belief;
- `is_current`: whether this is the character's current proposition;
- `superseded_by_belief_id`: the newer belief that replaced it, when applicable.

When the same object is directly observed in a different location:

1. Any current belief that the object is in another location is marked non-current.
2. The previous belief points to the new belief through `superseded_by_belief_id`.
3. A `BELIEF_SUPERSEDED` event records the transition and its supporting observation memory.
4. A new current-location belief is created from the new direct observation.

Repeated observations of the same object in the same location add evidence to the existing belief rather than creating duplicates.

## Historical integrity

Superseded beliefs are not deleted. Their original supporting memory IDs remain intact, and the event log records when and why the character revised its current proposition. The world state remains authoritative; a character's belief is still only its evidence-based representation.

## Boundaries

- This version handles only direct observations of an object's current location.
- It does not yet resolve arbitrary logical contradictions or compare conflicting testimony.
- It does not infer why an object moved or who moved it.
- It does not automatically invalidate a location belief merely because the object was not seen there later.
- Confidence is not yet recalculated using a probabilistic evidence model.

This is a narrow, structured belief-revision mechanism, not general reasoning.

# Belief System v0

## Purpose

A belief is an individual proposition held by an inhabitant, distinct from the authoritative world state and from the memory records that support it. Every belief must preserve evidence provenance.

## Current behavior

The baseline creates narrow, factual beliefs from direct observations of visible objects:

- statement: an object ID was observed in a particular location;
- source: the observation memory created during the same simulation step;
- confidence: inherited from that memory;
- evidence count: number of distinct supporting memory records;
- timestamps: first formation and most recent supporting evidence.

When the same proposition is observed again, the existing belief is updated with the new memory ID rather than duplicated. Confidence does not automatically increase merely because the same observation is repeated; v0 keeps the strongest supporting memory confidence.

Beliefs are stored in the character snapshot and committed atomically with the step. Creation and evidence updates are recorded as world events.

## Authority and limitations

- A belief is not an authoritative fact about the world.
- The engine does not infer hidden causes, intentions, properties, or future outcomes.
- It does not yet resolve contradictions, decay confidence, forget beliefs, or distinguish independent witnesses.
- The current statement format uses stable object and location IDs rather than natural-language interpretation.
- Only observed memories belonging to the same character can support these direct-observation beliefs.

This is an evidence/provenance foundation, not a complete human belief model. Future inference can add hypotheses while retaining the same requirement: every belief must identify what evidence supports it and how uncertain it is.

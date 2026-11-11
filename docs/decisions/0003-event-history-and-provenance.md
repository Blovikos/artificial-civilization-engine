# ADR 0003: Separate world history from individual memory

- **Status:** Accepted
- **Date:** 2026-11-11

## Context

The observer needs a complete record of what happened in the simulation. Individual inhabitants, however, must have limited and fallible knowledge. Giving every inhabitant the global event log would invalidate the intended epistemic boundaries.

## Decision

Maintain a world-level event history separately from each inhabitant's memory. Personal memory entries must record how information was acquired, such as direct experience, observation, report, or inference.

The observer's access to global history does not imply that inhabitants can access it.

## Consequences

- The system can inspect complete causality without granting omniscience to inhabitants.
- Memory retrieval can account for source, confidence, and uncertainty.
- Information transmission and misinformation can be modeled explicitly.
- More data structures and validation are required than with a single shared transcript.

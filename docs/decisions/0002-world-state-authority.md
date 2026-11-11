# ADR 0002: Keep authoritative world state outside the LLM

- **Status:** Accepted
- **Date:** 2026-11-11

## Context

Language models can produce useful interpretations, plans, and natural-language interactions, but their outputs may be inconsistent, incomplete, or factually incorrect. ACE requires persistent state and causal rules that can be tested independently of any particular model.

## Decision

The application owns authoritative world state and all state transitions. LLMs may return structured proposals for interpretation, memory, planning, communication, or candidate actions. Domain logic validates proposals and applies accepted changes.

No LLM response may directly mutate arbitrary world state or bypass validation.

## Consequences

- Core simulation logic remains testable without paid model calls.
- Providers can be replaced without rewriting domain rules.
- Invalid or impossible proposals can be rejected explicitly.
- The application must define clear schemas and validation rules.
- Some flexible behaviors will require careful orchestration between deterministic code and model reasoning.

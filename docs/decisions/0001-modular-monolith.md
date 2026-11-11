# ADR 0001: Start with a modular monolith

- **Status:** Accepted
- **Date:** 2026-11-11

## Context

ACE is at the pre-prototype stage and is initially developed by one person with limited implementation experience and a very small budget. The system has several distinct conceptual domains, but no demonstrated need for independent deployment, horizontal scaling, or distributed ownership.

## Decision

Implement ACE as one application with explicit logical modules and domain boundaries. Keep the code organized so that components can be separated later if measured requirements justify it.

## Consequences

### Positive
- Lower operational and deployment complexity.
- Easier local development and debugging.
- No premature network protocols or distributed consistency problems.
- Easier end-to-end testing of the simulation loop.
- Clear module boundaries can still support future extraction.

### Negative
- Requires discipline to prevent modules from becoming tightly coupled.
- A single process may eventually limit throughput or fault isolation.
- Module boundaries will need to be revisited as the system grows.

## Revisit when

A specific subsystem has independently measurable scaling, deployment, reliability, or team-ownership requirements that cannot be handled adequately inside the monolith.

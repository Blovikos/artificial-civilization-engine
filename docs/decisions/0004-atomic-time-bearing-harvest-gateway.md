# ADR 0004 — Shared-clock, atomic gateway for time-bearing renewable extraction

- Status: **Proposed / opt-in core implementation**
- Date: 2026-11-17
- Owner: Core Engineer
- Tracking: [Issue #95](https://github.com/Blovikos/artificial-civilization-engine/issues/95)
- Base: `main@0895e27e346f5dba24d6e6648c0d40b73ed1ee64`

## Context

A finite renewable source can currently be harvested with one authorized
material transaction, but that path consumes no common virtual time.
Charging time in a second transaction risks half-harvested worlds and double
physiology. Sequential scheduler and the independent PR #88 sleep experiment
must not become competing authoritative clocks.

## Decision

Add `harvest_renewable` as an opt-in, resident-proposed action type with strict
v1 request shape. A trusted domain adapter supplies duration and authorizes
locality, ownership, resources and bodily viability. The existing
`SimulationEngine.step` owns one interval for every resident. Extend only
its existing `SQLiteStore.commit_step` transaction boundary with optional
domain settlement under `BEGIN IMMEDIATE`, complete population/world
snapshot comparison, material event verification and immutable hashed replay
identity for accepted/rejected attempts. No implicit default domain adapter.

Use two **additive v1 tables** for replay identity and receipt. Retain
current snapshot version and all preexisting resource history. No
double-write adapter that calls instant `harvest()` and then the engine.
No new scheduler, payment source, cash rule or ecological coefficient.

## Alternatives rejected

- Sleep/time afterwards: two commits cannot atomically recover after crash.
- Changing instant `RenewableResourceEngine.harvest` semantics in place:
  would silently change existing experiment conclusions and economic timing.
- Separate timed-harvest runner: introduces a second clock/cursor and omits
  other residents' physiology.
- Generic concurrent activities: requires conflict reservation and a broader
  architecture decision; PR #88 addresses a narrow unrelated sleep-only case.

## Consequences

Opt-in atomic physical harvesting becomes possible without changing the
domain's current finite-resource mathematics. The existing negative/rejected
action semantics remain (one ordinary rejection tick); failures inside
commit roll back all clock, snapshot, event and material effects. The new
schema is idempotently migrated by `SQLiteStore.initialize()` with no data
rewrites; removing authority injection disables acceptance while preserving
history. A production adapter and policy-specific test suite remain
**blocked** pending Biology & Ecology and Economist agreement.

Tests include deterministic offline trusted-domain simulation, modified
replay, stale/missing population, commit fault after material write, SQL
trigger failure and restart. No conclusion about ecological sustainability
follows from this design.

See [versioned specification](../specifications/TIME_BEARING_HARVEST_GATEWAY_V1.md).

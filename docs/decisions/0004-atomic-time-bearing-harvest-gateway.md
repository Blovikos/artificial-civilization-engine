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

### Rejected-attempt CAS hardening (Core #95, 2026-11-17; pending QA)

The initial #102 code checked the complete population only when the trusted
domain accepted a harvest. Rejected or malformed proposals could otherwise
persist an ordinary 60-second tick without the complete resident set or
without comparing stale persisted snapshots. This violates shared-clock
consistency even though a 60-second rejection is itself legitimate.

We require an immutable pre-step world/full-population envelope for **every
new** harvest attempt, prior to authority/payload validation, and apply
identical `BEGIN IMMEDIATE` world/population CAS at commit for both outcomes.
A rejected attempt commits exactly one **ordinary** refusal interval and normal
needs for every inhabitant if CAS passes; stale/partial/missing snapshots fail
without any committed clock, body, event, memory or action result. An accepted
attempt still settles material (+ optional authorized Economist payment) using
the same connection and a single action/event/result transaction. Replay is
read-only with immutable action identity. This is additive to the in-process
Core API and **does not change SQLite schema**. No alteration to Research A5,
Biology physical coefficients, Economist wage rules, or PR #88 sleep semantics
is implied. Until independent QA/Lead acceptance: **HOLD**.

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

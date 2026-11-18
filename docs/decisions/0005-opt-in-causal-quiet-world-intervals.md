# ADR 0005 — Opt-in authoritative quiet-world intervals (Research v3)

Status: **Accepted for implementation by product owner / Lead #128 (2026-11-18)**. Integration into the P0/P20 experiment and cohort execution remain **BLOCKED** pending Biology, Economist, Research, Lead, independent QA and integrated final-source CI. Source: main `7c1319e`, stacked PR #136 `39ce349`, Core PR #139.

## Problem and choice

Existing Core steps advance all residents during an actual action or a committed domain denial. A voluntary no-offer or decline has no action receipt and spends 0 seconds; padding scenario day labels, secretly sleeping or issuing fake denials corrupts Research v3. Lead selected alternative A, only for opt-in strict Research v3, with ordinary **non-action** intervals bounded to at most 3600 seconds, the next UTC midnight, nearest due event or 2035-01-31T00:00Z.

## Adopted Core transition

`CoreWorldIntervalRequestV1` identifies a world, immutable interval ID, original UTC second/tick, a trusted quiet reason and maximum duration. `WorldSimulationScheduler.run_quiet_interval` is the single existing scheduler integration point; it requires an explicit `CoreWorldIntervalEngine`, never silently enabled for existing worlds. The opt-in world property is `research_v3_core_idle_v1=true`. This is not a resident action, event observer operation, energy-recovering sleep, work, purchase, wage or memory.

The authorized coordinator starts `BEGIN IMMEDIATE`, checks interval ID/fingerprint, world CAS, the **complete exactly-12 persisted resident CAS**, UTC epoch and tick, and calls a trusted `TransactionalWorldTimeHooks` adapter **under that same SQLite writer**. The adapter must (1) establish no eligible action or already-due event, (2) return the earliest authoritative next due instant, (3) settle all time-coupled domain effects with durable IDs on the same connection. Missing, failed or unsigned-off adapters **block** transition; callbacks must not open a second transaction or after-commit effect pipeline. At the due boundary dispatch the due event **before the next interval**. A future event may shorten an interval; never skip or backdate it.

The ordinary interval advances all twelve using existing `BiologicalEngine.advance`, `PhysicalAdaptationEngine.advance` and `PhysicalDevelopmentEngine.advance` exactly once, with actor effort zero, no consumption, no new wage or material effect. The same transaction persists new world and body snapshots, physical stage/adaptation/development events, actor-less `world.interval_elapsed_v1`, domain receipt references and `core_world_intervals_v1`. Exact ID replay returns the original receipt without writes. Different payload/adapter version reusing an ID rejects. SQLite faults, stale snapshots, missing population and domain exceptions roll everything back. Caller snapshots publish **only after** successful commit; crash before observer evidence does not undo or reapply an authoritative transaction.

A committed valid denied harvest remains 60 seconds; accepted q-unit harvest remains Biology-owned 600q seconds with actor-only effort. Opt-in authoritative harvest commit enforces the UTC day/horizon boundary under the existing `BEGIN IMMEDIATE` and full-population CAS. Voluntary no-offer/decline continues 0 seconds. The previous action duration/round-robin behavior is unchanged outside v3. No global default scheduler change, no second ledger and no invented calendar jump.

## Compatibility / dependent owner contracts

Additive SQLite table and new event enum value. No alteration of existing action, snapshot or material records. Legacy databases still initialize; opt-in absent = old behavior. Rollback is revert this implementation/adapter usage, retaining old receipts for auditing; never silently interpret interval records as action results.

**Biology #130** must sign off ordinary hunger, thirst, energy, age, fatigue recovery/adaptation and no double-debit via legacy buyer-needs checkpoint. **Economist #131/#138 and PR #140** must supply the complete event queue and in-transaction production/market/payroll/material boundary adapter or explicitly declare v3 BLOCKED. The general `ProductionEngine.advance_world` remains an independent post-step transaction: Core has **not** claimed it is integrated. Neither a fixture-only empty-world adapter nor a quiet 720-hour test certifies a real six-firm 30-day study. **Research #96/#134**, Lead #128 and QA #132 must review the integrated protocol and callbacks before launch. Preserve no-affect from household invitations and UUID-independent tie policy; no econometric outcome claims.

Risks: incomplete future-event enumeration, post-commit effects, non-v3 actions crossing a UTC boundary and incomplete economic due-event processing. Any such gap remains a fail-closed integration blocker, not authorization to run. Traces are observer-read-only, not event-sourced reconstruction proof. No paid providers or 80-world study.

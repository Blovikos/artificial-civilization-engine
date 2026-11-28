# ADR 0007 — Additive Core-authored Biology physical-effect evidence

Date: 2026-11-19. Status: proposed, **Biology #225 HOLD**.

## Context
ADR 0006 B90 and the imported v1 coverage checker prove elapsed UTC and full 12-body receipts but do not anchor effective physical parameters, before→passive→completion body/carry, or genuine endpoint debits. Owner Biology refuses physiology-effect certification until these are authenticated. Reinterpreting legacy snapshots as v2 or weakening v1 is prohibited.

## Decision
Add only opt-in `biology.physical_effect_receipt.v2` in the existing `ResidentActivityLifecycleV1` SQLite `BEGIN IMMEDIATE`. At t0 capture all signed body/carry states and effective canonical Biology rates, using the same transaction as B90 horizon enrollment or a separate B30 opening-only opt-in. For each actual boundary persist full body before/passive/after-completion and carry, profile provenance and authenticated action/owner links. A *read-only* verifier independently replays the default Biology pure law, checks both original v1 hashes and full values, stock/payment/completion links, all 12 individual chains and day/head checkpoints. No extra scheduler/ledger/clock/writer, no provider effects, no Biology coefficient changes.

## Alternatives rejected
- Add only more SHA256 strings: remains unanchored and cannot detect valid-format substitutions.
- Rely on observer report or daily hunger snapshots: cannot prove action-end physiological state or genuine time.
- Rewrite v1 or force v2 on old B30/RC3: breaks historic snapshots and backwards compatibility.
- Replay mutating economic/biological services in the observer: would violate writer authority and side effects. Pure Biology recomputation only.

## Consequences
Opt-in storage grows with the complete per-interval evidence; tests and independent Biology review are required before considering scientific D90. Privileged total-database tampering is beyond a non-keyed SQL consistency witness. B30/RC3/v1 continue unchanged; formerly enrolled worlds are not silently upgraded. Rollback uses one SQLite transaction, and identical boundary replay returns existing receipt. Divergent replay fails. Hold persists until Biology #225, Economist #226, QA, Research and 4/4 final-head CI.

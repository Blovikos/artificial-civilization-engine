# ADR 0006 — Opt-in B90 horizon without mutating RC3/B30

**Status:** Proposed — Issue #231 Lead direction; Biology #225 and independent QA #228 gates.
**Source:** main a83c80edb7b8aa2936ecfada847281fabd6aebb2.

## Context
The historic study driver updates six demand-notice buyers rather than twelve per-body UTC intervals. RC3 and ordinary signed B share a January 31 horizon. Global extension would violate frozen historical protocol and allow silent snapshot reinterpretation.

## Decision
Retain global V3_END_UTC and all RC3/B30 writer semantics. Create an explicit opening-only, production livelihood-B horizon opt-in with a durable world property and SQLite enrollment row in one BEGIN IMMEDIATE. Authorize up to 2035-04-01 exclusive only when both attestations agree and all 12 canonical persisted people and Biology carries pass Core CAS. Failure and downgrade fail closed. Reuse existing single writer, actor completions, physical receipts and day snapshots. Generalize staged #229 read-only coverage to the signed horizon. Economists only consume this certified gateway through read-only observation.

## Consequences
No destructive schema migration or retuning. B90 worlds cannot silently revert to old binaries. Original B30, RC3 and legacy studies remain behaviorally unchanged. A deterministic offline test oracle is not independent resident cognition and its opening funds/food are explicit endowments; a world with no trade remains a valid negative result. Science/QA gates remain separate.

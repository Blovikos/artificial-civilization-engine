# Biology physical-effect receipt v2 — Core #231 / Biology #225

Status: **integration candidate / Biology SIGNED HOLD pending owner re-review**.
Source: main `a83c80edb7b8aa2936ecfada847281fabd6aebb2`; additive to the staged opt-in #232 B90 clock. No retrospective conversion of B30/RC3/legacy records.

## Problem and trust boundary

`core.b_physical_time_coverage.v1` attests actual 12-person UTC ranges but only validates syntactic body digests and carry shape. It does not prove actual body values or signed endpoint action effects. The Core authority must capture evidence in the **same existing `BEGIN IMMEDIATE`** as B clock, 12-body CAS, resource debits, payroll, domain results, snapshots and events. Observers do not write. The receipt is not a scientific cohort conclusion.

## Opt-in ABI / migration

- `biology.physical_effect_receipt.v2` is an **additive opt-in** B signature. `core_activity_physical_effect_enrollments_v2` binds the UTC t0 world JSON, all 12 original character JSON states, all 12 versioned carries, immutable canonical effective `NeedsRates` and `PhysicalAdaptationRates` + SHA256.
- `core_activity_physical_effect_boundaries_v2` retains actual before/after world JSON; `core_activity_physical_effect_receipts_v2` retains **exactly one** per persisted resident per committed boundary: world, actor, boundary, UTC half-open interval, integer seconds, full `body_before_json`, `body_after_passive_json`, `body_after_completion_json`, typed needs including age, three body SHA256, before/passive/final carry, rate-profile SHA, underlying original v1 receipt ID, and typed terminal linkage.
- B90 enrollment writes this opening checkpoint in the existing horizon `BEGIN IMMEDIATE`, with all-or-nothing rollback. Explicit B30 `enroll_b_physical_effect_v2` can only sign an unelapsed production livelihood world at t0. Previously enrolled or advanced worlds cannot be backfilled as trusted effects. Old B30 without v2 still runs on the untouched v1 path and does **not** receive an effect certificate.
- Completion after passive may modify only the actual completing actor; all other residents get passive-only. Sleep: 7200 s and actual `biology.activity_completion.v1` +0.25 clamped energy. Eat: real 1800-s `economy_b_eat_debits_v1` one paid unit, original `enterprise_purchases` and `economic_transactions` join, Biology signed hunger relief. Drink: signed finite reservation, water source/debit and thirst relief. Work: real payroll and no body bonus. Harvest: recomputed signed exertion after material/payment settlement. Buy/failed and cancelled action: no physical completion benefit.
- One atomic failure rolls back the v2 evidence along with v1 receipts, clock, source, bodies, payroll and day checkpoints. Replayed identical boundary returns the prior authoritative receipt without another v2 insert. The v2 verifier is read-only, single SQLite snapshot, no action execution.

## Verification

Call `certify_b_physical_effect_v2(store, world_id, required_days=30|90)` **only** on signed opt-in worlds. It reconstructs default `PhysicalTimeEngineV1.advance` on the full body/carry of every interval and compares actual pre/passive/final values, hashes and v1 receipts. It checks continuous per-actor final→next-before states/carry, exact 12-per-boundary coverage, world continuity, authenticated terminal owner records and finite stock/cash source identity, day-end 12-body checkpoints and saved head. Unknown/mixed RC3, partial D30/D90, fake evidence and unsupported rates fail closed. Output `measurement_status` is engineering-only until owner and independent QA sign. Rates and economic laws are unchanged.

## Compatibility, caveats and rollback

Existing v1 receipts, schema columns, historic B30/RC3 snapshots and old driver semantics are not modified; only opt-in v2 and new driver evidence are added. SQL table append is forward-compatible; rollback before enrollment/first boundary may abandon empty v2 tables, but **do not downgrade** an enrolled B90 or interpret v2 rows as v1 proof. Preserve the DB for forensic replay. SHA-256 is a consistency commitment, **not a keyed signature or defense against a privileged administrator who rewrites every linked SQL row**. Authenticated provenance here means provenance under Core's trusted SQLite writer plus signed owner adapters, not externally notarized DB files. Full character/body snapshots add storage per interval; monitor production size and migration budget.

## Owner / QA gates

Biology #225 must inspect exact source and independently issue **SIGNED PASS/HOLD**, especially sleep/eat/drink/work/harvest, passive rates, partitioning, carry and forged digest tests. Economist #226 / PR #233 must update read-only report integration so a v1 coverage certificate alone cannot claim physiological rates/severe-hunger; preserve paid-debit provenance. Research #230 must use midnight post-completion state `t_k` and only exact full D-day populations; threshold-person-seconds require their separate scientific rule. Independent QA and canonical final-head CI `paid-food-fast` + full `test` on Python 3.11 and 3.12 remain mandatory. No heavy 30/90 run, no merge before Lead gate.

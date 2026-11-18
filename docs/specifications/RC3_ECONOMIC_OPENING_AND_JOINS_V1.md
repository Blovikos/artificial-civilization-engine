# RC3 Economist #160 — opening parity and economic evidence contract

**State: engineering review candidate; scientific HOLD / NO-RUN.** Owner: Economist. Core #158 owns day-end history, Biology #159 owns physical source and needs, Research PR #157 provides the RC3 candidate, and Lead #156 owns the science freeze. Base: main dc132c3285b065a96fc47d2e2625f143c475aac5.

## Independent opening controls

Read-only code: app/experiments/rc3_economic_prescreen.py, schema ace.rc3_economic_opening_prescreen.v1.

Five fresh real renewable_trial(transactional_world_time_setup=True) fixtures are constructed in independent SQLite databases. Each stops at the pre-offer manifest, captured BEFORE ecological day-0 advance and any economic decisions. No 30-day outcomes and no 80-world cohort. Each requires six real independent manager→worker contracts, six firms, twelve persisted bodies and wallets, full public provider/policy fingerprints, opening recipes/stock, local notices and the same UUID-independent seller ranking.

All five have twelve resident wallets funded with 100 integer minor units each from their firms' treasuries, six firm treasuries at 2300 minor each, and combined authorized opening money of 15000 minor. This is an explicit ledger-funded opening allocation, not earned income. Six finite sources open at exactly 6 units available, capacity 12, no day-0 regeneration. Their future regeneration rate may vary only in the R contrast. No opening retail flour offers or publicly replenished food.

| Contrast | Sole permitted difference | Explicit exclusion |
| --- | --- | --- |
| U12 → P12 | Offered harvest fee 0→20 minor | Bodies, wallets, contracts, permissions, stock, provider, locations, opportunities |
| U6 → P6 | Offered harvest fee 0→20 minor | Same |
| U6 → U12 | Six vs twelve public buyer invitations and the extra six notices | Shared six notices, physiological time, employment, cash and source |
| P6 → P12 | Six vs twelve public buyer invitations and the extra six notices | Same |
| P12-R0 → P12 | Source regeneration rate 0→6/day, in policy and six source fields | Opening source quantity, capacity and any other world/economic property |

H6 selects manager and worker of the first three scenario-defined firms. H12 invites all twelve residents; this is **not** a body-time selector and does not force buying or eating. R0 must keep the identical opening source stock and capacity. Non-treatment fields are compared field-by-field and matching hashes rechecked, without exporting private values. Full policy flags, including nutrition relief and provider fingerprint, must match exactly. A changed digest or non-treatment field is a technical mismatch, not an outcome.

The paired public order is ace.paired_public_offer_order.v1: unit price, then public seller slot, then normalized idempotency key. Arbitrary offer UUIDs and insertion timestamps never choose a winner. The real pre-offer book is empty; its equality alone does not prove later seller ties. Separate same-locality equal-price tests reverse raw UUID order and exercise actual purchases and reopen/replay. Unknown or ambiguous listings fail closed.

## Signed economic receipt audit

Read-only code: app/experiments/rc3_economic_receipts.py, schema ace.rc3_economic_joins.v1.

It composes the existing authoritative committed_economic_stages audit with six independent RenewableResourceEngine.audit_source physical conservation checks. Every real harvest is joined to the accepted worker agreement, Core action, finite source debit, firm-owned resulting stack, harvest world event and service wage receipt. Opening + dated regeneration − committed harvest = closing source quantity. No manager self-pay or hidden subsidy. P0 valid service pays zero with a NULL transaction; P20 valid funded service creates exactly two ledger entries, firm −20 and worker +20. Zero/19-minor treasury is a rejection, not credit. Fee-blind NeedsAwareHarvestProvider means this study estimates the total offered-fee/transfer effect, NOT a direct wage-motivation response.

Completed production means actual labor-attested order with input debit and output stack/event, not capacity or a proposal. Personal flour purchases require a real seller source stack, a buyer-owned received stack and balanced purchase transaction. A bought-and-eaten day additionally requires a committed v3 eat slot, accepted eat_owned_flour action, original purchase stack, 1800-second ACTION_EXECUTED world event and exactly one matching household_food_consumption row. A forged orphan meal, missing payment/action, wrong buyer/stack or replay double count fails closed. The replayed SQLite state must reproduce the same join report.

The food test supplies explicitly labeled test-only initial flour to test personal paid purchase and eating; it is **not** counted as endogenous production. Existing q1/q6, production, source, wage, decline, rollback and replay tests are separate. Source→firm→production→retail receipts establish causal stages but do **not** establish an unrecorded one-to-one grain-unit-to-eaten-meal genealogy. That fine-grained lineage is **unverifiable**, never guessed.

## Proposed join contract for Core #158 and Research RC3

Core owns persistent 12×30 midnight body samples (plus twelve opening snapshots) in its single authoritative writer transaction; Economist MUST NOT create another clock, reconstruct past bodies from final snapshots, or expose resident secrets. These are proposed **fields**, not a claim that a Core table already exists:

| Group | Sanitized join fields | Invariant |
| --- | --- | --- |
| Day | protocol_id, study_run_id, world_pseudonym, utc_day_index, utc_boundary, core_day_end_event_id, core_snapshot_ref, world_tick, committed_seconds, continuity_hash | Exactly one actual UTC boundary with twelve historical bodies, not a synthetic day label |
| Actor | resident_pseudonym, firm_public_slot, worker_or_manager_role | Study-local pseudonyms; no private memories, plans or cognition |
| Harvest | action_id, agreement_id, worker_consent_ref, harvest_event_id, source_id, harvest_id, firm_stack_id, quantity, fee_minor, wage_transaction_id, debit_entry_id, credit_entry_id | Independent acceptance and source conservation, P0 NULL financial receipt, P20 −20/+20 |
| Work | work_action_id, contract_id, completed_work_seconds, production_order_id, input_reservation_ref, output_stack_id, output_quantity, production_event_id | Only completed time, inputs and actual output |
| Market/meal | purchase_id, purchase_transaction_id, personally_received_stack_id, spent_minor, eat_action_id, eat_event_id, consume_resident_pseudonym, consume_day, consumed_quantity, eat_duration_seconds | Personally paid purchase AND accepted 1800-second eat action |
| Control | opening_quantity, regenerated_quantity, harvested_quantity, closing_quantity, capacity, matching_schema, normalized_opening_sha256, failure_code | Distinguish technical missing data from ordinary voluntary refusal or depletion |

Raw IDs and actor-level financial details stay in access-controlled local replay evidence. Public Research export uses stable study-local pseudonyms and permitted aggregates. Do not emit prompts, private thoughts, plans, credentials or full wallet views into resident perceptions. Core chooses the final versioned boundary reference names; these semantics need explicit coordination/signoff with #158 before Research freezes its exporter.

## Limits and launch decision

The prescreen and small real-action tests do **not** establish 360 persisted day-end body/needs receipts. Historical QA seed-77 H12/P20/R6 30-day outcome is exposed, not prospective independent confirmation. Correct research decision remains HOLD / NO-RUN pending Core #158, Biology #159, Economist CI, Research #157, Lead #156 and independent QA #132 signoffs. No 80-world run, no paid LLM, no biology/price/consent retuning and no main push.

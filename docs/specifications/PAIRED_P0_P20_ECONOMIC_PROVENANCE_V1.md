# Issues 131/138 — matched P0/P20 economic provenance and public tie ordering (pre-outcome v3)

Baseline: main@7c1319e588bc2d973a4f271cf0efa5ed4b205a7b (2026-11-17).
Status: observer/test implementation only. Not Research v3 signoff; Core #129, Biology #130, QA #132 and Lead #128 decisions remain outstanding.

## Causal treatment boundary

For the same seed, H6 or H12 invitation stratum, rested/fatigued stratum and R0/R6 ecological stratum, the *offered harvest service fee* alone changes: P0 = 0 minor, P20 = 20 minor RUB. Both arms retain six managers, six separately consenting nonmanager workers, six active employment contracts, the same physical opportunities and local rights, six recipes, opening capital, wallets, inventory, and initial source capacity. H6 versus H12 eligibility and R0 versus R6 regeneration are distinct factors; never conceal them as P effects.

Crucially, NeedsAwareHarvestProvider.decide does not inspect offered_fee_minor. Its immediate harvest choice reads the individual's energy, hunger, initiative, own local stock, desired stock, and source availability. Therefore this policy has no *direct* 0/20 wage-motivation response. Later endogenous choices can differ because actual P20 cash transfers alter liquidity, work options, local purchases and health. Do not add a fee-sensitive provider after examining outcomes. Such a provider requires prospective Cognitive Scientist and Research signoff and separate preregistration.

## Pre-offer parity manifest

The read-only matched_pre_offer_manifest in app/experiments/paid_harvest_economic_audit.py runs after all six sources and opening assets exist, before any harvest offer. It writes paid-harvest-pre-offer.json and report field pre_offer_matching:

- schema ace.paired_harvest_pre_offer.v3; offered fee separate from hash.
- matching_sha256: canonical sorted JSON of all twelve actor identities, bodies, traits and skills, personal cash, the complete persisted WorldState (including *all* properties such as paid_flour_hunger_relief, public objects and world tick), explicit scenario parameters and provider fingerprints, each firm/worker role and active contract economics, source and facility locality, initial grain and regeneration, recipes, organization stock/treasury, notices and invited buyers. The matcher verifies that persisted world equals the in-memory world and recalculates hashes on comparison. Private cognition, memories, plans and relationships are matched by a one-way digest, not serialized into observer artifacts.
- raw_references: per-world organization, facility, employment contract and source identifiers for later receipt joins. Constructors use fresh UUIDs in each independently initialized run. This implementation establishes equality of normalized legal/economic *content*, not literal equality of those random primary key strings. Changing their generation is a separate system-design question.
- compare_fee_arms fails if anything other than the intervention differs; requires a declared versioned market tie policy and the initial normalized offer book.

Each firm begins with 2500 minor in explicitly funded capital, then transfers 100 minor to manager and 100 minor to worker, leaving 2300 minor in the treasury. Opening inventory is 20 grain per firm; source opening balance 6 units; no public food. These are auditable initial stocks, *not* salary, production revenue or free replenishment.

## Read-only downstream stages

After simulation, field harvest_committed_economic_stages / schema ace.paid_harvest_committed_stages.v1 reads committed SQLite receipts, not intentions. It separates persisted offers and acceptances; the scheduler separately reports manager refusal, worker refusal and authoritative denial. A completed harvest is matched to its accepted worker agreement, accepted action result, finite natural harvest and source event, including worker, source, organization, action and harvest IDs.

P0 must have a genuine nonmonetary accepted-service receipt but no payroll transaction. P20 must have precisely one 20-minor wage_payment and two signed ledger entries employer −20 / worker +20; 0/19 treasury cannot be bypassed. Production counts only completed orders with required labor; flour purchases count personally paid transactions; meals count the individual's recorded paid-flour consumption. A posted offer, proposed harvest, target capacity, consumer invitation or food plan counts for none of those later stages.

A stage sequence does NOT prove a one-to-one genealogy from an individual harvest stack to a particular consumed flour unit; the current material system does not preserve such an end-to-end unit ID. It also does not prove that wage 20 *caused* any one purchase or motivated any worker. Those claims require separate causal design or narrower linked material receipts.

## Tests, remaining blockers

The opt-in tests exercise P0/P20, H6/H12 parity, real q1/q2/q6 material service receipts, consent, 0/19 minor cash refusal, journal tampering and mismatch detection. Existing independent QA/integration suites additionally cover self-pay, locality, stale world, idempotent replay/restart and rollback. Full final-SHA CI must complete successfully for both Python 3.11 and 3.12; a skipped docs matrix is not a test.

Core #129 owns the strict 30-day persisted clock. Scenario day labels can cross day boundaries; do not report them as a compliant 30×86400s observation. Biology #130 owns the physical strain coefficient and body/gate contract. No global law or agent decision policy is changed here. No 80-world Research v3 series and no paid LLM calls are authorized.

## Identification control — stable public equal-price ties (issue #138)

The old v2 audit identified real UUID-derived ties in private household purchases, scripted demand fulfillment, and firms' offer repricing/listing decisions. A matching economic fixture did **not** establish a matched priority for equal-price offers. v3 supplies an **opt-in, versioned comparator**, not a claim that a DB copy has magically made future `uuid4` draws match. It does not alter default enterprise, household, clock, ledger, biology, or action authority.

Chosen prospective mechanism (review requested from Core #129 and Research PR #134): in P0/P20 six-firm studies only, sort public local offers by `(unit_price_minor, stable manager/firm slot, normalized listing idempotency key)`. Manager firm policy sorts its own offers by this public key and its own stock by `(resource, unit, quantity, reserved, available)`. Any unknown seller, duplicate tie key, or ambiguous own stock **fails closed**; the code never resolves a tie using `offer_id`, `stack_id`, or creation time. Household default policies and scripted fulfillment keep their historical sort outside the opt-in study. Imported resident/learned policies without a reviewed stable tie contract are rejected for this research scope.


## QA #132 corrections — selection and identification (pre-outcome)

The independent QA #132 HOLD found that v1 ignored non-harvest WorldState properties and non-initiative traits. v2 records the full persisted world, *all* traits/skills and a sanitized private-state commitment. The P0/P20 trial serializes every public input parameter except output path and offered fee into a policy fingerprint; injected providers must declare an explicit public `paired_policy_fingerprint()` instead of exposing arbitrary provider state, memory, prompts or credentials. A pre-offer mutation of `paid_flour_hunger_relief=0.85` to `0.10` is now an expected **failed match**, covered by a real store-level regression test. No fee-sensitive policy was introduced.

In the six-firm study only, `HouseholdDemandMarket.advance_buyer_needs(resident_ids=...)` now requires **exactly every persisted resident** (12), independently of `household_demand_notices`. H6/H12 still governs who may request and buy local food, not whose body accumulates ordinary hunger. The existing hunger rate, virtual-time remainder, material ownership and individual purchase/consumption gates are unchanged. Legacy studies without an explicit cohort keep their historical demand-notice selector; their past measurements must not be retroactively relabeled twelve-person physiology. Tests cover H6/H12 identical no-food body increments, no duplicate needs receipt, invalid incomplete population rollback and both P0/P20 day counters.

The v3 ordering resolves the specific UUID-dependent selector **conditionally on identical public pre-treatment listings**. Post-treatment supply/price/wealth and voluntary choices may diverge; v3 neither matches nor overwrites those outcomes. Matching cannot certify future exogenous stochastic streams of unreviewed providers or full 30-day time accounting (#129/#136). No 80-world Research v3 cohort or paid provider has been run; QA/Lead approval remains required.

### Prospective tests and admissible claim (#138)

- The persisted v3 manifest fingerprints `ace.paired_public_offer_order.v1`, the stable six manager slots, invitation/initiative ordering, all opening world/actor/legal/physical/ledger facts and the initial normalized offer book (which can be empty). The raw reference IDs remain attached for internal receipt joins only.
- `compare_pre_treatment_books` checks explicit **equal-price public seller priority** and fails on a changed price, availability, seller identity or normalized listing contract, independently of offer and stock UUID permutations. This does **not** claim a *future* offer exists before the relevant committed event.
- A duplicate indistinguishable listing/stock blocks paired validation rather than quietly choosing a random UUID. A real local multi-seller purchase test verifies money, stock, replay and restart through existing authoritative services. Existing P0/P20 tests cover signed 0/20 receipts and 0/19 minor denial, H6/H12 full body updates, and manager-worker consent.
- The `future_equal_price_offer_tie_break_parity_verified` field now refers strictly to **conditional deterministic tie-breaking given equivalent local offers**. `future_opportunity_stock_or_purchase_parity_claimed=false` remains mandatory. Neither is an experimental treatment effect or a Core/Research/Lead signoff.


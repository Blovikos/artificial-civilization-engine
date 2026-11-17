# Issue 131 — matched P0/P20 economic provenance (pre-outcome v1)

Baseline: main@7c1319e588bc2d973a4f271cf0efa5ed4b205a7b (2026-11-17).
Status: observer/test implementation only. Not Research v3 signoff; Core #129, Biology #130, QA #132 and Lead #128 decisions remain outstanding.

## Causal treatment boundary

For the same seed, H6 or H12 invitation stratum, rested/fatigued stratum and R0/R6 ecological stratum, the *offered harvest service fee* alone changes: P0 = 0 minor, P20 = 20 minor RUB. Both arms retain six managers, six separately consenting nonmanager workers, six active employment contracts, the same physical opportunities and local rights, six recipes, opening capital, wallets, inventory, and initial source capacity. H6 versus H12 eligibility and R0 versus R6 regeneration are distinct factors; never conceal them as P effects.

Crucially, NeedsAwareHarvestProvider.decide does not inspect offered_fee_minor. Its immediate harvest choice reads the individual's energy, hunger, initiative, own local stock, desired stock, and source availability. Therefore this policy has no *direct* 0/20 wage-motivation response. Later endogenous choices can differ because actual P20 cash transfers alter liquidity, work options, local purchases and health. Do not add a fee-sensitive provider after examining outcomes. Such a provider requires prospective Cognitive Scientist and Research signoff and separate preregistration.

## Pre-offer parity manifest

The read-only matched_pre_offer_manifest in app/experiments/paid_harvest_economic_audit.py runs after all six sources and opening assets exist, before any harvest offer. It writes paid-harvest-pre-offer.json and report field pre_offer_matching:

- schema ace.paired_harvest_pre_offer.v1; offered fee separate from hash.
- matching_sha256: canonical sorted JSON of all twelve actor identities, body/start locations, personal cash, world clock and physics, each firm/worker role and active contract economics, source and facility locality, initial grain and regeneration, recipes, organization stock/treasury, notices and invited buyers.
- raw_references: per-world organization, facility, employment contract and source identifiers for later receipt joins. Constructors use fresh UUIDs in each independently initialized run. This implementation establishes equality of normalized legal/economic *content*, not literal equality of those random primary key strings. Changing their generation is a separate system-design question.
- compare_fee_arms fails if anything other than the intervention differs.

Each firm begins with 2500 minor in explicitly funded capital, then transfers 100 minor to manager and 100 minor to worker, leaving 2300 minor in the treasury. Opening inventory is 20 grain per firm; source opening balance 6 units; no public food. These are auditable initial stocks, *not* salary, production revenue or free replenishment.

## Read-only downstream stages

After simulation, field harvest_committed_economic_stages / schema ace.paid_harvest_committed_stages.v1 reads committed SQLite receipts, not intentions. It separates persisted offers and acceptances; the scheduler separately reports manager refusal, worker refusal and authoritative denial. A completed harvest is matched to its accepted worker agreement, accepted action result, finite natural harvest and source event, including worker, source, organization, action and harvest IDs.

P0 must have a genuine nonmonetary accepted-service receipt but no payroll transaction. P20 must have precisely one 20-minor wage_payment and two signed ledger entries employer −20 / worker +20; 0/19 treasury cannot be bypassed. Production counts only completed orders with required labor; flour purchases count personally paid transactions; meals count the individual's recorded paid-flour consumption. A posted offer, proposed harvest, target capacity, consumer invitation or food plan counts for none of those later stages.

A stage sequence does NOT prove a one-to-one genealogy from an individual harvest stack to a particular consumed flour unit; the current material system does not preserve such an end-to-end unit ID. It also does not prove that wage 20 *caused* any one purchase or motivated any worker. Those claims require separate causal design or narrower linked material receipts.

## Tests, remaining blockers

The opt-in tests exercise P0/P20, H6/H12 parity, real q1/q2/q6 material service receipts, consent, 0/19 minor cash refusal, journal tampering and mismatch detection. Existing independent QA/integration suites additionally cover self-pay, locality, stale world, idempotent replay/restart and rollback. Full final-SHA CI must complete successfully for both Python 3.11 and 3.12; a skipped docs matrix is not a test.

Core #129 owns the strict 30-day persisted clock. Scenario day labels can cross day boundaries; do not report them as a compliant 30×86400s observation. Biology #130 owns the physical strain coefficient and body/gate contract. No global law or agent decision policy is changed here. No 80-world Research v3 series and no paid LLM calls are authorized.

## Identification caveat — random IDs can alter future equal-price ties

The normalized pre-offer hash is a necessary *economic baseline* equality, **not sufficient for randomized-world causal isolation**. Existing `AutonomousHouseholdScheduler` in `app/simulation/autonomous_households.py` chooses cheapest local flour by `(unit_price_minor, offer_id)` and `HouseholdDemandMarket.fill_day` uses the same price/offer-ID ordering. Independently initialized P0 and P20 worlds generate different firm, source, contract and future offer UUIDs. A future equal-price tie can therefore choose a different seller even with identical opening labor, stock and rights. The parity result explicitly marks `future_equal_price_offer_tie_break_parity_verified=false` and exposes whether the raw opening references are literally equal.

Before the Research v3 outcomes, Core/Research/Lead must decide prospectively how to control this: for example a paired clone of one authoritative *pre-offer* SQLite baseline into separate isolated worlds with a precisely versioned 0/20 trusted offer, or a separately approved deterministic stable tie-breaking contract. This PR deliberately does **not** change resident decision heuristics, UUID generation, Core storage or post-treatment markets to disguise the confound. Without this gate, describe results as conditional engineering contrasts rather than an identified isolated fee effect.

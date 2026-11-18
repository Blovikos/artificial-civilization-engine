# ACE — Economy B livelihood owner API v1 (Issue #211)

**Status:** owner implementation proposed; **not** a completed B dispatcher,
not a Biology body adapter, not a research result. Baseline:
main@40ce2c78199da860b7848e46c65bb5bae4aaee1a (2026-11-18).
**Consumer:** Core #212; **physical owner:** Biology #210.
**Version:** economy.b_livelihood_owner.v1.

## 1. Common writer and authority

Instantiate EconomyBLivelihoodOwnerV1(store) only in trusted Core code.
Every owner method accepting c runs inside the **existing Core BEGIN IMMEDIATE**.
No economy method ticks time, commits transactions, invents stock, changes needs
or picks voluntary actions.

Core ResidentActivityLifecycleV1 currently rejects harvest, eat and buy in
production. Core #212 must independently implement typed starts, local
observations and actor-private acceptance; do not waive its existing gate.
The owner requires the Core-stored active action, correct actor/world/kind,
actual positive start→end time and world head at ends_at.
A provider never supplies a mutable event actor, payroll amount or elapsed time.

## 2. Harvest → real materials + service pay (Economy owns cash)

1. Core invokes owner.install_schema(c) inside B migration only.
2. After Core authorizes an actor's accepted harvest intent but before
   it persists the start, invoke:

    authorize_harvest_start(c, start_world, start_actor, *,
        action_id, fingerprint, contract_id,
        request: TimedHarvestRequest, duration_seconds)
        -> PaidHarvestBindingV1

   Existing Biology TimedRenewableHarvestAuthority._inspect verifies a
   genuinely local finite source, workplace and physically allowable
   duration. Existing Economy HarvestCompensationEngine.resolve verifies
   manager offer plus separate worker acceptance, employment, rights and
   real cash. reserve_paid_action_in_transaction holds the exact positive
   agreed wage in reconciled organizational accounts without paying early.
   Pending B source quantities are counted so two B starts cannot reserve
   the same finite stock. Other extractors remain subject to finish checks.
3. Core advances virtual time and 12 passive bodies once. Within the SAME
   completion transaction, invoke:

    complete_harvest(c, start_world, start_actor, end_world, *,
        action_id) -> PaidHarvestCompletionV1

   start_world and start_actor are original Core-authoritative snapshots,
   not reconstructed from event JSON. SHA-256 start-state binding and active
   action fingerprint/actor/dates must reconcile. Biology's finite source
   adapter revalidates and creates owned stock; HarvestCompensationEngine
   produces one balanced wage ledger and receipt. Claim released only after
   actually consumed by payment. Any exception rolls back source, cash,
   body, time and receipts together.

   Biology #210 must apply physical exertion to the END actor; Economy does
   not reimplement or calibrate the physical law. Core must complete that
   paired effect before commit.
4. Core cancellation invokes cancel_harvest(c, world, *,
   action_id, fingerprint) and releases only the held wage. No payroll or
   material output.

Existing BiologyEconomyCompletionV1 still owns paid contracted production:
work records, actual input reservation, genuine output, conditional manager
fees and same-head wage-before-loan due. This PR does not replace it.

## 3. Listed flour → real paid personal purchase

**Additive opt-in `economy.b_local_purchase_duration.v1`** defines one
local unit of publicly listed flour bought over **exactly 300 virtual
seconds (5 minutes)**. Min=300, max=300 for v1; the authoritative source is
`B_BUY_DURATION_SECONDS` in
`app/simulation/b_livelihood_economy_v1.py`. This is an explicitly
chosen finite overhead for local quote, payment and collection, **not**
a calibrated physical observation, the instantaneous RC3 `_buy` slot,
Biology's 1800-second eating action, a provider duration, or another clock.
No world-property override; changing this B-only duration requires a
versioned owner rule and review.

**At accepted voluntary start, before Core inserts the active action:**

    authorize_purchase_start(c, start_world, start_actor, *,
        action_id, fingerprint, offer_id, duration_seconds=300)
        -> PaidLocalPurchaseStartV1

Within Core's existing `BEGIN IMMEDIATE`, require signed same-world buyer
and current co-location, reconciled active public offer (flour/units),
seller-owned local inventory, active seller facility and affordable unit
price in the buyer's currency. Persist
`economy_b_purchase_intents_v1`: immutable `world_id`, `action_id`,
`actor_id`, Core `fingerprint`, `offer_id`, `location_id`, exact UTC
`started_at`/`ends_at`, duration contract, and frozen public listing
including accepted unit price/currency/seller/stock. Core owns actual
time, actor consent, occupancy and all 12 passive bodies. There is **no**
stock hold, sale, wallet debit or guaranteed delivery at start.

**At the genuine due boundary, after the 300 positive elapsed seconds:**

    complete_purchase(c, end_world, end_actor, *, action_id, offer_id)
        -> PaidLocalPurchaseV1

Before paying, reconcile the still-active Core action to the exact frozen
fingerprint, offer, actor, location, start/end UTC and 300-second delta.
Recheck that the listing remains active at the same place, with seller
rights, available unencumbered stock, same seller/stack/currency and
**the same accepted unit price**. The seller can legally cancel, reprice
or sell to someone else while the buyer acts. A changed price, cancelled
listing or depleted stock fails closed with no money or material transfer;
the buyer may independently accept a *new* quote later. Do not force sale
on earlier acceptance, prevent lawful competing buyers or silently accept
even a lower changed price without new consent. On buyer cancellation,
`cancel_purchase(c, world, *, action_id, fingerprint)` changes only the
pending intent state; it creates no payment or stock movement. No
provider can supply a substitute `offer_id` or elapsed seconds.

Require an active same-world local flour/units listing. The existing
EnterpriseEngine.purchase with _connection=c enforces unencumbered wallet
money, seller stock, offer quantity and price; its money+stock+personal stack
transfer takes place inside Core's one SQL transaction. The owner checks
genuine double-entry ledger, buyer, seller, paid receipt and stock ID.
Competing last-unit purchases must fail naturally at settlement; a
priority order never guarantees inventory.

Idempotent same-action receipts bind purchase, transaction and received stack.
Changed actor or offer with the same action ID is rejected. Existing
public callers of EnterpriseEngine.purchase remain unchanged.

## 4. Bought → actually eaten stock, Biology owns nutrition

Following an accepted positive-time B eat completion, Core invokes:

    debit_eaten_food(c, end_world, end_actor, *, action_id, stack_id)
        -> EatenStockDebitV1

Require a real personally paid and carried flour/units portion, matching
same-world owner, current location, purchase and balanced ledger. Senior
material claims exclude the available portion. Debit exactly one unit
and persist action→purchase→stock→quantity=1 receipt. **Economy does not
credit hunger or change the body.** Biology #210 must perform nutrition
in the SAME Core transaction after the debit and before commit. Failure
after payment/material movement rolls back completely. Bought-only is not
counted as eaten, replay cannot eat twice.

The commerce unit fixture uses an explicitly auditable beginning stock
(not evidence of a completed renewable B supply loop). Core #212 with
Biology #210 must supply the integrated witness.

## 5. Independent experimental buyer order

Use order_local_buyer_opportunities_v1(c, world, location_id,
eligible_actor_ids), after Core has already determined lawful eligibility.

World property economy_b_buyer_order_experiment_v1:
- absent / manager_first: managers → workers → other eligible;
- worker_first: workers → managers → other eligible;
- any other value: reject.

Stable character-ID ties. This is a proposal-order-only, explicit opt-in
factor: no changes to inventory, offers, funds, preferences, refused
decisions, prices, thresholds or worker food entitlements.
Core never exposes another actor's wallet or observation to a provider.

## 6. Engineering and research gates

This owner-only PR tests buyer order, unsigned action denial, actual
paid purchase, separate owner-stock debit, competing last-unit buyers,
unaffordable and absent offers, idempotent receipt and SQL rollback.
Existing signed payroll tests cover paid production/loan ordering.

**Not yet certified:** live B accepted harvest→paid grain→real production
labor→listed flour→purchase→Biology-eaten body proof with full 12-body
elapsed-time accounting; no source, fatigue/hunger refusal, zero
treasury, remote/foreign ownership, competing B harvest source,
cancel/late finish, restarted replay, forged purchase/ledger/material,
SQL fault after eat material before Biology body, full 30-day waterfall.
These are integrated acceptance gates for Core #212 and Biology #210,
not excuses to weaken Core validators.

No forced harvest/work/sale/consumption, hidden subsidies, extra clock,
biology calibration, old RC3 fixture edits, speculative cohort or science
sustainability claim. Science freeze remains HOLD / NO-RUN.


## 7. Biology #210 signed food adapter alignment (PR #213)

Biology #210 signed biology.owned_food_eat.v1 at
https://github.com/Blovikos/artificial-civilization-engine/issues/210#issuecomment-6984084902.
The Economy owner supplies a **connection-bound original paid source** before
the active Core eat action is stored:

    authorize_eat_start(c, start_world, start_actor, *, action_id,
        fingerprint, stack_id, duration_seconds) -> OwnedFoodClaimV1

The returned .stack is a SQL/JSON-reconciled ResourceStack, and .purchase is
the unique paid EnterprisePurchase; Core passes both to Biology's pure
authorize_owned_food(world,actor,action_id,stack,purchase,active). The owner
records an eat claim and installs hard SQLite triggers against changing
reserved personal food even through old market/consume code. Core persists
the Biology reservation under its own CAS, in the same transaction as the
Economic claim. The exact signed duration defaults to 1800 virtual seconds
and remains owned by Biology, not a provider or Economics.

On real due, Economy debit_eaten_food now returns EatenStockDebitV1 with
the **exact fields** required by Biology TrustedOwnedFoodDebitV1:
world_id, action_id, actor_id, location_id, stack_id, purchase_id,
purchase_transaction_id, debit_receipt_id, resource_type='flour',
unit='units', consumed_units=1, quantity_before_units,
quantity_after_units and completed_at. Core may validate the returned
owner object into Biology's TrustedOwnedFoodDebitV1, then call
complete_owned_food with its persisted Biology reservation. Source rows
are deleted or reduced by one only after the matching owner's claim
switches to consumed within the transaction; all other active holds stay
protected. When cancelling, cancel_eat(c,world,action_id,fingerprint)
releases only the owner claim; Core/Biology close their separate
reservation with no food or body credit. No second writer.

This remains an **owner-signed proposed interface** until Core #212 and
independent QA validate the actual end-to-end writer.


## 8. P1 paid-food provenance correction (#221)

The original B buyer receipt **must** be independently reconciled against
`EnterprisePurchase` and its exact delivered personal `ResourceStack`
before authorizing or debiting edible stock. A changed purchase JSON
`received_stack_id` never turns unrelated unpaid food into paid food, even
when the original cash transaction/ledger remains balanced. This is stricter
validation of the same signed owner API, with no changed food/economic rates.
See [economy.b_paid_food_provenance.v1](ECONOMY_B_PAID_FOOD_PROVENANCE_V1.md)
for the signed origin proof, legacy compatibility, and adversarial controls.
Core #218 must import the separate owner patch and rerun unchanged QA #220;
owner-only green CI is not independent acceptance.

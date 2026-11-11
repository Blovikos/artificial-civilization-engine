# Reserve-aware commerce and personally owned food v1

## Purpose

The live fourteen-day Qwen/Gemma economy [43092709282](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43092709282) produced 26 and 15 authoritative domain-rejected attempts despite 28/28 schema-valid model replies from each. This stage eliminates a major *preventable* class of impossible listings and makes purchases of edible flour translate into physiological benefit.

## Locally visible company inventory

Every EnterpriseRequest now lists for each locally owned stock stack its actual gross quantity, real `reserved_quantity` and `available_quantity`. Reservations are computed using the **same authoritative reservation routine** that validates offer posting: active enterprise sale listings, production reservations and supported freight commitments. The visible set consists exclusively of the calling organization’s stocks at the manager's location; it does not read remote offers, private competitor stock, wallets or cognition.

A manager additionally receives `owned_active_offers` with offer ID, stock ID, type, outstanding quantity and current unit price at that locality. Only these own public listings can be cancelled or repriced by the corresponding manager. Both operations go through real transactional EnterpriseEngine methods:

- `cancel` releases the still-outstanding stock reservation and preserves inventory and money;
- `reprice` atomically changes the existing listing price **without** creating another offer or altering the remaining reservation;
- `list` still uses authoritative available quantity validation in `post_offer`.

Attempting to operate on another organization's offer (or a remote own offer) is rejected; cancellations and price changes append explicit auditable world events. The LLM still merely proposes strict typed actions, never mutating the world directly.

Stable non-sensitive error subcodes distinguish `stock_reserved`, `offer_not_owned`, `offer_inactive`, and invalid price/offer arguments from the generic `domain_rejection`. The experiment output can now attribute certain failures to these grounded categories rather than guessing from the last run. Not all domain failures are exhaustively classified yet.

## Household physiology and material accounting

The existing paid market delivers flour as an actual personally owned `ResourceStack`, not a free public food object. `HouseholdDemandMarket.consume_owned_flour` only acts if the actor is hungry (hunger >= 0.40), physically at the stock location, owns and carries a quantity of flour in `units`, and has not consumed purchased flour already that virtual day.

Inside **one SQLite immediate transaction**, ACE decrements/deletes exactly one owned stack unit, reduces hunger by 0.55, creates a uniqueness-constrained daily consumption record and appends an `action.executed` event. No other owner's food is accessible; replay after a restart cannot duplicate material reduction or physiological relief. This action is currently a domain service rather than an `ActionProposal` routed through SimulationEngine.step, and does **not** advance the world clock. Those limits are explicit.

The two-week scenario advances each registered buyer's **hunger only** by one elapsed virtual day using the configured NeedsEngine hunger rate. It deliberately does not invent sleep, drinking or energy replenishment; those other needs remain governed by their own action policies. It records an idempotent daily needs checkpoint and a causal `activity.completed` event with elapsed seconds. It is **scenario-controlled**, not independent household cognition, and currently advances hunger without an endogenous sleeping/drinking household policy.

Per-resource material audit uses:

```text
stock held by organizations + stock held by residents
  = opening total + documented production transformations
    - documented flour physically consumed
```

Consumption reduces physical goods on purpose, so a check that expects all produced flour to remain in stock would be wrong. Ledger conservation remains unchanged; food consumption does not mint or destroy money.

## Financial reporting

The report now also reconciles **all firms'** real sales, payroll, procurement and operating costs against the change in aggregate organizational treasury, explicitly reporting any other cash movement rather than silently calling it profit. These fields remain grounded in double-entry accounts and actual payroll, sales and procurement. The report labels `operating_cash_contribution_minor` as sales minus actual payroll, procurement and operating costs; it is **not accounting profit**. Initial raw-stock endowments still have no cost basis, and purchase prices cannot be assumed to equal inventory cost. There is no claim of audited gross margin, net income or renewable food sustainability.

## Regression coverage

- Real active offer and production reservations match the exposed `available_quantity`, with authoritative overlisting rejection.
- Managers may reprice, cancel and release their *own* inventory reservations; other company offers remain protected.
- A real paid buyer can eat only its personally purchased carried flour; exactly one unit is destroyed, body hunger falls, events persist, and replays after restart do nothing.
- The two-week offline trial checks actual wages, sales, physiological consumption and per-resource conservation while both worlds start from independently cloned copies of the same seed state.
- Python 3.11 and 3.12 GitHub Actions must both finish successfully before merge. No real paid RouterAI calls are needed or authorized for this correctness stage.

## Remaining work

Cost-basis-aware inventories, item-specific spoilage, autonomous individual household planning, paid food as normal SimulationEngine action with elapsed time, genuine energy/thirst/sleep choices, renewable food production and wider repeated-seed testing are still future work. Do not treat this bounded commerce experiment as a complete civilization economy.


## Paid food provenance validation

Consumption checks the immutable retail purchase record for the exact carried stack and buyer before decrementing food. Merely owned or scenario-provisioned flour does not count toward the *paid purchased food* experiment. Gifted or transferred food is not counted as paid food until explicit resource provenance across transfers is implemented. Both physiology snapshot updates use world and character keys together, avoiding implicit cross-world writes.

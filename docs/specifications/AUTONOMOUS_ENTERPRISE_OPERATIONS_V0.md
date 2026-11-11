# Autonomous Enterprise Operations v0

## Scope
This stage adds organization-owned stock offers, local procurement and customer purchases, balanced treasury settlement, audited operating costs, solvency assessment, cash-flow reporting, and optional provider-independent managerial decisions on world ticks. It builds on the existing employment/production integration.

## Local market and inventory invariants
- A current founder or manager posts an organization-owned resource stack for sale from an active facility, with integer unit price, total and remaining quantity.
- **Reservation conservation:** active sales offers and active production orders reserve stock against each other. Reserved goods cannot be double-listed or scheduled for production. Cancellation releases only the offer reservation.
- Buyers must be physically at the advertised location. Organization buyers require an active managerial actor and an active local receiving facility. Personal buyers require a matching currency wallet.
- Purchases may be partial. A purchase atomically deducts seller stock, creates the buyer's stock, updates the offer balance, debits the buyer account, credits the seller treasury, writes two balanced ledger entries, records the transaction and emits a sale event.
- No seller self-purchases, cross-world transfers, mixed currencies, or overdrafts. Replayed purchase keys return the same purchase, and conflicting reuses are rejected.
- Purchases of produced stock are enabled because outputs use ordinary organization resource stacks.
- Organization stock is distinguishable from personal carried inventory.

## Operating costs and financial reporting
- Authorized managers may pay explicit operating expenses to an **existing system account** (simulated external sink) with a non-empty reason. Expenses never mint or destroy currency; they are ordinary balanced ledger transfers.
- Expense keys are idempotent. Rejected or insufficient-funds operations leave both stock and balances unchanged.
- Cash-flow reports read the persisted economic ledger, categorize sales, procurement, wage payments, operating expenses, and other flows, and expose net recorded cash movement and current treasury balance.
- Reports are observational only: no hidden character memories or cognition are read.

## Liquidity and insolvency
- Managerial assessment persists a nonnegative reserve target. A treasury balance below the target changes active to insolvent; restoring sufficient funds can reactivate the organization.
- An insolvent enterprise can sell assets and be assessed for recovery but cannot procure new stock or incur discretionary operating expenses. Existing wage payments remain subject to ordinary payroll validation.
- This is a **policy-driven liquidity flag**, not a complete insolvency, creditors, contractual obligations, liquidation or bankruptcy model. The reserve target is a simulation policy, not an asserted real-world legal threshold.

## Autonomous provider boundary
- A replaceable provider receives organization ID/status, selected manager ID, currency, treasury balance, current location, organization stock (type/unit/count), local public offers, available local facilities and active order IDs.
- It does not receive private memories, goals, beliefs, relationships, unseen world resources, or workers' personal data.
- Provider choices are structured `list`, `buy`, `expense`, `assess` or `no_action` proposals. All changes go through the same authoritative services.
- The optional world-tick scheduler offers periodic opportunities to a present founder/manager, persists its last check, and records rejected or no-op outcomes. Its cadence uses virtual time, not wall time. Replays of listing, purchases and expenses are idempotent.

## Limitations
No remote trade logistics, transport, freight, credit, dynamic pricing, commercial contracts, taxes, debt claims, periodic automatic fixed-cost accrual, genuine enterprise bankruptcy, independent model inference or optimal economic strategy. Operating decisions are provider proposals; no policy guaranteeing profitability is scripted. Production staffing and worker action scheduling remain distinct optional systems.

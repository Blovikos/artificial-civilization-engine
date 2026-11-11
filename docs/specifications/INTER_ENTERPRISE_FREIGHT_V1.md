# Inter-Enterprise Remote Trade & Contracted Freight v1

## Purpose
Extend ACE's local enterprise market with explicitly negotiated remote business trade, bounded transport staffing, enforceable due dates and funds held in escrow. A successful transaction must conserve **money, inventory and contractual state** under failure, retry and restart.

## Agreement lifecycle
1. A real seller founder/manager physically present at a seller facility proposes terms to a named buyer organization and an independent carrier organization. The seller must know the entire proposed path through their own learned routes; every edge must exist in the authoritative map.
2. The agreement reserves an integer quantity of **unreserved** seller inventory. Sale listings, production orders, same-organization shipments and other remote agreements cannot claim this quantity again.
3. A buyer founder/manager physically present at the receiving facility explicitly accepts by transferring **goods price + carrier fee** from the organization's treasury into a dedicated, identifiable economic system escrow account. Escrow holds the full balance until settlement or refund.
4. A carrier worker with an active organization employment contract at the origin, and active carrier membership, must be present at origin and know the route. Dispatch withdraws committed source inventory into the in-transit agreement, records the worker assignment and due virtual arrival. Carrier staffing checks are authoritative: being named by a provider does not create employment.
5. On or after the virtual arrival, if the buyer facility remains active, one SQLite transaction materializes **buyer-owned** destination inventory, transfers the goods price from escrow to the seller treasury, transfers the freight fee to the carrier treasury, marks agreement delivered and writes a causal event. Re-running the handler cannot duplicate funds or goods.
6. Unaccepted offers expire and release inventory reservation after the acceptance deadline. Accepted but undispatched agreements default after their dispatch deadline; escrow is fully refunded to the buyer in the same transaction, source stock remains reserved until default resolves, and the agreement is recorded as defaulted.
7. In-transit orders are **not** automatically refunded or cancelled on an inactive destination: goods remain in transit until a safe delivery is possible. Later carrier penalties, rerouting and insurance are deliberately deferred.

## Guarantees and limits
- All participants must be active, distinct organizations in one world and currency, with explicit actor authority.
- No cross-world purchases, negative balances, unaudited transfers, remote omniscient market lookup or instant long-distance movement.
- Seller and carrier route knowledge are checked independently. Acceptance is by agreement ID, which the buyer must learn through scenario context or valid communication; there is no magical global offer list injected into individual cognition.
- Cash-flow reporting attributes the prepaid goods price to procurement while preserving freight fees and the single buyer debit. Escrow accounts may technically allow system-account overdraft, but exact reserved balance and owner are verified before any release.
- Carrier dispatch requires legitimate employment, but **does not yet simulate the driver's own movement, fuel, work-duration payroll or vehicle capacity**. Freight fees accrue to the carrier organization; wage accrual for individual employees remains governed by the existing work-action system. No claim of completed real-world logistics.
- This is a pre-funded contractual **goods delivery obligation**, not an unrestricted credit, debt, title, tax or bankruptcy legal framework.
- Remote agreements and route traversals are scenario/actor-proposed; no provider automatically invents external counterparties.
- The virtual-time scheduler can optionally settle freight when due. Regular simulation of people and enterprises stays independent of any LLM service.

## Validation
Regression coverage should establish: (a) buyer escrow debit exactly equals seller receipt + carrier receipt; (b) no delivery before arrival; (c) source + in-transit + destination quantities are conserved; (d) replays are idempotent; (e) seller stock cannot be double reserved; (f) unauthorized drivers and unknown routes fail; (g) insufficient treasury rejects acceptance with complete rollback; (h) deadline expiry refunds once; (i) destination outages delay delivery without losing cargo; (j) CI Python 3.11/3.12 green.

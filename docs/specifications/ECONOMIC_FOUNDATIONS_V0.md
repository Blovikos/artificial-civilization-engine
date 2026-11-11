# Economic Foundations v0

**Status:** Implemented experimental foundation  
**Scope:** Character wallets, integer-minor-unit balances, balanced ledger transfers, and location-bound offers for whole owned objects.

## Model

- An economic account belongs either to a character or to an explicitly designated system actor.
- Currency is a three-letter uppercase code (for example, USD); balances use integer minor units, never floating-point amounts.
- Character accounts cannot overdraw. System accounts may overdraw only when explicitly configured.
- Every monetary transaction has a unique idempotency key and two signed ledger entries: one debit and one credit. The entries must sum to zero.
- Account balances are cached state; the append-only ledger is the transaction history.
- Opening an account does not create money. Funding from a system account is an explicit, separately recorded operation.

## Local exchange

- A seller may publish an offer for a whole owned object.
- Offers are tied to the object's current location. A buyer must be co-located with the object and the offer.
- Buying debits the buyer, credits the seller, transfers object ownership, marks the offer sold, and records the economic event in one SQLite transaction.
- A repeated idempotency key returns the original transaction. A different key cannot buy an already sold offer.
- The seller must have a wallet in the same currency. The buyer must have sufficient funds.
- The v0 market API exposes offers by world and location. This is a local discovery primitive, not a complete perception or information-transmission model.

## Explicit limits

This is not yet a complete economy. It does not implement wages, employment contracts, production, firms, taxes, credit, banking policy, dynamic pricing, auctions, partial stack quantities, barter, theft, insolvency, or autonomous market discovery/negotiation. Offers sell whole WorldObject records. Initial money creation is not automatic; any future funding must be an explicit audited system operation.

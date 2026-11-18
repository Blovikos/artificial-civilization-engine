# economy.b_paid_food_provenance.v1 — Economist #221

**Status:** Economist P1 proposed correction; Core #218 and independent QA #219 remain HOLD pending import/retest.
**Base:** `main@40ce2c78`, owner PR #214 `593b39a5`. No additional schema, clock, price, wage, or nutrition changes.

## Authoritative paid-origin checks

`enterprise_purchases.purchase_json.received_stack_id` is mutable evidence, not independently trustworthy provenance. A genuine enterprise-sale transaction and balanced ledger prove a payment but not the identity of the delivered personal resource. At both eat authorization and actual stock debit, the owner now reconciles:

1. Indexed EnterprisePurchase world/offer/purchase/idempotency with its serialized record, real personal buyer, seller, original public offer and verified paid double-entry `enterprise_sale`.
2. B-only signed `economy_b_purchase_intents_v1` and persisted Core action: same actor/world/action/offer, location, fingerprint, completed intent, original listing terms and **300 elapsed UTC seconds**.
3. Original `economy_b_purchase_receipts_v1`: action-indexed, same actor/world/offer; receipt ID `economy:b-buy:<action_id>` and exact purchase ID, transaction ID, original delivered `ResourceStack.stack_id`, and amount. The purchase idempotency key `economy-b-buy:<action_id>` must match the action; missing/mismatched/duplicated receipt proof by purchase or stack fails closed.
4. Current personal ResourceStack with reconciled SQL/JSON world, owner, carry, location, flour/unit and available quantity; its immutable creation time matches purchase time and the current amount never exceeds original purchased quantity. Offer indexed seller/resource/unit/location identity must match, but its **current price, status, stock quantity** are not retrospectively compared with the original purchase. Personal carried food may move to a different location with its owner.

The B receipt is persisted by the same original buy settlement; it cannot be replaced with a claim in mutable purchase JSON. Non-B **legacy paid personal purchases** still follow pre-existing verified ledger/offer provenance without requiring a retroactive B receipt. If a purported legacy purchase conflicts with a B receipt, legacy fallback is denied. Old worlds do not require backfilled B receipts.

No extra sale, funding, resource, action time or nutrition credit is generated. Both eat-start and eat-debit run inside Core's single SQL transaction; denial does not debit stock or pay a seller. SQLite integrity errors are not converted to success. Version name describes stricter evidence requirements; existing owner public API and `economy.b_livelihood_owner.v1` signatures remain stable for Core.

## Regression and limits

Independent QA #219 / PR #220 deliberately changes **only** a valid `EnterprisePurchase.purchase_json.received_stack_id` to an unrelated unpaid carried flour stack while leaving the B receipt and authentic paid stack intact. The independent red test must remain unchanged and be rerun after Core imports this owner patch. Owner negatives additionally cover missing/duplicate/tampered receipts; SQL indexes, actor/world/offer/action/fingerprint/transaction/ledger, ownership, and corrupt schema; positives cover a genuine paid B source, replay, repricing and existing single-unit non-B paid stock.

This is relational inconsistency detection, not cryptographic integrity against an adversary who rewrites **all** tables, action history and receipts consistently. Owner-only CI is not independent Core integration or QA certification. Long-run hunger research remains HOLD.

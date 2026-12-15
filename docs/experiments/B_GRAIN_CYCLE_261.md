# Repeated paid grain and milling (#261)

Engineering fixture stacked on #260. Original retail arms unchanged.
Use the b_mill_retail_v1 entry point with --grain-pair in a fresh directory
for a separately authorized 30/90 study. Two worlds share 12 residents,
six mills, 10 kg opening grain and two opening retail portions per site,
100 minor per wallet, 2500 per treasury, one private bed and 150 L finite
water per person. No refill. These are scenario assumptions for review.

Four independent 1 kg plots per site open full. Compare 0 versus 1 kg
regeneration per plot per day capped at capacity. No day-zero bonus.
Midnight growth is a separate idempotent transaction at the committed
Core head before invitations, after previous-day snapshots. A single
driver handles all writes. Partial studies are not resumable.

Each 1 kg extraction needs a distinct paid, accepted 900 s service
(20 minor). Firms invite until they hold 10 kg. With at most two
portions left and 120 minor available, the manager can reorder the same
10 kg → 8 portion recipe for another 100 s shift. No credit or price
change. The supplier posts only after prior stock clears. Core and owners
revalidate and settle actions. The actor fixture adds private water, rest
and local harvest priorities. No preference or wage is inferred from results.

Inspect strict >0.9 UTC hunger, worker/manager differences, last ten days,
payroll, real paid debits, source and ledger balances. A repeat sale alone
cannot prove food security. Manager income of 20 per batch vs 50 per portion
is a likely distribution constraint. Seed labels do not imply independent
behavior. No owner signoff or scientific conclusion.

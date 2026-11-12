# Private paid-morning nutrition and economic recovery v1

## Aim

Close a timing disconnect between the existing earned-wage household market and morning bodily recovery, without minting food, money or simulated willingness. Under default semantics, independently purchased food is normally consumed immediately after the evening purchase, while morning rest decisions see only public food objects. The opt-in morning plan changes **when** privately owned paid flour is eaten, not its physical origin or amount.

## Actor-local decision flow

With `--paid-morning-care` (requires `--individual-households --individual-recovery --sequential-care`), the normal independent household buyer purchases only existing local flour offers with their own real wallet at the end of each day, but keeps it in individual inventory instead of consuming it immediately. Each following morning, before ordinary individual rest and work, that resident sees their own hunger, wallet, locally owned **provenance-verified paid** flour, and public local food offers. The replaceable household policy may decline or choose to eat; an affirmative decision delegates to `HouseholdDemandMarket.consume_owned_flour`, whose transactional provenance, hunger threshold, location, ownership and once-per-day food debit rules are unchanged. No food appears when the consumer owns no legitimate stack. Morning choice results are durably logged and replay-safe. Ordinary post-purchase eating remains the default.

The daily experiment's material consumption count includes real morning eating, with the existing source, production, purchase and financial conservation tests; new `paid_morning_meals` telemetry separates personal morning meals from the finite community food events. Morning nutritional relief occurs before the real-time sleep/rest scheduler and before the next voluntary work opportunity. It never issues production or wages by itself.

## Known limits and evidence

Paid-flour consumption already exists as a transactional, instantaneous in-world state change and does **not** currently advance global simulation time like `SimulationEngine.eat` for world objects. This release retains that explicit limitation rather than silently granting unaccounted time. No explicit illness or new food production is implemented. A 90-day matched zero-public-food comparison of default evening eating versus next-morning paid eating for scarcity/drought is required; changes in real orders and paid purchases must be measured rather than assumed. Stable provider-independent local household decisions, noncreation of physical stock/currency and genuine worker contracts remain release invariants.

# Private paid-morning nutrition and economic recovery v1

## Aim

Close a timing disconnect between the existing earned-wage household market and morning bodily recovery, without minting food, money or simulated willingness. Under default semantics, independently purchased food is normally consumed immediately after the evening purchase, while morning rest decisions see only public food objects. The opt-in morning plan changes **when** privately owned paid flour is eaten, not its physical origin or amount.

## Actor-local decision flow

With `--paid-morning-care` (requires `--individual-households --individual-recovery --sequential-care`), the normal independent household buyer purchases only existing local flour offers with their own real wallet at the end of each day, but keeps it in individual inventory instead of consuming it immediately. Each following day, after the already elapsed day's physiological hunger is accounted for and before paid work is offered, that resident sees their own hunger, wallet, locally owned **provenance-verified paid** flour, and public local food offers. The replaceable household policy may decline or choose to eat; an affirmative decision delegates to `HouseholdDemandMarket.consume_owned_flour`, whose transactional provenance, hunger threshold, location, ownership and once-per-day food debit rules are unchanged. No food appears when the consumer owns no legitimate stack. Morning choice results are durably logged and replay-safe. Ordinary post-purchase eating remains the default.

The daily experiment's material consumption count includes real morning eating, with the existing source, production, purchase and financial conservation tests; new `paid_morning_meals` telemetry separates personal morning meals from the finite community food events. Nutritional relief occurs **after** the day's ordinary rest decision and the daily hunger checkpoint but **before** the next voluntary work opportunity. This avoids immediately erasing the meal effect with the day's full hunger increment; the previously scheduled independent sleep action remains authoritative. It never issues production or wages by itself.

## Known limits and evidence

Paid-flour consumption already exists as a transactional, instantaneous in-world state change and does **not** currently advance global simulation time like `SimulationEngine.eat` for world objects. This release retains that explicit limitation rather than silently granting unaccounted time. No explicit illness or new food production is implemented. A 90-day matched zero-public-food comparison of default evening eating versus next-morning paid eating for scarcity/drought is required; changes in real orders and paid purchases must be measured rather than assumed. Stable provider-independent local household decisions, noncreation of physical stock/currency and genuine worker contracts remain release invariants.

## Verified two-seed 90-day result

[GitHub Actions #43138533215](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43138533215) passed Python 3.11 and 3.12, including two same-seed zero-public-food 90-day controlled comparisons. Under both seed 77 scarcity and seed 88 drought, original immediate post-purchase eating produced 3 actual production orders and 2 purchases, whereas storing bought flour until the next day's pre-shift bodily meal produced 6 orders and 5 purchases. Both treatments preserve actual cash, material stock accounting and a genuine resignation/replacement. No public food is introduced. This is partial causal work recovery in the specified setting, not proof of sustainable nutrition or a longer-run stable economy. [Analysis](../experiments/ANALYSIS_PAID_MORNING_NUTRITION_90DAY_V1.md).

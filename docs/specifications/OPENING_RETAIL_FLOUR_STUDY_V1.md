# Opening retail flour and purchase timing

The [seed-77 phase audit](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43380341042) found zero company flour before work on all 30 days. The five units that appeared after work sold on the same days. This experiment asks how a finite opening retail inventory affects that economy and whether it changes the effect of access before work.

Run `python -m app.experiments.opening_flour_study --output opening-flour --days 30 --seed 77` for four worlds. The two starting inventory levels are zero and six units per existing flour mill by default. Each level runs both afternoon-only and prework purchase schedules. The report records the stock effect at each schedule and the schedule effect at each stock level. The study can vary the treatment inventory from one to twelve units per mill.

The initial inventory is issued to each producing firm's local facility through the audited organization resource transaction before the opening material baseline. Managers choose whether and when to list through the existing enterprise provider and market engine. The first morning therefore starts without offers. Households spend only their own cash and consume only food obtained through the existing paid-food actions. Starting cash, wages, fatigue, public food (zero), prices and ecology are paired. Daily material reconciliation includes the opening endowment. The scenario does not replenish it.

The Actions workflow archives the factorial summary, matched comparisons and raw reports. Two-day integration tests exercise both timing schedules and verify the real inventory, funds and public-food controls. Effects describe the chosen seed and starting inventory, and can include later consequences of early sales, rest, or wages.

## Morning market outcomes and asking-price probe

The observer counts one outcome at the actual morning decision point for each scheduled resident. It records hunger below the shopping threshold, owned paid flour, no local offer, an unaffordable local offer, provider non-purchase or ineligible selection, market rejection, a completed purchase, or a replay checkpoint. The counters reconcile with the number of residents and actual new purchases. The afternoon-only arm leaves these counters empty because it has no morning decisions. An additional count records local gaps on mornings when the world snapshot had active offers. Sequential purchases can deplete stock after that snapshot.

The study can add `--lower-price-minor 25`, which runs two more stocked worlds with a lower starting ask and the two existing schedules. The standard ask is 95 minor RUB. The lower ask passes through normal manager policy, public demand ceilings and market settlement. Firms selling other goods keep their standard asking policy. It measures the effect of a lower starting quote policy in the stocked economy, including later effects on receipts and wages.

On pull requests, the offline workflow runs the six-world study for each of seeds 77 and 88 over 30 days. Reports include anonymous outcome counts by day, price contrasts for each timing schedule, and the original material and cash reconciliations.

## Shopping after payroll

The early market now distinguishes an empty RUB wallet from a positive balance below every visible local quote. With `--include-postpayroll`, the stocked cases add a third shopping schedule. Its early opportunity runs immediately after real work and payroll, before new listing decisions. It uses the same local offers, voluntary provider and daily purchase checkpoint as the existing early window. The original afternoon opportunity still runs. The morning meal stays before work, so flour acquired after payroll can feed the resident on a later morning.

This experiment varies shopping relative to payroll. Contract wages and management fees are paid through their existing authorities at their normal times. Work can change hunger, and the two windows can diverge over time in wallets and inventory. The reported differences describe the whole shopping schedule. On pull requests the stocked standard and low-price cases run the additional schedule on seeds 77 and 88.

## Opening household liquidity

With `--opening-wallet-minor 95`, each stocked price case adds a matched pair with 95 minor RUB allocated to each of the six participating residents before the opening audit. Each workplace treasury pays its own manager and worker from its existing opening balance. Balanced, idempotent transfers record this as a scenario opening allocation. The paired cases have identical total opening money, inventories, wage rules and zero public provisions. The allocation is a one-time scenario endowment and reduces firms' starting treasury liquidity by 190 minor RUB per workplace.

The paired comparison reports how the allocation changes the results within each price and shopping schedule. Prework counters record whether affordable local goods actually become purchases. As treasury liquidity changes along with household liquidity, differences include the effect of that redistribution on employer cash as well as household purchasing power.

## Earlier retail decisions and carried flour

With `--compare-early-listing`, the funded stocked cases gain another pair. Each flour firm's existing daily adaptive decision moves to before the morning shopping opportunity. It runs once per day under the same idempotency key and through the same enterprise authority. The manager still needs eligible own local inventory and public local demand, and the provider can decline or reprice. Other firms continue after work. In this schedule, flour newly produced after the morning decision can first be considered for listing the next morning. The study measures this change in the complete selling schedule, with funded wallets, quote policy, and starting flour held fixed.

For each simulated day the raw report records aggregate paid flour carried locally before shopping and at the household close, along with newly paid orders and actual consumption. These are participant snapshots. They are not a whole-world inventory balance and may differ across phases when the participating workforce changes. The existing global material reconciliation covers all holdings. No participant identifiers or private balances are exported in these measurements.

## Morning and afternoon flour decisions

With `--compare-two-listing-windows`, each funded early-listing pair gains a matched pair whose flour managers can also act after work. Each window has an independent idempotency key. Both use existing local stock, demand and treasury observations and the ordinary transaction authority. Newly produced flour can enter the afternoon market. Managers may also reprice or list previously owned stock, so the contrast measures a second selling opportunity across the whole schedule. The reports count successful listing or repricing decisions per window and continue to track paid purchases, consumption, work, and severe hunger.

## Afternoon listing of fresh output

The `--compare-fresh-flour-only` study adds a third flour listing schedule alongside morning-only decisions and unrestricted afternoon decisions. The afternoon provider considers only flour stacks that appeared during work and have a committed production record. The provider uses the existing firm quote policy and public local demand. It can list eligible unreserved output or decline. Morning listing still follows the usual policy. An afternoon listing passes through the ordinary transaction and stock-reservation checks.

Both price points and buying schedules retain the same opening cash allocation and stock. The comparison against morning-only measures adding fresh-output sales. The comparison against the unrestricted window measures restricting the afternoon opportunity to new output, including any later consequences for inventory, buying and work. Cross-run UUID tie-breaks can cause small differences.

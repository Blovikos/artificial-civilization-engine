# Voluntary local prework purchases and hunger trap v1

## Structural bottleneck

The matched 30-day physiology study confirms that initial fatigue reduces paid work,
but even without initial fatigue the local food economy eventually falls quiet.
One mechanical ordering gap was identified in the existing trial:

1. A resident's timed morning food action consumes **already personally paid** food.
2. The real employment shift happens before any new household shopping.
3. Existing local offers could be affordable in the morning, yet workers who
   own no food cannot purchase from those already posted offers until after the
   work shift that their hunger may prevent.

The former ordering is a valid baseline; it is not evidence that such goods
exist every morning. This stage adds an **opt-in** opportunity to buy from
*existing, accessible, already listed* firm stock **before** the shift and
then independently choose an authoritative time-consuming morning meal.

## Economic and physical authority

`AutonomousHouseholdScheduler.run_prework_paid_market` receives only the
requesting individual's own hunger, personal carried paid food, wallet and
physically local offers. It does not spend a model request if there is no
affordable local flour or no hunger. A resident can decline the purchase.

A selected purchase is performed using the existing
`EnterpriseEngine.purchase` authority, charging actual buyer cash and
moving already-reserved enterprise goods to personally owned, carried
inventory. It uses the **same deterministic purchase idempotency key and
`household_choice_outcomes` checkpoint** as afternoon shopping. An actor can
complete at most one purchase per virtual day across those opportunities.
A committed receipt recovered after an interrupted checkpoint is detected
before any new charge. Morning non-action/rejection does not eliminate the
resident's later independent shopping opportunity. No inventory, cash,
wage, debt, credit or free food is created.

The subsequent `run_morning_paid_meals` is the unchanged autonomous
`eat_owned_flour` action. The actor must independently choose to eat;
only verified paid personal inventory can be consumed. A successful meal
spends real world time and updates actual physiology for all participants
through `SimulationEngine.step`. There is no mandatory meal and no
automatic restoration of hunger, energy or employment eligibility.

The opt-in `prework_paid_market=True` requires individual households and
timed paid morning care. Legacy morning retention/afternoon trading remains
the default. All ordinary reports include the new flag and separately
account for prework paid orders and their genuine revenue within the
existing total paid orders/revenue (never double counting).

## Controlled longitudinal evaluation

`python -m app.experiments.prework_paid_food_study --output results --days 30 --seed 77`

Two physically and financially identical seeded environments run with
`initial_fatigue=True`, zero public food, finite ecology, actual private
work/harvest/food/recovery, real funded employer payroll and individual
manager cash reporting. The only intervention is availability of this
voluntary *already listed food* purchase opportunity before work.

The study measures prework versus all-day paid purchases, real wage-shift
completions, physiology refusals, first-thing morning paid meals, hungry
person-days, local listing scarcity and firm treasury. Every world must
conserve initial cash, report zero new funding and public food, reconcile
treasury bridges and preserve existing resource/food conservation audits.

The dedicated Ubuntu `ace-heavy` GitHub Actions workflow runs a genuine
30-day pair for relevant PR changes and offers optional 60/90-day variants.
The normal parallel fast and full Python 3.11/3.12 suites remain required.

## Limits

This is not free workplace feeding, firm responsibility for meals, loan
forgiveness or forced acceptance of a job. It cannot help if every seller
has run out of affordable local food; it may merely change timing. A
successful experiment in one seed is evidence about that intervention only,
not universal economic sustainability or proof of a single root cause.

## First real matched 30-day observation (seed 77)

The [completed offline Ubuntu run #43375681844](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43375681844) reported **zero morning purchases in both arms**, 5 paid orders, 6 completed work orders, 84 physiology-related work refusals, 169 severe-hunger person-days, 170 no-local-flour-offer opportunity person-days and 7,255 minor RUB of closing enterprise treasury. All treatment-minus-control metrics were exactly zero. The intervention is real and transactionally tested with an existing affordable local offer, but **did not activate in this scarce thirty-day world**. This supports investigating the scarcity and persistence of locally listed goods *at the time work begins*, rather than asserting that moving the purchase decision alone breaks the hunger-work trap. The result cannot distinguish lack of production, inventory reservation, seller offers or locality without more direct supply-flow evidence.

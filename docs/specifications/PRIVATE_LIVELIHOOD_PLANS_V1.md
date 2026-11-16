# Actor-private multi-domain livelihood plans v1

## Purpose and scope

ACE residents now have an **opt-in, deterministic, replay-safe daily plan**
in the renewable community experiment. A plan competes between pursuing paid
work, preparing privately for a foreseeable food-access gap, and preserving
recovery after firsthand rest. This joins previously separate first-hand
experience, hourly wages, bodily recovery, and local purchases. It does not
claim general-purpose reasoning, personality, arbitrary errors, or free-form
LLM goals.

## Personal provenance and plan persistence

`PrivateLivelihoodPlanner.plan_for(actor_id, local_day)` reads only the
specified world's persisted actor snapshot and that actor's own last
`resident_private_intentions` evidence memory. A work focus requires a
recorded firsthand **paid** memory backed by an actually committed payroll
transaction. A recovery focus requires a firsthand, recorded sleep outcome.
Intentions alone are never sufficient evidence. A plan generated on day D
accepts only evidence from previous days (up to three). Expired, unrelated,
cross-world, reported-only, or unauthenticated evidence cannot renew it.

In addition, the prework market may record that **this resident** was hungry,
carried no paid food, and saw **no local flour offer**. The observation uses
the existing world/actor/place/day-scoped deterministic memory ID.
Two observations in the preceding three virtual days at the same current
location may supersede the work/rest focus with a one-unit provisional
food-reserve plan. The plan can lead to an early purchase even when currently
sated, but only for a personally affordable, actually listed offer.
An earlier observation in another settlement cannot justify a purchase plan.

A daily plan snapshot is inserted once in a SQLite transaction under
`(world_id, actor_id, local_day)`, even for an unsupported (`none`) plan.
Reading it after process restart returns exactly the same decision context,
despite new evidence or different body state later on the same day. The new
plan starts at the next local-day boundary. Evidence IDs remain traceable, but
provider requests never receive another resident's private plan, wallet or
memories.

## Cross-domain arbitration

The plan is a *proposal policy*, never a direct state mutation:

- **Work:** A proven paid-work plan may reverse the baseline savings-only
  refusal for wallets within eight offered wages. It cannot override lack of
  location, inadequate energy, severe hunger or low initiative. A recovery
  plan may optionally decline otherwise safe work if the resident is moderately
  fatigued, provided no disciplinary warning compels attendance.
- **Recovery:** A proven recovery plan may choose a real sleep action at
  moderate fatigue (energy below 0.7, rather than the baseline 0.55).
  Visible food and severe hunger retain normal priority. This consumes real
  simulation time and uses the existing authoritative sleep action.
- **Food:** A proven local-shortage plan can purchase at most one actual unit
  in the early market even before current hunger; the market verifies the
  seller's local stock, buyer wallet, and daily idempotency key. Meals still
  need the usual separate authoritative consumption action.

The scenario runs physical recovery, local shopping, paid work and production
through their existing services. The daily post-settlement
`ResidentExperienceEngine.record_day` materializes **only committed** own
outcomes; yesterday's evidence may revise tomorrow's choices. Replaying
a day does not invent new wages, food, energy, or duplicated purchases.

## Experiment and falsification

Enable with `--learn-livelihood-plans` in
`python -m app.experiments.renewable_economy` using the opt-in individual
work, households, recovery, paid morning care, timed paid food, and early
market options. This mode uses deterministic offline providers; it is
mutually exclusive with the old paid-work-only learning and local-food-only
learning paths, a scripted household reserve policy, and an injected
resident provider. Incompatible modes fail fast.

Run `python -m app.experiments.livelihood_plan_study --seed 77 --days 30
--output private-livelihood-study` to compare matched reactive and planner
arms with the same startup assets, food supply and virtual-time authority.
The outputs contain paid purchases and meals, completed work, sleep, actual
work-plan overrides, verified memory counts, per-focus day counts, and
accounting checks. It is possible for the planner to cause **no** changes in a
given world; that is a measured negative outcome, not an implementation failure.

Regression tests exercise real wages, two witnessed local shortages followed
by a real idempotent purchase, real physical sleep, distinct actor beliefs
under otherwise identical opportunities, state reloading, stale plan expiry,
and a three-day audit of money and firm cash. These tests do not establish
that the chosen thresholds are human-realistic or that this policy will improve
long-run nutrition. The next milestone should run multiple seeds and shocks.

## Deferred psychology

Incorrect beliefs, ignoring well-founded advice, emotional biases, entrenched
preferences and repeated harmful decisions remain **future** projects. When
implemented, they should be individual causal mechanisms with bounded
knowledge, not global randomness that bypasses world authorization.

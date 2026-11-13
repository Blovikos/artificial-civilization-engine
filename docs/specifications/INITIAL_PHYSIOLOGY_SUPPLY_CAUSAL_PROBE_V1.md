# ACE initial-physiology → work → local food causal probe v1

## Evidence motivating this stage

The 30-day wage-food circulation study (seed 77; zero public food; no new
money) observed only five paid meals, six completed work orders, 84
physiology-associated work refusals and 170/180 actor purchase opportunities
with no local flour offer. Merely adding capital or enforcing labor attendance
would violate ACE economic causality or individual autonomy.

## New, real pre-work observations

`workforce_snapshot` is called after the morning's actual physiology,
hunger and paid-meal decisions, before any work offers are acted upon.
It counts actual hired workers in four mutually exclusive states:
hunger-only (hunger > 0.9), exhaustion-only (energy < 0.2), both, and
neither. These are observations, not decisions or force-work commands.
The separate work scheduler still classifies **actual refusals** and verifies
authoritative production, wages and working time.

The observer's `physiology_supply_chain` records day-ordered physical
capacity, issued opportunities, completed orders, genuinely harvested
resources, new seller offer actions and actual paid purchases. An offer
action is not the same as a local active food listing and a work offer
is not a completed shift.

No individual worker IDs, other people's wallets or hidden knowledge are
passed to resident, employer or LLM providers through this observer.

## Matched actual-world intervention

`python -m app.experiments.physiology_supply_study --output physiology-study --days 30 --seed 77`

The two worlds differ in only **initial fatigue**: one starts residents
unfatigued, the other uses the existing bounded initial fatigue configuration.
Both receive the same initial budgets, seed, jobs, ecology, zero public
pantry food and actual paid food market; all decisions and post-initial
physiology follow existing ACE authority. Paid work must still be voluntarily
accepted and physically possible; the study does not override bodily safety.
There are no additional free meals, salary transfers or artificial material
stocks.

For both arms, the observer checks actual money conservation, reconciled
enterprise cash bridges, no extra funding, no public food and the consistency
of work-order and real purchase counts. The experiment measures differences
in refused shifts, completed work, unavailable production, actual meals and
days without local flour listings.

Initial fatigue is a controlled input difference, not proof that any single
body threshold universally explains missing food. Later differences can
cascade via voluntary work, inventory, food access and real physiology.

## Ubuntu-only GitHub Actions

Routine CI is migrated to Ubuntu self-hosted `ace-vps` for focused fast
Python 3.11/3.12 and `ace-heavy` for full Python 3.11/3.12, independent
and concurrent per server, sequential between Python versions per server.
A separate offline 30-day matched physiology study runs on `ace-heavy`
when this stage changes; manual 60/90-day variants are available.

Other previously Windows-targeted research and stress workflows have also
been switched to Ubuntu labels and had Windows-specific PATH/PowerShell
bootstraps removed. No job targets the user laptop; no paid provider calls.

CI must actually finish green on both Python versions before merge.
An Ubuntu migration is confirmed only by the real job runner metadata.

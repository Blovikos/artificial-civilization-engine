# Transactional paid-food world time and voluntary after-meal recovery v1

## Problem

Paid household purchases already transfer money and locally produced flour with validated provenance. Earlier private consumption changed a person's hunger instantaneously, while eating a community-owned world object went through a true time-consuming `SimulationEngine.step`. This could grant a private meal without charging the inhabitants' global action time and physiological progression.

## Action authority

In the explicit `--paid-food-world-time` experiment mode (requiring `--paid-morning-care`), a household agent separately decides whether to eat an **already purchased, carried, local** unit of flour. That decision makes the new `eat_owned_flour` action proposal with a deterministic per-world/person/day action ID. The proposal never contains arbitrary wallet values or any untrusted supplied material balances.

`ActionExecutor` validates actor/world association, day, hunger and nonzero local purchased food stock. The food ledger and same paid-provenance lookup are verified again in `SQLiteStore.commit_step`. One atomic database transaction debits exactly one original paid resource stack; marks that character's daily flour consumption; records events, memory, result, and the new world/character snapshots. Every participant's biological time advances through the ordinary `SimulationEngine.step` algorithm. The default real duration is 1800 virtual seconds, configurable by a 1–86400-second world parameter. If any inventory debit or journal insertion fails, the **whole** step rolls back; the caller's clock is not advanced. Replays do not duplicate food, action time, or world events. Legacy immediate eating remains opt-in unaffected.

A second explicit `--paid-food-postmeal-rest` option permits another *independent* choice to sleep **after** the successful owned-food transaction and is allowed only for verified consumption recorded in the authoritative paid-food ledger. Rest uses its own stable action ID and another ordinary `SimulationEngine.step` with real elapsed duration, actor-private physiological input and durable replay checkpoint. Neither action gives wages, produces food, forces labor, or invents consumption.

## Experiments and limitations

The existing finite-pantry, individual wages, voluntary recruitment, and accounting audits run unchanged. Compare 90-day seed 77 scarcity (regeneration 1) and seed 88 drought (regeneration 0) with **zero public meals** on identical seed/control populations. Both groups use market-funded next-day eating; only the treatment pays real physical action time and offers post-meal voluntary sleep. Record real completed orders, paid purchases, timed meals, postmeal sleep, money/stock audits, and any changing work opportunities.

This version does not remove initial enterprise funding or create a long-term guaranteed dietary supply. A policy result, positive or negative, must be documented from completed Python 3.11/3.12 GitHub Actions. The new action uses the existing flour-specific paid-provenance authority; general food types, cooking and nutrition diversity are future work. The scenario's daily hunger checkpoint is still an experimental approximation rather than a multi-threaded continuous biological clock.

## CI policy

The workflow has a small, dedicated Python 3.11/3.12 `paid-food-fast` gate for new transactional unit tests and existing household/care regressions. Draft PRs run only fast checks. After marking a PR ready, its original full long-running 90-day matrix runs once; merging also validates the resulting `main`. Avoid repeatedly triggering the full economic simulation for minor test or documentation corrections.


## Crash recovery of observational morning receipts

The authoritative `eat_owned_flour` action result is the source of truth for a
timed paid meal. A process can stop after its stock debit, physiology, world
clock, and action result commit but before the separately stored
`household_morning_paid_meals` receipt. On replay, the scheduler first looks
up the deterministic action ID; if committed, it recreates the observational
receipt from the accepted/rejected result without making a new private decision
or requiring food that has already been consumed. The replay returns zero new
meals and does not advance world time again. A regression deliberately removes
the receipt after a successful meal and uses a provider that must never be called
to validate this recovery path.

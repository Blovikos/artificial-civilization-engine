# Own-firm, history-backed recovery strategy v1

## Purpose and authority

ACE already keeps authoritative enterprise cash-bridge reconciliations, immutable
daily own-firm cash closes, real loan-default restrictions, and authorized,
transactional managerial production pause/resume decisions. This stage connects
those existing mechanisms into an **opt-in, autonomous but bounded operating
strategy**. A firm can adjust its own asking quote, voluntarily stop starting
future production and later resume after a measured cash recovery. The strategy
makes proposals, never direct cash or physical changes.

## Private, causal information boundary

`OwnFirmRecoveryProvider` reads at most three **committed** consecutive
local-day closes for the same world and the same firm. It derives actual
per-period sales and operating cash movement by subtracting cumulative ledger
figures. The reports and financial signals have already passed the authoritative
cash-bridge audit when written. It never reads another enterprise's treasury,
private customer wallets, simulation-wide statistics or future outcomes.
It uses its own `EnterpriseRequest` to see whether the authorized manager
already paused production and whether a genuine credit default blocks it.

These are cash-flow observations, **not complete net profit**, legal solvency,
a prediction of sales, or evidence of future payroll obligations.

## Operating policy

- A non-defaulted, not-yet-paused firm proposes `pause_production` only when
  the last **two independently completed periods** each have negative
  operating net cash movement and the most recent close records cash pressure.
- A paused firm proposes `resume_production` only after the latest
  cash-pressure warning has cleared, both latest operating periods are
  nonnegative and there were actual sale receipts in the latest period.
- Otherwise, the existing `OwnCashAdaptiveProvider` continues to offer
  stock and reprice existing local offers against visible public demand.
  This remains possible during a pause or a genuine loan default. No credit
  or extra inventory is created.
- A debtor's apparent cash recovery does **not** override its unpaid default.
  The authoritative production controller must still permit every order.

Each chosen pause/resume passes through `EnterpriseEngine.decide` and
`ProductionContinuityEngine.set_paused`: only the real manager can authorize
it, keys are idempotent, world time is checked and state transitions are
committed transactionally. Existing production orders, payroll and debt
remain intact. A model provider can replace this conservative policy through
the existing interface without gaining new execution authority.

## Reproducible experiment

The new `--firm-crisis-management` switch requires
`--adaptive --firm-cash-discipline` and the built-in strategy.
It does not affect existing default experiments and cannot silently make paid
LLM calls. Example:

`python -m app.experiments.renewable_economy --output recovery-study --days 30 --adaptive --firm-cash-discipline --firm-crisis-management --individual-households --individual-work-and-harvest --individual-recovery --sequential-care --paid-morning-care --paid-food-world-time --finite-community-food --community-meals-per-location 0 --coordinated-labor-market`

The ordinary `firm_cash_history` remains available and the report adds
`firm_crisis_management` and a bounded `firm_crisis_actions` audit list
(day, firm, pause state, revision). Real transactions, wages, loan receipts
and finite ecological inputs retain the preexisting authoritative audits.

Offline unit checks use synthetic *previously closed* firm signals to
exercise the policy's state transitions without pretending to perform real
cash movements. A separate genuine four-day wage-to-food simulation checks
cash conservation and actual settlement. These tests do **not** establish that
the whole simulated economy will always recover, nor do they constitute a
real paid LLM inference test.

## Limits

This is a deliberately conservative policy rather than a legal insolvency
procedure or a general business optimizer. It does not cancel existing jobs,
seize assets, dismiss employees, erase debts, compel customers to buy, or
claim that a positive operating cash period implies profitability. LLM
enterprise decisions remain an independent, optional provider choice.
Python 3.11/3.12 fast and full GitHub Actions on the two VPS runners must
complete successfully before merge.

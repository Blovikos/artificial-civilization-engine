# Six-firm transactional economic time adapter (Issue #141)

**Status:** opt-in integration candidate, not a Research v3 cohort authorization. Dependency stack: Core #139 at 8ea2553 on Core #136, Economist #140 at 9b34cc7 on #135, base main 7c1319e.

## Authority

The real \`renewable_trial(transactional_world_time_setup=True)\` builds six firms, six real contracts, twelve bodies, natural sources, initial ledger-funded wallets and the #140 explicit public offer ordering policy. It returns a persisted fixture **before** the historical scripted day loop; it cannot turn that loop's direct calendar writes or \`advance_buyer_needs\` into a certified causal clock. No 80-world evaluation is started.

Only the trusted scheduler after determining **no eligible voluntary action** may authorize a quiet interval. \`WorldSimulationScheduler.run_quiet_interval\` delegates to Core \`CoreWorldIntervalEngine\`. Its \`BEGIN IMMEDIATE\` validates the persisted 12-body/world CAS, clips to the earliest due, UTC midnight, cutoff and 3600 seconds. Inside that same writer the end world snapshot is staged before \`settle_elapsed\` and all effects, bodies, events and receipts commit or roll back together. The caller's world/character objects update only after commit.

## Deterministic events

The adapter enumerates active general production progress (reserved stock -> output only upon actual completed order), organizational shipment arrival, freight arrival/escrow or strict post-deadline cancellation/refund, loan installments/default or strict post-expiry cancellation, and finite renewable-source day checkpoints. It sorts pending events by UTC time, service kind and immutable record ID and uses existing domain validators/receipts within the same connection. At a common boundary it dispatches production progress, shipment delivery, freight, finance, then renewable checkpoint; a next-interval market decision can observe resulting stock/cash. The six firms' **labor-gated** organization production needs real worker contributions and is never completed by idle seconds. No wage, resident labor, offer or purchase is fabricated. Post-event equal-price buying uses #140 \`PairedMarketOrder\`, only for genuine later voluntary purchases.

The 900-second example uses an authorized manager shipping two units of audited initial stock along a known real exit at configured 900 seconds/edge. A 3600-second quiet request commits 900 seconds, delivers exactly one received stack and one shipment event and changes zero money. Core holds all twelve bodies and receipt IDs. Replay of interval ID returns the identical receipt without new stock, time or events; a fault after the delivery SQL rolls the entire transaction back.

The adapter fails closed for unknown or omitted active services, missing trusted quiet attestation, legacy household daily-needs time writes, foreign worlds, overdue events, and invalid ecological day sequences. Market invitations, active offers and unexecuted worker decisions are **opportunities**, not preauthorized market transactions.

## Limits

This is integration evidence, not a claimed 30-day completed six-firm v3 run. Clock-active services must be explicitly inventoried when new domains are installed. A time action following a quiet interval still needs Core action preflight; no post-commit economic scheduler is permitted in opt-in mode. The historical non-v3 scheduling path is preserved. Research, Biology, Core and QA approvals remain independent gates.


## Core #144: event-first action boundary and recoverable due-at-head (amendment)

**Input baseline:** #142 at `8248f9b6fe29c4a810adecd074129511f511166b`.
The old `CoreWorldIntervalEngine` bounded quiet intervals only. Source-level and
real Python 3.12 Actions regression on `ecbf03d` demonstrated sixteen committed
60-second denials advancing to virtual 00:16:00 while a 00:15:00 shipment
remained in transit (1 failed, 110 passed; run 44234100798).

For the six-firm fixture the persisted world now opts into
`v3_transactional_domain_time_v1 = ace.six_firm_transactional_time.v1`.
Every `SimulationEngine.step`, including rejected/malformed harvest and direct
work/meal/care/movement/exercise, must be supplied that exact Core-validated
same-connection hook. Absence, different world/DB, or different contract
version fails closed under `BEGIN IMMEDIATE`. Other v3 fixtures without this
explicit economic marker retain their existing non-economic contract.

After **full persisted world + twelve resident CAS** and independent duplicate
action check, Core queries the Economist next-due queue under that writer.
`due <= start` blocks the new action until event-first head recovery.
`start < due < action_end` blocks the entire requested action (no shortened
duration, no earned seconds, no material, no new receipt). `due == action_end`
is allowed: Core stages the final world clock, applies the action's validated
material/accounting effects, and invokes Economist `settle_elapsed` on the
*same* SQLite connection; domain order remains production → shipping →
freight → loans → renewable. All actions settle elapsed economic progress,
even when there is no immediate due event. A remaining due at end aborts.
The new `core_action_time_settlements_v1` action-ID ledger records interval
start/end/duration and ordered domain event IDs in the same transaction.
Action result replay cannot trigger a second settlement.

`WorldSimulationScheduler.run_due_events` exposes Core
`drain_due_at_head`: after persisted CAS it invokes the same Economist
adapter with **zero elapsed seconds** only when `next_due == head`, stores a
`core_world_due_drains_v1` receipt, and changes no tick, world time or body.
It does not require an action-free/quiet attestation: a due event is an
obligation. SQLite restart and identical repeated drain return the durable
receipt. An event strictly *past* head is not backdated; incompatible
historical overrun is BLOCKED until explicitly repaired/audited. A new due at
an already recorded head is blocked rather than silently double-settled.

Schema migration is additive (`initialize()` uses CREATE TABLE IF NOT EXISTS)
with no rewrite of legacy snapshots, harvest ledgers or existing action results.
The old default scheduler, quiet attestation boundary and Research prospective
dispatch remain unchanged; **this does not authorize a cohort run**. New
economic-event services require Economist agreement and a new reviewed adapter
version. No pretend production, salaries, sleep, food or actor decisions are
introduced.

Action replay safety: `core_v3_economic_action_identities_v1` stores a
SHA-256 of the canonical actor/world/action-type/typed-parameters envelope,
excluding provider rationale and request wall time. Identical ID/payload
returns the same durable action result; a changed payload fails closed before
any extra clock, body or domain effect. A missing identity on an economic
opt-in replay is not assumed to be a match.


## Economist #147 — guarded general production elapsed intervals (stacked on #146)

`ProductionEngine.advance_world` is a legacy public entry point: a new
`idempotency_key` alone does not prove new world time. On worlds explicitly
opted into v3 **with a versioned economic domain time adapter**, production
progress now requires a short-lived process-local Core writer claim bound to
the identical SQLite connection, world ID, staged end UTC, elapsed seconds and
`world-interval:<Core interval ID>` key. Core installs and clears this claim
around domain settlement for committed actions, quiet time and zero-second
head-drain recovery; it cannot survive restart or authorize a second call.
A standalone caller, including one supplying `_connection` and a fresh key,
is rejected before stock, progress, output or events are modified. This is
an in-process domain integration authority boundary, not a security sandbox
against arbitrary code execution in Core. No new clock or persistence ledger
is introduced; legacy non-opted-in production remains unchanged.

A 1800-second general production order must advance from 0 -> 900 -> 1800
only across **two distinct** Core-committed 900-second intervals. Its 10
reserved material units yield 8 output units exactly once; repeating the
earlier action or calling direct advancement at the same virtual time adds
zero. Core action/quiet receipts establish elapsed-time provenance and their
existing CAS/replay semantics; the production-advances table remains a
secondary idempotency defense, not the source of elapsed-time authority.

At an exact 900-second due tie, arrival moves **real** sold inventory from
carrier custody to buyer stock and releases already funded escrow to seller
and carrier, followed by the loan's real installment using existing debit
and credit entries. Money/stock events, due-head zero-time restart recovery
and SQLite rollback are verified as economic receipts, not hypothetical
scheduler intentions. An injected exception after the loan SQL must also
undo freight delivery, payments, all twelve bodies and action/time receipts.
Labor-dependent organization production is still work-gated, not progressed
by this elapsed timer.

This contract remains a prospective opt-in integration candidate: no
automatic worker choice, customer purchase, quiet-attestation approval,
30-day study, or cohort run is implied by passing these tests.

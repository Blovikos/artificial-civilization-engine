# Economist #186 — atomic paid-action cash and material claims, writer API V1

> **#194 P1 addendum:** managers now require an authoritative V1 order-starter SQL binding and verified event consistency. Use [`AUTHORITATIVE_PRODUCTION_STARTER_V1.md`](AUTHORITATIVE_PRODUCTION_STARTER_V1.md); a caller-selected `starter_manager_id` from mutable `world_events.event_json` alone must **never** authorize a fee. Core #178 requires an integration update; see typed same-connection API.


**State:** owner implementation candidate; Core #178 / PR #184 integration and independent QA still **HOLD**. Base main `dc132c3285b065a96fc47d2e2625f143c475aac5`; signed prior policy is [#182](https://github.com/Blovikos/artificial-civilization-engine/pull/182). This is additive; no legacy snapshot is silently migrated or worker compelled to act.

## Financial and physical contracts

* A cash claim is `(world_id, action_id, fingerprint, contract_id, worker_id, organization_id, debit_account_id, credit_account_id, amount_minor, currency, starts_at, ends_at, kind, state)`. It is not a transfer and creates **zero** ledger entries. A successful start requires signed active employment, the actual worker at the workplace, treasury/wallet SQL+JSON ownership and the signed ledger. Wages use exactly `floor(hourly_wage_minor * (prior_accrued_seconds+duration_seconds) / 3600) - prior_paid_minor`. Harvest has a separate accepted specific manager/worker/source agreement and its signed fee, never an invented production wage.
* Every debit of `economic_accounts` is protected by SQLite trigger: `NEW.balance_minor >= SUM(active action claims)`. Credit disbursement, loan repayment/default, purchases, freight escrow, expenses, ordinary wages and conditional management pay run through existing domain authorizers and cannot spend active claims. The two existing economic payment services also check *available* before posting. Discrete due encountering only pledged funds fails as insufficient and the existing loan engine records real `DEFAULTED` without forgiving principal.
* Organization/personal material claims store authoritative `(world, action, owner kind, stack, quantity, state)`, separately from existing active production, offer and freight commitments. Owner, source world, material JSON/SQL provenance and available quantity are validated on start. Stock SQL update/delete guards prevent spending, moving or changing owner of active claims. Production, enterprise offers and freight offers include the new quantities in their existing admission checks. Claims on resources already reserved by prior orders are **not** double-allocated.
* Per-worker active claim is unique within the world; action identity/fingerprint immutable on replay. Claims survive SQLite restart. A reject/cancel releases exactly once, with no wage/output/manager credit. Completion consumes the exact reserved cash **before** its audited wage debit in one transaction; the domain writer closes material reservations in that same completion boundary. Any error rolls back claim state, both legs of the ledger, work/material receipts and Core's all-12 CAS together.
* Same-head competition is a **batch** under the single Core writer, ordered by `(starts_at, worker_id, contract_id)` for otherwise-equal opportunities; UUIDs do not choose winners. A standalone call cannot preempt a previously committed independent start; Core must group requests for a single boundary. Claims do not make unpaid actions, zero-wage sessions or overdrafts payable.

## Core #178 exact ownership/writer handoff

All functions below accept a **caller-owned** `sqlite3.Connection` already in `BEGIN IMMEDIATE`. None opens/commits a new transaction or changes clock/physiology. The Core dispatcher must first validate one-world/all12 snapshot CAS, actor consent/occupancy and capacity. It is responsible for correct time boundaries and domain-specific physical receipts; don't allow raw character policy to call these writers.

```python
from app.simulation.economic_reservations import (
    MaterialClaim, reserve_paid_action_in_transaction,
    reserve_paid_actions_batch_in_transaction,
    available_cash_in_transaction, consume_cash_claim_in_transaction,
    release_action_claim_in_transaction,
)
from app.simulation.employment import record_work_in_transaction
from app.simulation.manager_writer import settle_verified_manager_service_in_transaction

# At accepted zero-time work/harvest start (after trusted Core authorize):
claim = reserve_paid_action_in_transaction(
    c, world_id=world.world_id, action_id=action_id, fingerprint=fingerprint,
    contract_id=contract_id, worker_id=actor_id, starts_at=world.simulation_time,
    duration_seconds=duration_seconds, kind="work", materials=(),
)
# For harvest specify kind="harvest", service_agreement_id=<accepted service ID>.
# For simultaneous starts use reserve_paid_actions_batch_in_transaction(c, starts=tuple(dict(...), ...)).
# If no payable claim, do not admit a paid action.

# After completed paid work at u, same c; idempotency_key MUST equal action_id:
record = record_work_in_transaction(
    store, c, contract_id, actor_id, duration_seconds, u, action_id,
    reservation_action_id=action_id, reservation_fingerprint=fingerprint,
)
# Caller then verifies/records physical production and paid-order attribution.
# Completed manager order is settled in the SAME c, not via pay_completed_order():
fee = settle_verified_manager_service_in_transaction(
    store, c, order_id=order_id, manager_id=starter_manager_id,
    occurred_at=u, fee_minor=configured_existing_fee_minor,
)
# fee.paid false => durable fee.reason (e.g. insufficient_unreserved_cash).
# Finally release_action_claim_in_transaction(..., outcome="complete", at=u).
# Only *after* completed, funded actions: existing finance.advance_world(...,_connection=c).
# Cancellation: release_action_claim_in_transaction(..., outcome="cancel", at=u).
```

The reservation writer validates authority, not physical elapsed time, by itself. Core must tie its own `core_activity_actions_v1` immutable fingerprint and world/body CAS to the same `action_id`; never pass an adapter-invented fingerprint. Caller validates Core terminal state before cancelling or releasing. A claim alone is *not* permission to pay without completed work. For physical materials, claim release immediately before validated consumption and the corresponding physical receipt must be one rollback-able boundary; never commit a standalone consume call.

## Tie and negative proof

At instant `u`, (1) physical/continuous `[t,u)` once; (2) previously accepted fully funded action completions, payroll/consumption and conditional management fees; (3) due shipment/freight/loan/renewal; (4) new opportunities. Treasury **100**, active wage reserve **100**, due loan **100**: paid wage **100**, free cash **0**, loan **DEFAULTED** with creditor **0**, remaining liability **100**, optional manager fee explicit `insufficient_unreserved_cash`. With 200 and two competing 100 wages, both may be admitted; with 100 only stable first.

Owner tests cover replay/changed fingerprint, double reservation, material guard, cross-world IDs, free cash expenditure, SQL rollback, actual worker ledger and production, conditional manager receipt and 100/100/100 loan default. These are domain unit/integration checks, not Core all12/biology certification. Full-B activation remains blocked until Core PR #184, Biology #181 and QA signoff, final SHA CI 3.11/3.12 and bounded independent evidence. Scientific RC3 80-world cohort remains HOLD / NO-RUN.

## QA #189 E1 closure — manager payroll evidence and material locality

The manager writer no longer treats `production_payroll_attributions.paid_minor`
as an authorization. Every contribution used for fee eligibility must match a
real SQL+JSON `work_records` row, an originating contract/job (including
worker, employer organization, wallet and location), a same-worker/same-time
physical labor contribution, a `wage_payment` economic transaction with the
correct idempotency key, and exactly two correctly signed ledger entries for
the company treasury and worker wallet. A missing or inconsistent link makes
the entire order's attributable paid wages unverified, yielding the immutable
`paid=False, reason=unverified_paid_labor` result. No new fee obligation,
treasury subsidy or after-commit transfer is introduced.

At paid-action start and reserved payroll completion, employment SQL columns
(world, job, employer, worker, status) must match its JSON and the job's
original organization, payer, location, currency, wage and schedule.
Organizational and personal material reservations are strictly local to the
worker's contracted workplace, with personal location, carried flag and type
also reconciled against SQL. Replays with different material quantities or
stacks are rejected. No Core clock, Biology resource laws or historical
research inputs are changed.

This verifies SQL/ledger provenance under the trusted writer; it is **not**
cryptographic attestation against a malicious principal with arbitrary
permission to rewrite every economic source row and transaction. Existing
legacy `VerifiedManagerServicePay.pay_completed_order` is not part of Core B
and remains a separate integration boundary requiring review before use.

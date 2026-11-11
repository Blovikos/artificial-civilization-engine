# Employment & Labor Foundations v0

> **Implementation note:** This document describes the initial autonomous labor layer. Work is now also executed through the authoritative simulation action pipeline, with recurring shifts, attendance, breaks, bounded overtime, and atomic payroll/time progression. For current behavior and limitations, see [Labor Time, Shifts & Attendance v0](LABOR_TIME_SHIFTS_ATTENDANCE_V0.md).

**Status:** Implemented experimental foundation  
**Scope:** Local job postings, voluntary applications, skill requirements, employer decisions, employment contracts, explicit work records, and funded payroll.

## Job postings

A character can publish a vacancy at their current valid world location. The posting is tied to:
- the employer character and their character wallet;
- a concrete workplace location;
- title and description;
- integer hourly wage in minor currency units and one currency;
- available positions;
- optional minimum skill levels in the worker's explicit skill map.

Posting a job does not create money or reserve the employer's funds. Payroll is paid only when work is recorded and sufficient funds exist.

## Applications and hiring

- Applicants must be physically present at the workplace when applying.
- Applications are explicit and persistent.
- Only the posting employer can accept or decline an application.
- Hiring requires the applicant to be at the workplace, have a wallet in the job currency, and meet every declared minimum skill level.
- Accepted applications create a persistent contract and consume one vacancy in the same SQLite transaction.
- A posting closes when all positions have been filled.
- A character cannot employ themselves.
- A worker may hold contracts with different employers; this version does not model overlapping schedules or exclusive employment.

## Work records and payroll

Work is recorded through the explicit `EmploymentEngine.record_work` API. The worker must hold an active contract and be physically present at its workplace. Each work record is limited to 24 hours.

Wages use integer minor units. The amount due is calculated cumulatively:

`total_due = floor(hourly_wage_minor * accrued_work_seconds / 3600)`

The new payment is the difference between cumulative due and amounts already paid. This avoids losing fractional-hour accrual at every shift boundary.

For each recorded work session, the contract's accrued time, employer and worker balances, balanced double-entry ledger entries, payroll transaction, work record, and events are committed in one SQLite transaction. If the employer cannot cover the payment, the entire work record and payroll update roll back. Work and payroll requests are idempotent.

## Termination

Either employer or worker may terminate an active contract. A terminated contract cannot accept additional work. Previously recorded work and paid wages remain in the ledger.

## Current boundaries

- Skills are explicit scenario/character data. There is no automatic learning, training, qualification decay, or skill inference yet.
- Job discovery is currently a local query/API, not an autonomous labor-market search behavior.
- Applications and employer decisions are explicit service calls; no cognitive provider is yet making those choices autonomously.
- Work recording is an explicit API, not yet a validated `work` action in the inhabitant decision loop.
- No shifts, attendance schedules, overtime, leave, taxes, benefits, contracts with organizations, collective bargaining, unemployment benefits, or labor law.
- A job posting's positions count records accepted hires; terminating a contract does not automatically reopen the posting.
- Payroll is paid as work is recorded, not on a calendar payroll cycle.

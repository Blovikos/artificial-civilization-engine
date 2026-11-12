# Enterprise production continuity, manager restraint and recovery v1

## Motivation and authority

ACE has actual prefunded enterprise credit, defaulted contracts, owner-only
cash closes and borrower-specific trading restrictions. This stage makes a
**real default constrain expansion of new production**, and lets an authorized
manager voluntarily pause or resume newly ordered production without
inventing a bankruptcy court, destroying inventory or ending ongoing workers'
rights. This is economic operations management, not a legal insolvency regime.

## Effective operating status

`ProductionContinuityEngine.status(world_id, organization_id, at)` returns
only the named firm's own policy:
- `manager_paused`: its latest persisted, manager-authorized decision;
- `blocked_by_default`: whether an existing own *borrower* contract remains
  genuinely defaulted and unpaid in the authoritative loan ledger;
- `new_orders_allowed`: both are false and the organization is ACTIVE;
- `revision`: monotonic revision only when the manager changes pause state.

This requires neither global economic observations nor foreign wallets.
The decision context `EnterpriseRequest.own_production_continuity` contains
these fields without other organizations' secrets. Its existing
`own_debt_exposure` keeps contractual default provenance separate from
cash-pressure signals; a low cash balance by itself is **not** insolvency.

## Transaction semantics and voluntary control

Authorized `EnterpriseDecision` providers may propose
`pause_production` / `resume_production` plus an optional bounded reason.
`EnterpriseEngine.decide` delegates to a single transactional service
with owner/manager checks, exact authoritative virtual time, replay-safe
idempotency keys and a durable policy row. The manager cannot override
a committed unpaid loan default simply by resuming.

`OrganizationEngine.start_production` consults the policy and default
**inside the same SQLite IMMEDIATE transaction** that reserves inventory
and creates an order. Exact replay of a previously committed start still
returns the original order, before testing a newly imposed freeze.
New production never reserves stock during a freeze. Existing orders,
work/payroll already authorized, ordinary stock listings, legitimate sales,
existing financial debt and loan repayment are **not** cancelled or written
off. The manager can explicitly cancel an existing order through the
previously established transaction, releasing its reservations normally.
A borrower regaining credit good standing through actual paid installments
may restart new orders unless its manager keeps the voluntary pause active.

The deterministic production policy is unchanged for non-defaulted firms:
an uninitialized control table is treated as no voluntary pause, and normal
start-production invariants continue to govern orders. Model providers are
advisory, never receive authority to settle a debt or fabricate resources.

## Verification

- Actual pre-funded lender to borrower loan and missed due.
- Existing production order replay while defaulted.
- New-order rejection before any inventory reservation.
- Physical, paid commercial inventory sale to an independent buyer, followed
  by actual installment transfers, restoring production permission.
- Manager-requested pause/resume, authorization, replay/idempotency and
  inability to override an unpaid default.
- Two independent Windows VPS CI matrices on Python 3.11 and 3.12.

Not included: layoffs, unilateral pay cuts, contract cancellation, receivers,
foreclosure, creditor priority, debt writeoff or legal bankruptcy. These
require their own lawful causality and contractual rules.

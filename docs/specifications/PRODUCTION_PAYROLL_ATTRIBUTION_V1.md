# Production Payroll Attribution v1

## Source of truth
A paid work action can optionally nominate a specific production order. The authoritative simulation validates the contract, worker, manager-owned organization, and co-located facility, pays the worker under the existing balanced ledger, records the work session and contributes labor to the order.

This stage atomically persists a unique `work_record_id -> organization production contribution -> production order` attribution, including the **actual wage paid on that work record**. The attribution and all associated wage ledger entries, production progress, body/world snapshots, events and action result share the existing SQLite step transaction. Failure of production validation or payroll rolls the attribution back, and a replayed action does not pay twice. Zero paid minor units are recorded honestly; no wage debt is invented.

## Read-only accounting
`production_payroll_report(store, organization_id)` calculates per-order paid wages and counts productive payroll sessions. It compares assigned wages to the company's actual ledger-derived payroll outflows and explicitly reports remaining wages paid for other work. Standalone labor contributions without linked payroll remain `unattributed_production_contributions` rather than being valued at zero.

This reporting is for enterprise owner/auditor services, **not** automatically given to LLM managers or other inhabitants. It contains no other organization's private wages or character memories.

## Boundaries
Session payment attribution is not necessarily economic cost accrued in precisely that session because the existing payroll logic uses cumulative integer rounding. Production payroll is **not** capitalized into inventory, to avoid inventing timing/valuation rules; direct-material cost reports remain material-only. Interest, freight, depreciation, inventory opening basis and overhead remain incomplete. Net-profit calculations remain unavailable. Multi-seed 90-day cash-positive viability remains to be measured.

## CI
Both Python 3.11 and 3.12 test matrices plus integrated offline civilization smokes must pass before merge; no paid model calls.

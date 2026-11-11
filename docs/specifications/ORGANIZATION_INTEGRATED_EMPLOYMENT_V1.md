# Organization-Integrated Employment & Productive Work v1

## Scope
This stage links the existing organization treasury/facility domain with existing job applications, contracts, scheduled or unscheduled work, payroll, and labor-driven production. Organization decisions remain authorized by living, persisted founder/manager actors rather than by a global omniscient agent.

## Employer authority
- Existing individual-employer contracts remain valid and deserialize without changes.
- A job may optionally identify an employer organization. The initiating character must be its active founder or manager, and the organization must be active in the same world.
- Its employer account must be the organization's treasury and the workplace must be an active organization facility.
- Applications retain co-location and worker-skill requirements. Active founders/managers may decide applications, with no private worker cognition exposed to the employer.
- An organization contract retains the decision-making manager as its initiating character, but payroll comes exclusively from the organization treasury.
- Termination is allowed by the worker or a currently authorized manager of the organization.
- Existing shift and time/attendance validation continues to apply to organization contracts.

## Productive work
A worker's authoritative `work` action can optionally supply `production_order_id`. The order must belong to the contract's employer organization, and the contracted workplace must be the order's facility. In one SQLite step transaction:
1. Validate work, shift constraints and payroll affordability.
2. Accrue actual elapsed work seconds and pay from organization treasury through the balanced ledger.
3. Credit skill-adjusted productive seconds to the specific order.
4. If the order completes, consume reserved organization inputs and create organization-owned outputs.
5. Persist snapshots, action result and event history.

Any failure raised during the SQLite commit rolls back **all** changes, including world time, work, wage transfers and output. A rejected proposal during preflight still follows the simulation engine’s established rejected-action tick semantics, but never pays wages or creates output. Existing idempotent work/action keys prevent double payment and double production.

## Explicit limits
- Legacy `OrganizationEngine.contribute_labor` remains an explicit service operation for older scenarios; only action-linked contributions advance physiology and virtual time.
- Autonomous worker policy does not yet select production order assignments; managers or scenario code supply a valid order ID.
- Hiring does not automatically establish organization membership: a worker needs an explicit active membership to contribute to a production order.
- No procurement/sales market, operating-cost model, insolvency triggers or autonomous enterprise management is implemented in this stage.
- No organization-specific compliance, taxes, holidays, overtime premiums or workforce productivity optimization.

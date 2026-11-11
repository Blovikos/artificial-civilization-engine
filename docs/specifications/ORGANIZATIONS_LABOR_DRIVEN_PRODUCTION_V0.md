# Organizations & Labor-Driven Production v0

## Purpose

This stage introduces organizations as persistent economic actors with a treasury, membership, facilities, organization-owned stock, and production orders whose progress requires actual member labor contributions.

It connects organizational ownership and production to the existing simulation economy without replacing the established character-level employment subsystem.

## Organization identity and governance

- An organization belongs to one world and has a stable identity, name, description, currency, status, and treasury account.
- Creation atomically creates an organization-type economic account and founder membership.
- Members have explicit founder, manager, or worker roles.
- Only founders and managers may add members, register facilities, provision stock, and start or cancel production.
- Workers may contribute labor to active production orders.
- Membership changes and organization actions are event-audited.
- A founder cannot be removed through the member-removal operation.

## Treasury

Organization treasuries use the existing double-entry economic account and transaction infrastructure. They cannot overdraw. Existing economic transfers can move funds between organization and character accounts; funding remains explicit and audited through the existing economy API.

## Facilities and stock

- Facilities are organization-owned records anchored to an existing world location.
- Each facility declares a type and maximum number of simultaneous active production orders.
- Organization resource stacks are distinct from personal inventories and are stored at a facility location.
- Scenario provisioning requires an explicit audit reason.
- Organization stock is reserved when production starts; reservations prevent two orders from consuming the same quantity.

## Labor-driven production

- A manager starts an order from a scenario-defined production recipe.
- Required inputs are reserved from the organization's stock at the facility.
- An order declares required productive labor seconds and may declare a skill requirement.
- An active organization member must be physically present at the facility to contribute labor.
- Skill affects credited productive time through a bounded experimental productivity factor; required skill thresholds are enforced.
- The order progresses only through accepted labor contributions, not merely elapsed world time.
- On completion, reserved inputs are consumed and output is added to organization-owned stock in the same SQLite transaction as the final contribution and completion events.
- Cancellation releases reservations without consuming inputs.
- Contribution idempotency prevents duplicate progress or duplicate output.

## Transaction and knowledge boundaries

Organization membership, facility, stock, order, reservation, contribution, output, and event changes are committed under SQLite write transactions. The organization service receives explicit character IDs and does not read private memories, goals, or relationships. It does not grant an organization unrestricted access to member cognition.

## Current limitations

- Existing employment contracts and recurring shifts are still character-employer based; organization membership is not yet an employment contract and does not create wage obligations.
- Labor contribution is an explicit organization service operation, not yet an `ActionExecutor` action. It records productive work but does not itself advance shared simulation time or physiological needs.
- No autonomous board/management provider, organizational strategy, procurement, sales, revenue, operating costs, insolvency transitions, or dissolution workflow.
- Organization stock provisioning is scenario-authored; no organization-to-organization trade or automatic purchasing.
- Facilities are logical location-bound capacities, not a detailed machine/maintenance/energy model.
- Skill productivity is an experimental coefficient, not a validated productivity model.
- No concurrent multi-worker capacity reservation within a single order; SQLite serializes contributions, but the order's labor is an aggregate work requirement.

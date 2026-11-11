# Production Foundations v0

**Status:** Implemented experimental foundation  
**Scope:** Explicit production recipes, persistent production orders, local input reservations, cancellation, and completion against virtual simulation time.

## Recipes

A recipe is a scenario-supplied, versioned definition. It declares:
- one or more required resource types, integer quantities, and explicit units;
- output resource type, name, integer quantity, and unit;
- a positive duration in simulation seconds;
- an optional required facility type, matched against a local world object's `properties["facility_type"]`.

Duplicate input type/unit pairs are rejected. There is no implicit unit conversion, recipe discovery, or autonomous recipe invention.

## Starting production

- A producer must be a persisted inhabitant and start at a real world location.
- Inputs must be owned by that producer and physically stored at the same location.
- A recipe requiring a facility can start only when a matching facility object is present at that location.
- Inputs may be assembled from multiple stacks, but resource type and unit must match exactly.
- Available quantity excludes both active market-offer reservations and other production reservations.
- Starting an order reserves the exact quantities in SQLite. It does not immediately consume them.
- Start requests have idempotency keys; reusing a key for a different recipe or producer is rejected.

## Process lifecycle

- Orders persist their recipe snapshot, producer, location, status, elapsed virtual seconds, and timestamps.
- Active orders advance by the elapsed simulation time supplied by the world scheduler.
- An order cannot complete before its declared duration.
- At completion, reserved input quantities are consumed and the output stack is created at the production location in one SQLite transaction.
- The output belongs to the producer and is stored at the facility/location; it is not automatically carried.
- Cancellation releases reservations and leaves all input quantities intact. There is no partial output or refund because inputs have not been consumed yet.
- Each world-time advancement has an idempotency key to prevent duplicate progress/output on replay.

## Integration and boundaries

The optional `ProductionEngine` can be passed to `WorldSimulationScheduler`. It advances all active production orders by the exact elapsed virtual time of the completed world step. Production can continue while its producer is elsewhere; the order remains anchored to its original location.

This is a production foundation, not a labor or industrial economy. It does not yet model workers, wages, skills, shifts, multiple production stages, machine capacity, wear, energy/fuel, quality variation, by-products, waste, supply contracts, transport, firm ownership, or autonomous recipe creation. The scheduler's simulation step and production advancement currently commit in two sequential SQLite transactions rather than one shared transaction; advancement is idempotent and can be retried if the second transaction fails.

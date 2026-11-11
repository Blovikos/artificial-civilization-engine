# Inventory & Resource Exchange v0

**Status:** Implemented experimental foundation  
**Scope:** Persistent stackable resource records, integer quantities with explicit units, carried inventory, direct handovers, local resource offers, and atomic partial-quantity purchases.

## Resource stacks

- A stack represents one resource type/name, an integer quantity, a declared unit, a world location, an optional character owner, and simple properties.
- Quantities are integers in the declared unit. Examples include pieces, grams, millilitres, or simulation-specific units. Unit conversion is not implicit.
- Scenario provisioning is an explicit API operation requiring a source reason; it creates a persistent stack and an auditable world event.
- Unowned loose stacks can be claimed only by an inhabitant physically present at their location; claiming makes the stack carried.
- A character-owned stack may be carried. Carried stacks follow the owner's location as part of the same SQLite transaction that commits movement.
- A listed stack becomes stored at its listing location and no longer follows the seller.

## Transfers

- Full handover preserves the stack identity and changes its owner.
- Partial handover reduces the source quantity and creates a new stack for the recipient.
- Both participants must be persisted inhabitants in the same world and physically co-located with the resource.
- Quantities reserved by active offers cannot be handed over or otherwise removed from the stack.
- All quantity changes are validated and committed under SQLite write serialization.

## Resource market

- A seller can reserve a positive quantity from an owned stack and publish a local offer.
- Multiple offers may reserve portions of one stack, but total active reserved quantity cannot exceed the stack quantity.
- A buyer must be physically present at the offer location and have a matching currency wallet with sufficient funds.
- The purchase total is quantity multiplied by unit price, in integer minor currency units.
- Money ledger entries, account balances, source quantity, buyer's resulting stack, offer status, and event history are committed atomically.
- Idempotency keys prevent duplicate settlement. A replay returns the original transaction and does not create additional resources or money movement.

## Explicit limits

This is an inventory/resource-exchange foundation, not a complete material economy. It does not yet model carrying capacity, weight/volume constraints, containers, equipment slots, item condition, spoilage, decay, theft, resource extraction, crafting, production, consumption recipes, transportation logistics, warehouses as organizations, unit conversion, barter, autonomous offer discovery, or dynamic pricing. Resource issuance is a scenario-provisioning operation, not autonomous production or an unrestricted money/resource creation policy.
# Resource & Ownership v0

This package introduces explicit ownership for world objects and two validated actions:

- `claim`: an inhabitant claims an unowned object in their current location.
- `transfer`: the current owner transfers an object to another inhabitant in the same location.

Ownership is stored as `WorldObject.owner_character_id`, separately from object properties and quantity. Claim and transfer preserve the object's location and quantity. Every successful change emits a dedicated world event and is persisted with the normal atomic simulation-step commit. Rejected attempts do not change ownership.

Transfer requires the recipient to be included in the current world population supplied to the simulation step. This is an explicit presence check, not a social agreement or a model of consent.

This version does **not** implement money, prices, trade, markets, theft, legal systems, shared ownership, inheritance, or ownership disputes. Ownership is a state record, not a moral judgment or a complete property-rights system.

The model is an engineering primitive. It does not yet define how inhabitants learn who owns an object, recognize ownership claims, negotiate transfers, or form social norms around property.

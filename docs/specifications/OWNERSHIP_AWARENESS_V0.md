# Ownership Awareness v0

This increment builds on Resource & Ownership v0 by giving inhabitants evidence-based knowledge about ownership of objects they can directly observe.

- Perception includes owner identity for objects in the inhabitant's current location only.
- Unowned objects are represented explicitly, separately from missing or unknown ownership information.
- Direct observations create or update a `current_owner` belief with the observation memory as evidence.
- A later direct observation of a changed owner supersedes the previous current belief and records a belief-supersession event.
- Ownership details are included in the inhabitant's own observation memory; no global ownership catalogue is injected into cognition.

This is still a simplified observability assumption: the model treats ownership as directly legible when an object is visible. It does not yet model labels, conversations, concealment, contested claims, mistaken observations, or how a character recognizes the identity of an owner in the physical scene. Owner IDs are identifiers, not automatically known names or personal relationships.

No requests, negotiations, consent, transfers, or social decisions are implemented in this package. Those require a separate interaction protocol so that a request cannot directly mutate another inhabitant's decision or property.

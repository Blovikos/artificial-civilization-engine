# Autonomous Ownership Responses v0

This increment connects persistent ownership requests to an owner-side, provider-independent decision interface and an optional world-tick scheduler.

## Decision boundary

- Each owner is evaluated independently.
- The provider receives only the acting owner's identity, traits, goals, relationship views, recent personal memories, and currently actionable requests addressed to that owner.
- A request is actionable only while the owner, requester, and object remain in the same location and the object remains owned by the addressed owner.
- The provider may accept one request, decline one request, or choose `no_action`.
- `no_action` leaves the request pending. It is not interpreted as refusal.
- A provider proposal is not authoritative. The ownership request service revalidates the request and applies the response using the existing atomic persistence path.

## Scheduling

- `OwnershipResponseScheduler` checks owners in stable character-ID order.
- A persisted per-owner cooldown prevents repeated provider calls on every world tick.
- The scheduler is optional and is invoked by `WorldSimulationScheduler` only when explicitly configured.
- Owners without actionable incoming requests do not consume a cooldown check.
- A request that becomes stale or unreachable is not shown to the provider and remains pending; automatic invalidation is deferred.

## Knowledge and agency boundaries

The provider does not receive the requester's private memories, goals, beliefs, or internal state. It receives only the requester's identity/name and the owner's own relationship record, if one exists. The provider may choose silence. The deterministic service alone changes ownership.

## Limitations

This is a decision interface and scheduling primitive, not a validated human decision model. It does not infer generosity, obligation, fear, reciprocity, bargaining, or social pressure unless those are represented in the owner's supplied context and interpreted by a future provider. The initial implementation has no production LLM provider and makes no model calls by default. Cooldown is per owner, not per individual request.


## Optional social consequence assessment

The response scheduler may be configured with a separate social reaction engine. When present, it requests two independent assessments: one from the owner's perspective and one from the requester's perspective. Each provider context contains only the subject's personal traits, goals, relationship views, and recent memories, plus the shared event facts. The provider returns bounded deltas for familiarity, trust, affection, and respect. A reaction that would move a value outside [0, 1] is rejected before commit.

Both relationship updates, private reaction memories, events, the resolved request, and world ownership state are committed atomically. If no reaction engine is configured, ownership responses do not automatically modify relationship values. This avoids universal assumptions such as acceptance always increasing affection or refusal always reducing trust.

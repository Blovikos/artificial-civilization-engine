# Ownership Requests v0

Ownership requests add a voluntary, persistent social step between ownership awareness and object transfer.

## Lifecycle

1. A requester asks the known current owner for an object.
2. The request is persisted with status `pending`.
3. The owner receives a source-attributed personal memory and a world event.
4. The request alone does not change object ownership.
5. The owner may explicitly accept or decline.
6. Acceptance transfers ownership to the requester; decline leaves ownership unchanged.
7. Both participants receive separate personal memories. The requester's record of the owner's response is reported information, not access to the owner's private reasoning.

A request that receives no response remains pending. Silence is not treated as consent or refusal, and this version has no automatic timeout.

## Validation and persistence

- The requester and owner must be different inhabitants in the same world.
- The named owner must actually own the requested object.
- The requester, owner, and object must occupy the same location when the request is made.
- Only the addressed owner may respond.
- At response time, both inhabitants and the object must still be co-located, and the object must still belong to the addressed owner.
- A request can be resolved only once.
- Request records, world ownership, both participant snapshots, personal memories, and events are committed in one SQLite transaction.

## Scope and limitations

This is a domain service and persistence primitive. It is not yet wired into the autonomous decision policy, dialogue provider, or world scheduler; an external caller explicitly invokes request and response operations. The service does not decide whether the owner should agree. It does not model bargaining, prices, gifts, debt, shared ownership, theft, coercion, legal enforcement, request expiry, or disputes. A stale request is rejected at response time and remains pending for now; automatic invalidation is deferred.

# Economist #194 — authoritative production-starter binding V1

**Status:** #194 V1 signed owner binding plus V1.1 read-only actor-only classification stacked on Core #192 `6142d1172e42f890fb87ce20e5b99ef806a11807`. **NO MERGE / QA HOLD** until Core #195 imports V1.1, final combined 4/4 and independent QA #189. This is additive to the signed #188 C1/E1 writer and does not change Core/Biology files, wages, production yields, fee amounts, resident decisions or time physics.

## Provenance and schema

`OrganizationEngine.start_production` performs real organization/manager authorization and facility/stock admission. Inside its **single existing `BEGIN IMMEDIATE`**, it writes the order and material reservations, creates one concrete `ORGANIZATION_PRODUCTION_STARTED` event, and inserts exactly one record into `organization_order_starters_v1`. Nothing commits separately:

`(order_id PRIMARY KEY, version=1, world_id, organization_id, facility_id, starter_character_id, started_at, start_event_id UNIQUE, idempotency_key, event_json_sha256)` with `UNIQUE(world_id,idempotency_key)`. Binding refers to the **accepted actor**, never the organization founder by default. The recorded SHA-256 is over the exact UTF-8 event JSON written at start, not an authenticity signature. SQLite binding and event are transactional independent records; if a writer fails, both and all reserved inventory roll back.

Existing `organization_production_orders`, `world_events`, `world_snapshots` and body payloads are not rewritten. Initialization creates the new table when absent. **Historical orders without V1 binding remain unbound and can complete work, pay real wages and produce output, but receive an explicit unpaid manager fee (`unbound_legacy_order`).** No attempted migration uses event JSON to recover a starter. Read API tolerates an old DB without the new table.

## Typed single-connection API (Core #178)

```python
from app.simulation.production_starter import (
    ProductionStarterBindingV1, ProductionStarterProvenanceError,
    load_production_starter_in_transaction,
    verify_production_starter_in_transaction,
)
# Caller already owns c under BEGIN IMMEDIATE. This does not commit,
# mutate, open a connection or advance the clock.
binding = load_production_starter_in_transaction(
    c, world_id=world.world_id, order_id=order.order_id)
# None => historical unbound; never infer manager from an event payload.
if binding is not None:
    verified = verify_production_starter_in_transaction(
        c, world_id=world.world_id, order_id=order.order_id)
    starter_manager_id = verified.starter_character_id
```

The strict verifier raises `ProductionStarterProvenanceError` for missing/altered binding, SQL/JSON mismatched order and facility, absent/duplicate event, changed event SQL ID/world/type/time, changed event JSON identity/actor/location/order/payload or changed recorded digest. `load_...` validates immutable order and facility associations even when event JSON is untrusted. **Core must replace `BiologyEconomyCompletionV1._starter`'s JSON-only selection before treating its value as authority.** When a start event is corrupted, Core may continue the actual paid-work completion through the existing safe manager writer, which records an unpaid fee with the original bound starter (as demonstrated by unchanged QA #193), or reject/rollback the entire boundary. It must never pay the event-supplied outsider.

Writer API remains:

```python
fee = settle_verified_manager_service_in_transaction(
    store, c, order_id=order.order_id,
    manager_id=starter_manager_id, occurred_at=end_utc,
    fee_minor=configured_fee_minor)
```

This independently verifies the binding regardless of the Core caller. Verified caller identity must match the accepted starter, else it raises. Corrupted event provenance yields an explicit `paid=False, reason="unverified_start_provenance"` receipt tagged with the **SQL-bound original starter**, never a transfer or an inferred substitute. Missing historical binding yields `paid=False, reason="unbound_legacy_order"`. A previous paid receipt is not replayed as valid if starter provenance is subsequently corrupted. Real completed production, eligible manager, real same-worker work record/contribution, matching signed contract/job/payroll transaction and exactly two balanced wage ledger legs are **still required**; wage sum below fee, missing wallet or free cash produce the previous no-fee outcomes.

## V1.1 signed owner actor-only classification (QA #197 / Core #195)

The schema, strict verifier and fee-writer rules above are **not relaxed**. In
particular `verify_production_starter_in_transaction` still raises for any
changed original event JSON, including actor-only changes. Core must replace
its independent digest-only exception with the new **owner-only** typed API:

```python
from app.simulation.production_starter import (
    ProductionStarterRecoveryKind, ProductionStarterRecoveryV1,
    ProductionStarterProvenanceError,
    classify_production_starter_in_transaction,
)
# In the existing Core BEGIN IMMEDIATE. For historical unbound orders, retain
# load_production_starter_in_transaction(...) is None -> unpaid legacy marker.
result: ProductionStarterRecoveryV1 = classify_production_starter_in_transaction(
    c, world_id=world.world_id, order_id=order.order_id)
starter_id = result.starter_character_id  # Always the ORIGINAL SQL-bound actor.
if result.kind is ProductionStarterRecoveryKind.VERIFIED:
    # Standard fee writer still independently validates work, wage and authority.
    pass
elif result.kind is ProductionStarterRecoveryKind.ACTOR_ONLY_EVENT_JSON_CORRUPTION:
    # Still call owner fee writer with starter_id. It records durable
    # paid=False, reason="unverified_start_provenance"; never transfer a fee.
    pass
```

Both statuses are immutable dataclass/str-Enum results, not payment authority.
The classifier **first invokes the unmodified strict verifier**. If it fails,
only an event with a different JSON `actor_character_id` in the exact original
canonical JSON serialization is considered. Replacing that one field in memory
must reproduce the recorded original start-event SHA-256; the owner then runs
**the identical full strict event predicate** against that reconstructed JSON,
checking the persisted SQL event ID/world/type/time, JSON ID/world/type/time,
order/organization/recipe/labor fields, bound facility/location, and exclusion
of any other production-start event in the same world claiming that order.
The versioned binding, order SQL/JSON, facility SQL/JSON and replay key are
revalidated via `load_production_starter_in_transaction` on the same connection.
No event is rewritten, no independent transaction or clock is created, and a
historical unbound order cannot be classified into a new manager.

If corruption includes a duplicate start (QA #197's actor+duplicate case),
non-actor field, changed SQL or digest, mismatched order/facility/replay key,
foreign world, invalid/missing binding or anything beyond the single actor
field, the API raises `ProductionStarterProvenanceError`; Core must roll back
the **whole** 12-body completion including payroll, output, due finance and time.
Only a proven actor-only altered event can preserve valid worker consequences
with an explicit *unpaid* management receipt. The independently strict manager
fee writer is unchanged. A caller must not implement a partial local recovery
or use `kind` as authorization to bypass the writer.

QA #197's independent full-boundary test remains unchanged and must be imported
by Core for the combined gate. Owner tests cover healthy, actor-only, duplicate
alone, actor+duplicate, SQL/JSON/event/binding/order variants, wrong manager,
foreign world, restart/read-only behavior and historical missing binding. The
owner API is a metadata consistency proof, not a cryptographic signature
against someone able to rewrite all authoritative SQL records and hashes.

## Replay, tamper model and limits

A genuinely replayed start with the same `(world,idempotency_key,actor,org,facility,recipe,time)` returns the same order and the same binding. A conflicting manager, location, order terms or event provenance is rejected. Final fee receipts are one per order, their terms replay-stable; no second payment, materials, labor receipt or clock advance. Legacy unbound orders remain unbound across restart. This is a *SQL provenance guard*, **not** a digital signature or protection against a fully privileged adversary rewriting all matching SQL, JSON and digest fields. No actor, LLM or policy provider has direct ledger/SQLite write access by this contract.

Focused negatives include unchanged QA #193 P1 case, forged SQL/JSON event and binding fields, a duplicate event for the same order, rejected competing manager replay, old database without a starter row, and injected pre-event failure rolling back order/reservation/binding. The existing C1 #190 and E1 #191 tests remain unchanged. Full four-job `paid-food-fast/test` Python 3.11/3.12 CI on the exact final SHA and independent QA remain mandatory acceptance gates; do not count docs-only skip or previous SHA.

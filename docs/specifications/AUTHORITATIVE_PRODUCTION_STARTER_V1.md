# Economist #194 — authoritative production-starter binding V1

**Status:** owner candidate on Core #192 `a6b43670206a5859b32f4ceab5af3ba17452fdd7`, **NO MERGE / QA HOLD** until independent review and exact-head 4/4 CI. This is additive to the signed #188 C1/E1 writer and does not change Core/Biology files, wages, production yields, fee amounts, resident decisions or time physics.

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

## Replay, tamper model and limits

A genuinely replayed start with the same `(world,idempotency_key,actor,org,facility,recipe,time)` returns the same order and the same binding. A conflicting manager, location, order terms or event provenance is rejected. Final fee receipts are one per order, their terms replay-stable; no second payment, materials, labor receipt or clock advance. Legacy unbound orders remain unbound across restart. This is a *SQL provenance guard*, **not** a digital signature or protection against a fully privileged adversary rewriting all matching SQL, JSON and digest fields. No actor, LLM or policy provider has direct ledger/SQLite write access by this contract.

Focused negatives include unchanged QA #193 P1 case, forged SQL/JSON event and binding fields, a duplicate event for the same order, rejected competing manager replay, old database without a starter row, and injected pre-event failure rolling back order/reservation/binding. The existing C1 #190 and E1 #191 tests remain unchanged. Full four-job `paid-food-fast/test` Python 3.11/3.12 CI on the exact final SHA and independent QA remain mandatory acceptance gates; do not count docs-only skip or previous SHA.

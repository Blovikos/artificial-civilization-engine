"""Economist #194 owner-side classification (QA #197 mixed-corruption follow-up).

The independent QA #197 integration repro remains unchanged in its own PR.
This file verifies the complete owner predicate on the existing SQL connection:
no Core-side duplicate-blind recovery and no rights from a forged actor.
"""
import json

import pytest

from app.domain.models import EventType, WorldEvent
from app.domain.organization import OrganizationRole
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.organizations import OrganizationEngine
from app.simulation.production_starter import (
    ProductionStarterProvenanceError,
    ProductionStarterRecoveryKind,
    classify_production_starter_in_transaction,
    load_production_starter_in_transaction,
    verify_production_starter_in_transaction,
)
from test_economist_194_starter_binding import new_order


def _event(c, binding):
    return WorldEvent.model_validate_json(c.execute(
        "SELECT event_json FROM world_events WHERE event_id=?",
        (binding.start_event_id,)).fetchone()["event_json"])


def _forge_actor(c, binding, outsider_id):
    event = _event(c, binding)
    assert event.actor_character_id == binding.starter_character_id
    forged = event.model_copy(update={"actor_character_id": outsider_id})
    c.execute("UPDATE world_events SET event_json=? WHERE event_id=?",
              (forged.model_dump_json(), binding.start_event_id))
    return event


@pytest.mark.parametrize("corruption", [False, True])
def test_complete_owner_classification_healthy_or_actor_only_is_read_only(
    tmp_path, corruption,
):
    (store, world, founder, worker, outsider, econ, engine,
     org, facility, order, now) = new_order(tmp_path)
    # An eligible other manager is NOT entitled by merely changing event JSON.
    engine.add_member(org.organization_id, founder.character_id,
                      outsider.character_id, OrganizationRole.MANAGER, now)
    with store._connect() as c:
        c.execute("BEGIN IMMEDIATE")
        binding = verify_production_starter_in_transaction(
            c, world_id=world.world_id, order_id=order.order_id)
        if corruption:
            _forge_actor(c, binding, outsider.character_id)
        before = c.total_changes
        if corruption:
            with pytest.raises(ProductionStarterProvenanceError):
                verify_production_starter_in_transaction(
                    c, world_id=world.world_id, order_id=order.order_id)
        outcome = classify_production_starter_in_transaction(
            c, world_id=world.world_id, order_id=order.order_id)
        assert outcome.binding == binding
        assert outcome.starter_character_id == founder.character_id
        assert outcome.kind == (
            ProductionStarterRecoveryKind.ACTOR_ONLY_EVENT_JSON_CORRUPTION
            if corruption else ProductionStarterRecoveryKind.VERIFIED)
        assert outcome.manager_fee_provenance_verified is (not corruption)
        assert c.total_changes == before  # No backfill/event rewrite or clock.
    restarted = SQLiteStore(store.database_path)
    with restarted._connect() as c:
        assert classify_production_starter_in_transaction(
            c, world_id=world.world_id, order_id=order.order_id) == outcome
        if corruption:
            with pytest.raises(ProductionStarterProvenanceError):
                verify_production_starter_in_transaction(
                    c, world_id=world.world_id, order_id=order.order_id)
    assert engine.get_order(order.order_id) == order


@pytest.mark.parametrize("damage", [
    "duplicate_only",
    "actor_and_duplicate",
    "actor_and_sql_world",
    "actor_and_sql_type",
    "actor_and_sql_time",
    "actor_and_json_location",
    "actor_and_json_order",
    "actor_and_json_id",
    "actor_and_binding_actor",
    "actor_and_binding_idempotency",
    "actor_and_binding_digest",
    "actor_and_order_sql_key",
    "actor_and_json_extra_field",
    "actor_and_json_reformat",
    "actor_and_deleted_event",
])
def test_owner_recovery_rejects_every_additional_failure_and_duplicate(
    tmp_path, damage,
):
    (store, world, founder, worker, outsider, econ, engine,
     org, facility, order, now) = new_order(tmp_path)
    with store._connect() as c:
        c.execute("BEGIN IMMEDIATE")
        b = verify_production_starter_in_transaction(
            c, world_id=world.world_id, order_id=order.order_id)
        original = _event(c, b)
        if damage != "duplicate_only":
            _forge_actor(c, b, outsider.character_id)
        if damage in ("duplicate_only", "actor_and_duplicate"):
            # Exactly the independent QA #197 P1: actor forgery must not erase
            # the strict verifier's second-start-event predicate.
            duplicate = original.model_copy(
                update={"event_id": "economist194-duplicate-" + order.order_id})
            store._insert_event(c, duplicate)
        elif damage.startswith("actor_and_sql_"):
            field, value = {
                "actor_and_sql_world": ("world_id", "foreign-world"),
                "actor_and_sql_type": ("event_type", EventType.ORGANIZATION_CREATED.value),
                "actor_and_sql_time": ("occurred_at", "2040-01-01T00:00:00+00:00"),
            }[damage]
            c.execute(f"UPDATE world_events SET {field}=? WHERE event_id=?",
                      (value, b.start_event_id))
        elif damage in ("actor_and_json_location", "actor_and_json_order",
                        "actor_and_json_id"):
            changed = _event(c, b)
            if damage == "actor_and_json_location":
                changed = changed.model_copy(update={"location_id": "other-place"})
            elif damage == "actor_and_json_order":
                changed = changed.model_copy(update={"payload": {
                    **changed.payload, "order_id": "another-order"}})
            else:
                changed = changed.model_copy(update={"event_id": "other-event"})
            c.execute("UPDATE world_events SET event_json=? WHERE event_id=?",
                      (changed.model_dump_json(), b.start_event_id))
        elif damage.startswith("actor_and_binding_"):
            field, value = {
                "actor_and_binding_actor": ("starter_character_id", outsider.character_id),
                "actor_and_binding_idempotency": ("idempotency_key", "wrong-key"),
                "actor_and_binding_digest": ("event_json_sha256", "f" * 64),
            }[damage]
            c.execute(f"UPDATE organization_order_starters_v1 SET {field}=? WHERE order_id=?",
                      (value, order.order_id))
        elif damage == "actor_and_order_sql_key":
            c.execute("UPDATE organization_production_orders SET idempotency_key=? WHERE order_id=?",
                      ("different-idempotency-key", order.order_id))
        elif damage in ("actor_and_json_extra_field", "actor_and_json_reformat"):
            current = c.execute("SELECT event_json FROM world_events WHERE event_id=?",
                                (b.start_event_id,)).fetchone()["event_json"]
            payload = json.loads(current)
            if damage == "actor_and_json_extra_field":
                payload["unverified-extra"] = "changed"
                changed_json = json.dumps(payload, separators=(",", ":"))
            else:
                changed_json = json.dumps(payload, indent=2)
            c.execute("UPDATE world_events SET event_json=? WHERE event_id=?",
                      (changed_json, b.start_event_id))
        elif damage == "actor_and_deleted_event":
            c.execute("DELETE FROM world_events WHERE event_id=?",
                      (b.start_event_id,))
    with store._connect() as c:
        before = c.total_changes
        with pytest.raises(ProductionStarterProvenanceError):
            verify_production_starter_in_transaction(
                c, world_id=world.world_id, order_id=order.order_id)
        with pytest.raises(ProductionStarterProvenanceError):
            classify_production_starter_in_transaction(
                c, world_id=world.world_id, order_id=order.order_id)
        assert c.total_changes == before
    with SQLiteStore(store.database_path)._connect() as c:
        with pytest.raises(ProductionStarterProvenanceError):
            classify_production_starter_in_transaction(
                c, world_id=world.world_id, order_id=order.order_id)


def test_recovery_rejects_foreign_world_and_historical_unbound(tmp_path):
    (store, world, founder, worker, outsider, econ, engine,
     org, facility, order, now) = new_order(tmp_path)
    with store._connect() as c:
        with pytest.raises(ProductionStarterProvenanceError):
            classify_production_starter_in_transaction(
                c, world_id="foreign-world", order_id=order.order_id)
        c.execute("DELETE FROM organization_order_starters_v1 WHERE order_id=?",
                  (order.order_id,))
    with store._connect() as c:
        assert load_production_starter_in_transaction(
            c, world_id=world.world_id, order_id=order.order_id) is None
        with pytest.raises(ProductionStarterProvenanceError, match="Unbound"):
            classify_production_starter_in_transaction(
                c, world_id=world.world_id, order_id=order.order_id)
    assert engine.get_order(order.order_id) == order

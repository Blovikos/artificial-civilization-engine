"""Economist #194: authoritative production-starter binding, legacy and tamper guards."""
import json
import sqlite3

import pytest

from app.domain.models import EventType, WorldEvent
from app.domain.organization import OrganizationRole
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.organizations import OrganizationEngine, OrganizationError
from app.simulation.production_starter import (
    ProductionStarterProvenanceError,
    load_production_starter_in_transaction,
    verify_production_starter_in_transaction,
)
from test_organizations import setup, configured, recipe
from test_core_economy_integration_v1 import funded_world, paid_start, boundary


def new_order(tmp_path):
    store, world, founder, worker, outsider, econ, engine, now = setup(tmp_path)
    org, facility, stock = configured(engine, world, founder, worker, now)
    order = engine.start_production(
        org.organization_id, founder.character_id, facility.facility_id,
        recipe(), idempotency_key="owner194-order", occurred_at=now)
    return store, world, founder, worker, outsider, econ, engine, org, facility, order, now


def test_atomic_versioned_binding_survives_restart_and_exact_replay(tmp_path):
    (store, world, founder, worker, outsider, econ, engine,
     org, facility, order, now) = new_order(tmp_path)
    restarted = OrganizationEngine(SQLiteStore(store.database_path))
    assert restarted.start_production(
        org.organization_id, founder.character_id, facility.facility_id,
        recipe(), idempotency_key="owner194-order", occurred_at=now) == order
    with store._connect() as c:
        b = verify_production_starter_in_transaction(
            c, world_id=world.world_id, order_id=order.order_id)
        assert b.version == 1
        assert b.starter_character_id == founder.character_id
        assert b.organization_id == org.organization_id
        assert b.facility_id == facility.facility_id
        assert b.started_at == now.isoformat()
        assert b.idempotency_key == "owner194-order"
        assert c.execute("SELECT COUNT(*) FROM organization_order_starters_v1").fetchone()[0] == 1
        assert c.execute("SELECT COUNT(*) FROM world_events WHERE event_id=?",
                         (b.start_event_id,)).fetchone()[0] == 1
    engine.add_member(org.organization_id, founder.character_id,
                      outsider.character_id, OrganizationRole.MANAGER, now)
    with pytest.raises(OrganizationError, match="manager"):
        engine.start_production(
            org.organization_id, outsider.character_id, facility.facility_id,
            recipe(), idempotency_key="owner194-order", occurred_at=now)
    with pytest.raises(OrganizationError, match="different order"):
        engine.start_production(
            org.organization_id, founder.character_id, facility.facility_id,
            recipe(), required_labor_seconds=80, idempotency_key="owner194-order",
            occurred_at=now.replace(hour=now.hour + 1))


@pytest.mark.parametrize("tamper", [
    "event_json_actor", "event_json_order", "event_json_location",
    "event_json_id", "event_sql_world", "event_sql_type", "event_sql_time",
    "binding_actor", "binding_world", "binding_event_id",
    "binding_idempotency", "binding_time", "delete_event", "duplicate_event",
])
def test_tampering_any_independent_starter_source_is_rejected(tmp_path, tamper):
    (store, world, founder, worker, outsider, econ, engine,
     org, facility, order, now) = new_order(tmp_path)
    with store._connect() as c:
        c.execute("BEGIN IMMEDIATE")
        b = verify_production_starter_in_transaction(
            c, world_id=world.world_id, order_id=order.order_id)
        event_row = c.execute("SELECT * FROM world_events WHERE event_id=?",
                              (b.start_event_id,)).fetchone()
        event = WorldEvent.model_validate_json(event_row["event_json"])
        if tamper.startswith("event_json_"):
            if tamper == "event_json_actor":
                event = event.model_copy(update={"actor_character_id": outsider.character_id})
            elif tamper == "event_json_order":
                event = event.model_copy(update={"payload": {**event.payload, "order_id": "fake"}})
            elif tamper == "event_json_location":
                event = event.model_copy(update={"location_id": "elsewhere"})
            else:
                event = event.model_copy(update={"event_id": "fake"})
            c.execute("UPDATE world_events SET event_json=? WHERE event_id=?",
                      (event.model_dump_json(), b.start_event_id))
        elif tamper.startswith("event_sql_"):
            field = {"event_sql_world": "world_id",
                     "event_sql_type": "event_type",
                     "event_sql_time": "occurred_at"}[tamper]
            c.execute(f"UPDATE world_events SET {field}=? WHERE event_id=?",
                      ("foreign" if tamper != "event_sql_time"
                       else "2040-01-01T00:00:00+00:00", b.start_event_id))
        elif tamper.startswith("binding_"):
            field = {"binding_actor": "starter_character_id",
                     "binding_world": "world_id",
                     "binding_event_id": "start_event_id",
                     "binding_idempotency": "idempotency_key",
                     "binding_time": "started_at"}[tamper]
            c.execute(f"UPDATE organization_order_starters_v1 SET {field}=? WHERE order_id=?",
                      ("foreign" if tamper != "binding_time"
                       else "2040-01-01T00:00:00+00:00", order.order_id))
        elif tamper == "delete_event":
            c.execute("DELETE FROM world_events WHERE event_id=?", (b.start_event_id,))
        else:
            extra = event.model_copy(update={"event_id": "duplicate-owner194"})
            store._insert_event(c, extra)
    with store._connect() as c:
        with pytest.raises(ProductionStarterProvenanceError):
            verify_production_starter_in_transaction(
                c, world_id=world.world_id, order_id=order.order_id)
        assert c.execute("SELECT COUNT(*) FROM verified_manager_fee_results_v1").fetchone()[0] == 0 if (
            c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='verified_manager_fee_results_v1'").fetchone()
        ) else True
    assert engine.get_order(order.order_id).status.value == "active"


def test_order_event_writer_failure_rolls_back_order_reservations_and_binding(tmp_path, monkeypatch):
    store, world, founder, worker, outsider, econ, engine, now = setup(tmp_path)
    org, facility, stock = configured(engine, world, founder, worker, now)
    insert = store._insert_event

    def fail_after_order(c, e):
        if e.event_type == EventType.ORGANIZATION_PRODUCTION_STARTED:
            raise sqlite3.OperationalError("injected start-event failure")
        return insert(c, e)

    monkeypatch.setattr(store, "_insert_event", fail_after_order)
    with pytest.raises(sqlite3.OperationalError, match="injected"):
        engine.start_production(
            org.organization_id, founder.character_id, facility.facility_id,
            recipe(), idempotency_key="rollback-order194", occurred_at=now)
    with store._connect() as c:
        assert c.execute("SELECT COUNT(*) FROM organization_production_orders").fetchone()[0] == 0
        assert c.execute("SELECT COUNT(*) FROM organization_production_reservations").fetchone()[0] == 0
        assert c.execute("SELECT COUNT(*) FROM organization_order_starters_v1").fetchone()[0] == 0
    monkeypatch.setattr(store, "_insert_event", insert)
    order = engine.start_production(
        org.organization_id, founder.character_id, facility.facility_id,
        recipe(), idempotency_key="rollback-order194", occurred_at=now)
    with store._connect() as c:
        assert verify_production_starter_in_transaction(
            c, world_id=world.world_id, order_id=order.order_id).starter_character_id == founder.character_id


def test_historical_unbound_order_still_pays_real_wage_but_never_manager_fee(tmp_path):
    (store, world, people, core, econ, orgs, org, labor, contract,
     order, worker_wallet, manager_wallet, finance, loan) = funded_world(
        tmp_path, capital=200, manager_fee=20)
    with store._connect() as c:
        c.execute("DELETE FROM organization_order_starters_v1 WHERE order_id=?",
                  (order.order_id,))
    # Mimic an old persisted database that has never run the additive migration.
    OrganizationEngine(SQLiteStore(store.database_path))
    with store._connect() as c:
        assert load_production_starter_in_transaction(
            c, world_id=world.world_id, order_id=order.order_id) is None
        with pytest.raises(ProductionStarterProvenanceError, match="Unbound"):
            verify_production_starter_in_transaction(
                c, world_id=world.world_id, order_id=order.order_id)
    core.start(paid_start(world, people[1], contract, order), world, people)
    request = boundary(world, "legacy194")
    first = core.advance_to_next_boundary(request, world, people)
    assert first["elapsed_seconds"] == 100
    assert len(first["physical_receipt_ids"]) == 12
    assert econ.get_account(worker_wallet.account_id).balance_minor == 100
    assert econ.get_account(manager_wallet.account_id).balance_minor == 0
    with store._connect() as c:
        fee = json.loads(c.execute(
            "SELECT outcome_json FROM verified_manager_fee_results_v1 WHERE order_id=?",
            (order.order_id,)).fetchone()[0])
        assert fee["paid"] is False
        assert fee["reason"] == "unbound_legacy_order"
        assert c.execute("SELECT COUNT(*) FROM organization_order_starters_v1").fetchone()[0] == 0
    assert core.advance_to_next_boundary(request, world, people) == first

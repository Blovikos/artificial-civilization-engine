"""Core #195: owner-signed starter binding in the one-writer B completion.

Original independent QA #190/#191/#193 tests are deliberately not modified.
"""
import json
from datetime import timedelta

import pytest

from app.domain.models import WorldEvent
from app.domain.organization import OrganizationRole, OrganizationProductionStatus
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.economic_reservations import ActionReservationError
from app.simulation.manager_writer import settle_verified_manager_service_in_transaction
from app.simulation.production_starter import (
    ProductionStarterProvenanceError,
    load_production_starter_in_transaction,
)
from app.simulation.resident_activity_biology_v1 import BiologyPhysicalTimeAdapterV1
from app.simulation.resident_activity_economy_v1 import (
    BiologyEconomyCompletionV1, BiologyEconomyResourcesV1, EconomyDueV1,
)
from app.simulation.resident_activity_lifecycle import ResidentActivityLifecycleV1
from test_core_economy_integration_v1 import funded_world, paid_start, boundary
from test_resident_activity_lifecycle import bodies


def _forge_actor(c, world_id, order_id, new_actor_id):
    binding = load_production_starter_in_transaction(
        c, world_id=world_id, order_id=order_id)
    assert binding is not None
    row = c.execute("SELECT event_json FROM world_events WHERE event_id=?",
                    (binding.start_event_id,)).fetchone()
    event = WorldEvent.model_validate_json(row["event_json"])
    assert event.actor_character_id == binding.starter_character_id
    forged = event.model_copy(update={"actor_character_id": new_actor_id})
    c.execute("UPDATE world_events SET event_json=? WHERE event_id=?",
              (forged.model_dump_json(), binding.start_event_id))
    return binding


def _restart(store, fee):
    fresh = SQLiteStore(store.database_path)
    return ResidentActivityLifecycleV1(
        fresh, BiologyEconomyResourcesV1(), BiologyPhysicalTimeAdapterV1(),
        EconomyDueV1(fresh), BiologyEconomyCompletionV1(fresh, manager_fee_minor=fee),
        fixture_mode=False)


def test_json_actor_only_forgery_denies_fee_without_erasing_true_work_or_time(tmp_path):
    (store, world, people, core, econ, orgs, org, labor, contract,
     order, worker_wallet, founder_wallet, finance, loan) = funded_world(
         tmp_path, capital=200, manager_fee=20)
    founder, worker, outsider = people[:3]
    orgs.add_member(org.organization_id, founder.character_id,
                    outsider.character_id, OrganizationRole.MANAGER,
                    world.simulation_time)
    before = [p.body.age_days for p in people]
    with store._connect() as c:
        c.execute("BEGIN IMMEDIATE")
        binding = _forge_actor(c, world.world_id, order.order_id,
                               outsider.character_id)
    core.start(paid_start(world, worker, contract, order), world, people)
    request = boundary(world, "core195-forged-actor")
    receipt = core.advance_to_next_boundary(request, world, people)
    assert receipt["elapsed_seconds"] == 100
    assert len(receipt["physical_receipt_ids"]) == 12
    assert all(p.body.age_days == pytest.approx(day + 100 / 86400)
               for p, day in zip(people, before))
    assert all(store.load_character(p.character_id) == p for p in people)
    assert orgs.get_order(order.order_id).status == OrganizationProductionStatus.COMPLETED
    assert [(s.resource_type, s.quantity) for s in orgs.list_resources(
        org.organization_id)] == [("flour", 8)]
    with store._connect() as c:
        row = c.execute("SELECT * FROM verified_manager_fee_results_v1 WHERE order_id=?",
                        (order.order_id,)).fetchone()
        fee = json.loads(row["outcome_json"])
        paid_receipt = json.loads(c.execute(
            "SELECT receipt_json FROM core_activity_paid_receipts_v1 WHERE action_id='real-work'"
        ).fetchone()[0])
        assert row["manager_id"] == binding.starter_character_id == founder.character_id
        assert fee["paid"] is False
        assert fee["reason"] == "unverified_start_provenance"
        assert paid_receipt["manager_paid"] is False
        assert paid_receipt["manager_reason"] == "unverified_start_provenance"
        assert c.execute("SELECT COUNT(*) FROM work_records WHERE idempotency_key='real-work'").fetchone()[0] == 1
        assert c.execute("SELECT COUNT(*) FROM economic_ledger_entries WHERE transaction_id=?",
                         (paid_receipt["transaction_id"],)).fetchone()[0] == 2
    assert econ.get_account(org.treasury_account_id).balance_minor == 100
    assert econ.get_account(worker_wallet.account_id).balance_minor == 100
    assert econ.get_account(founder_wallet.account_id).balance_minor == 0
    with store._connect() as c:
        outsider_balance = c.execute(
            "SELECT balance_minor FROM economic_accounts WHERE world_id=? "
            "AND account_type='character' AND owner_id=? AND currency='RUB'",
            (world.world_id, outsider.character_id)).fetchone()[0]
        assert outsider_balance == 0
    assert core.advance_to_next_boundary(request, world, people) == receipt
    restarted = _restart(store, 20)
    loaded_world = store.load_world(world.world_id)
    loaded_people = [store.load_character(p.character_id) for p in people]
    assert restarted.advance_to_next_boundary(request, loaded_world, loaded_people) == receipt
    assert econ.get_account(worker_wallet.account_id).balance_minor == 100


@pytest.mark.parametrize("damage", ["binding_actor", "event_sql_time", "binding_digest", "other_event_json_field"])
def test_non_actor_only_provenance_damage_rolls_back_entire_real_boundary(tmp_path, damage):
    (store, world, people, core, econ, orgs, org, labor, contract,
     order, worker_wallet, manager_wallet, finance, loan) = funded_world(
         tmp_path, capital=200, manager_fee=20)
    core.start(paid_start(world, people[1], contract, order), world, people)
    with store._connect() as c:
        c.execute("BEGIN IMMEDIATE")
        b = load_production_starter_in_transaction(
            c, world_id=world.world_id, order_id=order.order_id)
        assert b is not None
        if damage == "binding_actor":
            c.execute("UPDATE organization_order_starters_v1 SET starter_character_id=? WHERE order_id=?",
                      (people[2].character_id, order.order_id))
        elif damage == "event_sql_time":
            c.execute("UPDATE world_events SET occurred_at=? WHERE event_id=?",
                      ((world.simulation_time + timedelta(days=1)).isoformat(), b.start_event_id))
        elif damage == "binding_digest":
            c.execute("UPDATE organization_order_starters_v1 SET event_json_sha256=? WHERE order_id=?",
                      ("a" * 64, order.order_id))
        else:
            row = c.execute("SELECT event_json FROM world_events WHERE event_id=?",
                            (b.start_event_id,)).fetchone()
            event = WorldEvent.model_validate_json(row[0])
            changed = event.model_copy(update={"location_id": "incorrect-location"})
            c.execute("UPDATE world_events SET event_json=? WHERE event_id=?",
                      (changed.model_dump_json(), b.start_event_id))
    before_world = store.load_world(world.world_id)
    before_bodies = bodies(store, people)
    with pytest.raises(ProductionStarterProvenanceError):
        core.advance_to_next_boundary(boundary(world, "invalid-" + damage),
                                      world, people)
    assert store.load_world(world.world_id) == before_world
    assert bodies(store, people) == before_bodies
    assert econ.get_account(org.treasury_account_id).balance_minor == 200
    assert econ.get_account(worker_wallet.account_id).balance_minor == 0
    assert econ.get_account(manager_wallet.account_id).balance_minor == 0
    assert [(s.resource_type, s.quantity) for s in orgs.list_resources(
        org.organization_id)] == [("grain", 10)]
    with store._connect() as c:
        assert c.execute("SELECT COUNT(*) FROM work_records").fetchone()[0] == 0
        assert c.execute("SELECT COUNT(*) FROM core_activity_paid_receipts_v1").fetchone()[0] == 0
        assert c.execute("SELECT COUNT(*) FROM economic_action_claims_v1 WHERE state='active'").fetchone()[0] == 1
        if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='verified_manager_fee_results_v1'").fetchone():
            assert c.execute("SELECT COUNT(*) FROM verified_manager_fee_results_v1").fetchone()[0] == 0


def test_unbound_legacy_order_has_explicit_unpaid_marker_without_inventing_starter(tmp_path):
    (store, world, people, core, econ, orgs, org, labor, contract,
     order, worker_wallet, manager_wallet, finance, loan) = funded_world(
         tmp_path, capital=200, manager_fee=20)
    with store._connect() as c:
        c.execute("DELETE FROM organization_order_starters_v1 WHERE order_id=?",
                  (order.order_id,))
    core.start(paid_start(world, people[1], contract, order), world, people)
    receipt = core.advance_to_next_boundary(boundary(world, "legacy-core195"),
                                            world, people)
    assert len(receipt["physical_receipt_ids"]) == 12
    assert econ.get_account(worker_wallet.account_id).balance_minor == 100
    assert econ.get_account(manager_wallet.account_id).balance_minor == 0
    with store._connect() as c:
        row = c.execute("SELECT manager_id,outcome_json FROM verified_manager_fee_results_v1 "
                        "WHERE order_id=?", (order.order_id,)).fetchone()
        fee = json.loads(row["outcome_json"])
        assert row["manager_id"] == "unbound-legacy-order:" + order.order_id
        assert fee["paid"] is False
        assert fee["reason"] == "unbound_legacy_order"
        assert c.execute("SELECT COUNT(*) FROM organization_order_starters_v1").fetchone()[0] == 0


def test_paid_fee_replay_rechecks_provenance_after_json_attack(tmp_path):
    (store, world, people, core, econ, orgs, org, labor, contract,
     order, worker_wallet, founder_wallet, finance, loan) = funded_world(
         tmp_path, capital=200, manager_fee=20)
    core.start(paid_start(world, people[1], contract, order), world, people)
    request = boundary(world, "already-paid-195")
    first = core.advance_to_next_boundary(request, world, people)
    assert econ.get_account(founder_wallet.account_id).balance_minor == 20
    with store._connect() as c:
        c.execute("BEGIN IMMEDIATE")
        _forge_actor(c, world.world_id, order.order_id, people[2].character_id)
    with store._connect() as c:
        c.execute("BEGIN IMMEDIATE")
        with pytest.raises(ActionReservationError, match="damaged starter provenance"):
            settle_verified_manager_service_in_transaction(
                store, c, order_id=order.order_id,
                manager_id=people[0].character_id,
                occurred_at=world.simulation_time, fee_minor=20)
    assert core.advance_to_next_boundary(request, world, people) == first
    assert econ.get_account(founder_wallet.account_id).balance_minor == 20
    assert econ.get_account(worker_wallet.account_id).balance_minor == 100
    with store._connect() as c:
        assert c.execute("SELECT COUNT(*) FROM verified_manager_fee_results_v1").fetchone()[0] == 1


def test_fault_after_actual_manager_payment_rolls_back_all_twelve_and_replays_once(tmp_path):
    def fault(stage):
        if stage == "after_biology_completion_sql":
            raise RuntimeError("core195-fault-after-manager-fee")
    (store, world, people, core, econ, orgs, org, labor, contract,
     order, worker_wallet, founder_wallet, finance, loan) = funded_world(
         tmp_path, capital=200, manager_fee=20, fault=fault)
    core.start(paid_start(world, people[1], contract, order), world, people)
    before_world = store.load_world(world.world_id)
    before_bodies = bodies(store, people)
    request = boundary(world, "fault-manager-195")
    with pytest.raises(RuntimeError, match="core195-fault-after-manager-fee"):
        core.advance_to_next_boundary(request, world, people)
    assert store.load_world(world.world_id) == before_world
    assert bodies(store, people) == before_bodies
    assert econ.get_account(org.treasury_account_id).balance_minor == 200
    assert econ.get_account(worker_wallet.account_id).balance_minor == 0
    assert econ.get_account(founder_wallet.account_id).balance_minor == 0
    assert [(s.resource_type, s.quantity) for s in orgs.list_resources(
        org.organization_id)] == [("grain", 10)]
    with store._connect() as c:
        assert c.execute("SELECT COUNT(*) FROM work_records").fetchone()[0] == 0
        if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='verified_manager_fee_results_v1'").fetchone():
            assert c.execute("SELECT COUNT(*) FROM verified_manager_fee_results_v1").fetchone()[0] == 0
    restarted = _restart(store, 20)
    receipt = restarted.advance_to_next_boundary(request, world, people)
    assert receipt["elapsed_seconds"] == 100
    assert len(receipt["physical_receipt_ids"]) == 12
    assert econ.get_account(worker_wallet.account_id).balance_minor == 100
    assert econ.get_account(founder_wallet.account_id).balance_minor == 20
    assert econ.get_account(org.treasury_account_id).balance_minor == 80
    assert restarted.advance_to_next_boundary(request, world, people) == receipt

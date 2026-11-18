"""ACE QA #189 independent final re-gate, test-only additions.

Target: Core #192 @ 15a65316f342c967273cd151ab74ca769d467dc9.
These are *additional* negatives; original #190/#191/#193/#197 files are untouched.
SQL access models a privileged persistent-state corruption, NOT a resident API.
"""
import json
from datetime import datetime, timedelta

import pytest

from app.domain.models import WorldEvent
from app.domain.finance import LoanStatus
from app.simulation.production_starter import (
    ProductionStarterProvenanceError,
    load_production_starter_in_transaction,
)
from test_core_economy_integration_v1 import funded_world, paid_start, boundary


@pytest.mark.parametrize("damage", [
    "duplicate_only",
    "actor_plus_duplicate",
    "event_sql_time",
    "event_json_order",
    "event_json_id",
    "binding_actor",
    "binding_digest",
    "binding_time",
    "actor_plus_sql_time",
])
def test_sql_json_provenance_damage_fails_all_12_body_economic_due_boundary(
    tmp_path, damage,
):
    (store, world, people, core, econ, orgs, org, _labor, contract,
     order, worker_wallet, manager_wallet, finance, loan) = funded_world(
        tmp_path, capital=0, credit_due=True, manager_fee=20
    )
    assert len(people) == 12 and loan is not None
    core.start(paid_start(world, people[1], contract, order), world, people)

    # Perform one explicitly committed adversarial SQL/JSON modification.
    with store._connect() as c:
        c.execute("BEGIN IMMEDIATE")
        binding = load_production_starter_in_transaction(
            c, world_id=world.world_id, order_id=order.order_id)
        assert binding is not None
        row = c.execute(
            "SELECT event_json FROM world_events WHERE event_id=?",
            (binding.start_event_id,),
        ).fetchone()
        original = WorldEvent.model_validate_json(row["event_json"])
        if damage in ("duplicate_only", "actor_plus_duplicate"):
            if damage == "actor_plus_duplicate":
                altered = original.model_copy(update={
                    "actor_character_id": people[2].character_id})
                c.execute(
                    "UPDATE world_events SET event_json=? WHERE event_id=?",
                    (altered.model_dump_json(), binding.start_event_id))
            duplicate = original.model_copy(update={
                "event_id": "qa189-final-duplicate-" + order.order_id})
            store._insert_event(c, duplicate)
        elif damage == "event_sql_time":
            c.execute(
                "UPDATE world_events SET occurred_at=? WHERE event_id=?",
                ((original.occurred_at + timedelta(seconds=1)).isoformat(),
                 binding.start_event_id))
        elif damage == "event_json_order":
            altered = original.model_copy(update={
                "payload": {**original.payload, "order_id": "qa-foreign-order"}})
            c.execute(
                "UPDATE world_events SET event_json=? WHERE event_id=?",
                (altered.model_dump_json(), binding.start_event_id))
        elif damage == "event_json_id":
            altered = original.model_copy(update={"event_id": "qa-wrong-id"})
            c.execute(
                "UPDATE world_events SET event_json=? WHERE event_id=?",
                (altered.model_dump_json(), binding.start_event_id))
        elif damage == "binding_actor":
            c.execute(
                "UPDATE organization_order_starters_v1 SET starter_character_id=? "
                "WHERE order_id=?",
                (people[2].character_id, order.order_id))
        elif damage == "binding_digest":
            c.execute(
                "UPDATE organization_order_starters_v1 SET event_json_sha256=? "
                "WHERE order_id=?",
                ("0" * 64, order.order_id))
        elif damage == "binding_time":
            c.execute(
                "UPDATE organization_order_starters_v1 SET started_at=? "
                "WHERE order_id=?",
                ((datetime.fromisoformat(binding.started_at)
                  + timedelta(seconds=1)).isoformat(), order.order_id))
        elif damage == "actor_plus_sql_time":
            altered = original.model_copy(update={
                "actor_character_id": people[2].character_id})
            c.execute(
                "UPDATE world_events SET event_json=?, occurred_at=? "
                "WHERE event_id=?",
                (altered.model_dump_json(),
                 (original.occurred_at + timedelta(seconds=1)).isoformat(),
                 binding.start_event_id))

    # Snapshot the ENTIRE persisted SQLite state *after* corruption, just
    # before the contested Core boundary. Every table must be rollback-identical.
    with store._connect() as c:
        before_sql = tuple(c.iterdump())
    before_world = store.load_world(world.world_id)
    before_bodies = {
        p.character_id: store.load_character(p.character_id).model_dump_json()
        for p in people
    }
    before_stock = [(r.resource_type, r.quantity)
                    for r in orgs.list_resources(org.organization_id)]
    before_loan = finance.get(loan.loan_id)
    assert before_loan.status == LoanStatus.ACTIVE
    assert econ.get_account(org.treasury_account_id).balance_minor == 100
    assert econ.get_account(worker_wallet.account_id).balance_minor == 0
    assert econ.get_account(manager_wallet.account_id).balance_minor == 0

    request = boundary(world, "qa189-independent-reject-" + damage)
    with pytest.raises(ProductionStarterProvenanceError):
        core.advance_to_next_boundary(request, world, people)

    with store._connect() as c:
        assert tuple(c.iterdump()) == before_sql, (
            "Partial persisted SQL commit after rejected " + damage)
    assert store.load_world(world.world_id) == before_world
    assert all(
        store.load_character(p.character_id).model_dump_json()
        == before_bodies[p.character_id] for p in people)
    assert [(r.resource_type, r.quantity)
            for r in orgs.list_resources(org.organization_id)] == before_stock
    assert finance.get(loan.loan_id) == before_loan
    assert econ.get_account(org.treasury_account_id).balance_minor == 100
    assert econ.get_account(worker_wallet.account_id).balance_minor == 0
    assert econ.get_account(manager_wallet.account_id).balance_minor == 0


def test_actor_only_preserves_real_wage_and_bodies_without_either_manager_transfer(tmp_path):
    (store, world, people, core, econ, orgs, org, _labor, contract,
     order, worker_wallet, founder_wallet, _finance, _loan) = funded_world(
        tmp_path, capital=200, manager_fee=20
    )
    core.start(paid_start(world, people[1], contract, order), world, people)
    initial_ages = {p.character_id: p.body.age_days for p in people}
    with store._connect() as c:
        c.execute("BEGIN IMMEDIATE")
        binding = load_production_starter_in_transaction(
            c, world_id=world.world_id, order_id=order.order_id)
        row = c.execute("SELECT event_json FROM world_events WHERE event_id=?",
                        (binding.start_event_id,)).fetchone()
        start_event = WorldEvent.model_validate_json(row["event_json"])
        altered = start_event.model_copy(update={
            "actor_character_id": people[2].character_id})
        c.execute("UPDATE world_events SET event_json=? WHERE event_id=?",
                  (altered.model_dump_json(), binding.start_event_id))
    result = core.advance_to_next_boundary(
        boundary(world, "qa189-independent-actor-only"), world, people)
    assert result["elapsed_seconds"] == 100
    assert len(result["physical_receipt_ids"]) == 12
    for person in people:
        assert store.load_character(person.character_id).body.age_days == pytest.approx(
            initial_ages[person.character_id] + 100 / 86400)
    assert econ.get_account(worker_wallet.account_id).balance_minor == 100
    assert econ.get_account(founder_wallet.account_id).balance_minor == 0
    assert econ.get_account(org.treasury_account_id).balance_minor == 100
    assert [(r.resource_type, r.quantity)
            for r in orgs.list_resources(org.organization_id)] == [("flour", 8)]
    with store._connect() as c:
        row = c.execute(
            "SELECT manager_id,outcome_json FROM verified_manager_fee_results_v1 "
            "WHERE order_id=?", (order.order_id,)).fetchone()
        assert row["manager_id"] == people[0].character_id
        fee = json.loads(row["outcome_json"])
        assert fee["paid"] is False
        assert fee["reason"] == "unverified_start_provenance"
        outsider = c.execute(
            "SELECT balance_minor FROM economic_accounts WHERE world_id=? "
            "AND account_type='character' AND owner_id=? AND currency='RUB'",
            (world.world_id, people[2].character_id)).fetchone()
        assert outsider["balance_minor"] == 0
        paid = json.loads(c.execute(
            "SELECT receipt_json FROM core_activity_paid_receipts_v1 "
            "WHERE action_id='real-work'").fetchone()["receipt_json"])
        assert paid["manager_paid"] is False
        assert paid["paid_minor"] == 100
        assert c.execute(
            "SELECT COUNT(*) FROM economic_ledger_entries WHERE transaction_id=?",
            (paid["transaction_id"],)).fetchone()[0] == 2


def test_fault_after_same_head_credit_due_has_zero_sql_effects_and_replays_once(tmp_path):
    def injected_fault(stage):
        if stage == "after_due_sql":
            raise RuntimeError("qa189-fault-after-due")
    (store, world, people, core, econ, orgs, org, _labor, contract,
     order, worker_wallet, manager_wallet, finance, loan) = funded_world(
        tmp_path, capital=0, credit_due=True, manager_fee=20,
        fault=injected_fault
    )
    assert len(people) == 12
    core.start(paid_start(world, people[1], contract, order), world, people)
    req = boundary(world, "qa189-independent-after-due")
    with store._connect() as c:
        before_sql = tuple(c.iterdump())
    before_world = store.load_world(world.world_id)
    before_bodies = {
        p.character_id: store.load_character(p.character_id).model_dump_json()
        for p in people
    }
    with pytest.raises(RuntimeError, match="qa189-fault-after-due"):
        core.advance_to_next_boundary(req, world, people)
    with store._connect() as c:
        assert tuple(c.iterdump()) == before_sql
    assert store.load_world(world.world_id) == before_world
    assert all(store.load_character(p.character_id).model_dump_json()
               == before_bodies[p.character_id] for p in people)
    assert finance.get(loan.loan_id).status == LoanStatus.ACTIVE
    assert econ.get_account(worker_wallet.account_id).balance_minor == 0
    assert [(r.resource_type, r.quantity)
            for r in orgs.list_resources(org.organization_id)] == [("grain", 10)]

    # Retry from the same original state, no source/owner behavior changed.
    core.fault = None
    accepted = core.advance_to_next_boundary(req, world, people)
    assert accepted["elapsed_seconds"] == 100
    assert len(accepted["physical_receipt_ids"]) == 12
    assert core.advance_to_next_boundary(req, world, people) == accepted
    assert finance.get(loan.loan_id).status == LoanStatus.DEFAULTED
    assert econ.get_account(worker_wallet.account_id).balance_minor == 100
    assert econ.get_account(manager_wallet.account_id).balance_minor == 0
    with store._connect() as c:
        assert c.execute(
            "SELECT COUNT(*) FROM work_records WHERE idempotency_key='real-work'"
        ).fetchone()[0] == 1
        assert c.execute(
            "SELECT COUNT(*) FROM core_activity_boundaries_v1 WHERE boundary_id=?",
            (req.boundary_id,)).fetchone()[0] == 1

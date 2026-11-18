"""Independent bounded offline B-world evidence for ACE QA #189.

Twelve persisted residents, one 100-second accepted paid shift split into
40s+60s, 100 RUB worker wage, grain->flour, and loan due at exactly 100s.
No scripted eat, harvest, agent provider, or same-head batch claim is made.
"""
import json
from datetime import timedelta

import pytest

from app.domain.organization import OrganizationProductionStatus
from app.domain.enterprise import LoanStatus
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.resident_activity_biology_v1 import BiologyPhysicalTimeAdapterV1
from app.simulation.resident_activity_economy_v1 import (
    BiologyEconomyCompletionV1, BiologyEconomyResourcesV1, EconomyDueV1,
)
from app.simulation.resident_activity_lifecycle import (
    ActivityBoundaryV1, ResidentActivityLifecycleV1,
)
from test_core_economy_integration_v1 import funded_world, paid_start, boundary


def test_offline_twelve_resident_paid_work_partition_and_restart(tmp_path):
    (store, world, people, core, econ, orgs, org, _labor, contract,
     order, worker_wallet, manager_wallet, finance, loan) = funded_world(
        tmp_path, capital=0, credit_due=True, manager_fee=20)
    assert len(people) == 12
    initial_time = world.simulation_time
    before_ages = {p.character_id: p.body.age_days for p in people}
    request = paid_start(world, people[1], contract, order)
    core.start(request, world, people)

    a = ActivityBoundaryV1(
        world.world_id, "qa-b40", world.simulation_time,
        world.simulation_tick, world.simulation_time + timedelta(seconds=40))
    first = core.advance_to_next_boundary(a, world, people)
    assert first["elapsed_seconds"] == 40
    assert len(first["physical_receipt_ids"]) == 12
    assert econ.get_account(worker_wallet.account_id).balance_minor == 0
    assert finance.get(loan.loan_id).status == LoanStatus.ACTIVE
    assert orgs.get_order(order.order_id).status == OrganizationProductionStatus.ACTIVE

    b = boundary(world, "qa-b60-loan")
    second = core.advance_to_next_boundary(b, world, people)
    assert second["elapsed_seconds"] == 60
    assert len(second["physical_receipt_ids"]) == 12
    assert second["completion_receipt_ids"] == ["economy:paid-work:real-work"]
    assert any("loan:" in x and "defaulted" in x for x in second["due_receipt_ids"])
    persisted = store.load_world(world.world_id)
    assert persisted.simulation_time == initial_time + timedelta(seconds=100)
    for person in people:
        saved = store.load_character(person.character_id)
        assert saved.body.age_days == pytest.approx(
            before_ages[person.character_id] + 100 / 86400)
    assert econ.get_account(org.treasury_account_id).balance_minor == 0
    assert econ.get_account(worker_wallet.account_id).balance_minor == 100
    assert econ.get_account(manager_wallet.account_id).balance_minor == 0
    assert finance.get(loan.loan_id).status == LoanStatus.DEFAULTED
    assert finance.get(loan.loan_id).outstanding_minor == 100
    assert [(x.resource_type, x.quantity)
            for x in orgs.list_resources(org.organization_id)] == [("flour", 8)]

    with store._connect() as db:
        assert db.execute("SELECT COUNT(*) FROM work_records "
                          "WHERE idempotency_key='real-work'").fetchone()[0] == 1
        paid = json.loads(db.execute(
            "SELECT receipt_json FROM core_activity_paid_receipts_v1 "
            "WHERE action_id='real-work'").fetchone()[0])
        assert paid["paid_minor"] == 100
        assert paid["manager_paid"] is False
        assert paid["manager_reason"] == "insufficient_unreserved_cash"
        assert db.execute(
            "SELECT COUNT(*) FROM economic_ledger_entries "
            "WHERE transaction_id=?", (paid["transaction_id"],)).fetchone()[0] == 2
        assert db.execute(
            "SELECT COUNT(*) FROM verified_manager_fee_results_v1 "
            "WHERE order_id=?", (order.order_id,)).fetchone()[0] == 1

    fresh = SQLiteStore(store.database_path)
    resumed = ResidentActivityLifecycleV1(
        fresh, BiologyEconomyResourcesV1(), BiologyPhysicalTimeAdapterV1(),
        EconomyDueV1(fresh), BiologyEconomyCompletionV1(fresh, manager_fee_minor=20),
        fixture_mode=False)
    reloaded_world = fresh.load_world(world.world_id)
    reloaded_people = [fresh.load_character(p.character_id) for p in people]
    assert resumed.advance_to_next_boundary(a, reloaded_world, reloaded_people) == first
    assert resumed.advance_to_next_boundary(b, reloaded_world, reloaded_people) == second
    assert fresh.load_world(world.world_id) == persisted
    assert finance.get(loan.loan_id).outstanding_minor == 100
    assert econ.get_account(worker_wallet.account_id).balance_minor == 100

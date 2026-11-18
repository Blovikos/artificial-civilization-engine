"""ACE QA #189: mixed provenance corruption must not enter the actor-only recovery.

Trust boundary: Core is the single writer for 12 Biology carries, payroll,
materials and loan due.  The narrowly permitted recovery is ONLY actor JSON
tampering on an otherwise intact, uniquely attributable start event.

This independent metamorphic negative combines:
  A: changed original start event's JSON actor (recoverable alone);
  B: an additional valid production-start event claiming the SAME order
     (strict verifier rejects it alone).
Combining A+B must NOT make B disappear or commit wage/clock/biology/loan.
Do not weaken the original QA #190/#191/#193 tests.
"""
import json

import pytest

from app.domain.models import WorldEvent
from app.domain.organization import OrganizationProductionStatus
from app.simulation.production_starter import (
    ProductionStarterProvenanceError,
    load_production_starter_in_transaction,
    verify_production_starter_in_transaction,
)
from test_core_economy_integration_v1 import funded_world, paid_start, boundary


def test_actor_only_recovery_cannot_mask_duplicate_production_start_event(tmp_path):
    (store, world, people, core, econ, orgs, org, _labor, contract,
     order, worker_wallet, manager_wallet, finance, loan) = funded_world(
        tmp_path, capital=0, credit_due=True, manager_fee=20
    )
    assert len(people) == 12 and loan is not None
    # Real accepted work, with 100 cash held; 100-second loan due shares head.
    core.start(paid_start(world, people[1], contract, order), world, people)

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
        assert original.actor_character_id == people[0].character_id

        # Corruption A: exact actor-only mutation of the original JSON.
        impostor = original.model_copy(
            update={"actor_character_id": people[2].character_id})
        c.execute("UPDATE world_events SET event_json=? WHERE event_id=?",
                  (impostor.model_dump_json(), binding.start_event_id))

        # Corruption B: an additional valid event for this very same order,
        # with a different event ID, while the signed binding stays untouched.
        duplicate = original.model_copy(
            update={"event_id": "qa189-duplicate-" + order.order_id})
        store._insert_event(c, duplicate)

    with store._connect() as c:
        with pytest.raises(ProductionStarterProvenanceError):
            verify_production_starter_in_transaction(
                c, world_id=world.world_id, order_id=order.order_id)

    before = store.load_world(world.world_id)
    before_bodies = {
        p.character_id: store.load_character(p.character_id).model_dump_json()
        for p in people
    }
    before_loan = finance.get(loan.loan_id)
    assert before_loan.status.value == "active"
    assert econ.get_account(org.treasury_account_id).balance_minor == 100

    request = boundary(world, "qa189-mixed-event-corruption")
    try:
        core.advance_to_next_boundary(request, world, people)
    except ProductionStarterProvenanceError:
        pass
    else:
        after = store.load_world(world.world_id)
        advanced_bodies = sum(
            store.load_character(p.character_id).model_dump_json()
            != before_bodies[p.character_id] for p in people)
        with store._connect() as c:
            fee_row = c.execute(
                "SELECT outcome_json FROM verified_manager_fee_results_v1 "
                "WHERE order_id=?", (order.order_id,)).fetchone()
            work_count = c.execute("SELECT COUNT(*) FROM work_records "
                                   "WHERE idempotency_key='real-work'").fetchone()[0]
            paid_row = c.execute(
                "SELECT receipt_json FROM core_activity_paid_receipts_v1 "
                "WHERE action_id='real-work'").fetchone()
            paid = json.loads(paid_row[0]) if paid_row else None
            ledger_legs = c.execute(
                "SELECT COUNT(*) FROM economic_ledger_entries "
                "WHERE transaction_id=?",
                (paid["transaction_id"],)).fetchone()[0] if paid else 0
        pytest.fail(
            "P1 mixed-provenance recovery committed despite duplicate start: "
            f"clock_delta={(after.simulation_time-before.simulation_time).total_seconds()}s; "
            f"bodies_changed={advanced_bodies}/12; work_records={work_count}; "
            f"payroll_legs={ledger_legs}; "
            f"worker_balance={econ.get_account(worker_wallet.account_id).balance_minor}; "
            f"manager_balance={econ.get_account(manager_wallet.account_id).balance_minor}; "
            f"loan_status={finance.get(loan.loan_id).status.value}; "
            f"fee={json.loads(fee_row['outcome_json']) if fee_row else None}"
        )

    # For independent damage beyond actor-only JSON, no partial commit.
    assert store.load_world(world.world_id) == before
    assert all(store.load_character(p.character_id).model_dump_json()
               == before_bodies[p.character_id] for p in people)
    assert econ.get_account(org.treasury_account_id).balance_minor == 100
    assert econ.get_account(worker_wallet.account_id).balance_minor == 0
    assert econ.get_account(manager_wallet.account_id).balance_minor == 0
    assert finance.get(loan.loan_id) == before_loan
    assert orgs.get_order(order.order_id).status == OrganizationProductionStatus.ACTIVE
    assert [(x.resource_type, x.quantity)
            for x in orgs.list_resources(org.organization_id)] == [("grain", 10)]
    with store._connect() as c:
        assert c.execute("SELECT COUNT(*) FROM work_records").fetchone()[0] == 0
        assert c.execute("SELECT COUNT(*) FROM core_activity_paid_receipts_v1").fetchone()[0] == 0
        assert c.execute("SELECT COUNT(*) FROM core_activity_boundaries_v1 "
                         "WHERE boundary_id=?", (request.boundary_id,)).fetchone()[0] == 0

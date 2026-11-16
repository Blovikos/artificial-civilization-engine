from datetime import timedelta

from app.experiments.economic_activity import EnterpriseWorkplace, work_opportunities
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.individual_economic_agency import NeedsAwareWorkProvider, WorkOpportunity
from app.simulation.paid_work_commitment import PaidWorkCommitment

from test_organization_employment import enterprise


def test_paid_sessions_change_later_shift_choice_and_result(tmp_path):
    store, world, manager, worker, outsider, economy, orgs, org, employment, contract, order, wallet = (
        enterprise(tmp_path)
    )
    start = world.simulation_time
    orgs.cancel_production(order.order_id, manager.character_id, start)
    first = employment.record_work(contract.contract_id, worker.character_id, 350, start, "day-one")
    assert employment.record_work(
        contract.contract_id, worker.character_id, 350, start, "day-one",
    ).work_record_id == first.work_record_id
    paid_plan = PaidWorkCommitment(store, world.world_id)
    at = start + timedelta(days=2)
    request = WorkOpportunity(
        actor_id=worker.character_id, contract_id=contract.contract_id,
        location_id="mill", workplace_location_id="mill",
        wallet_minor=700, wage_minor=100, initiative=0.5, energy=1, hunger=0,
        paid_duration_seconds=100,
    )
    assert paid_plan.decide(request, at=at).action == "decline"

    employment.record_work(
        contract.contract_id, worker.character_id, 350, start + timedelta(days=1), "day-two",
    )
    assert economy.get_account(wallet.account_id).balance_minor == request.wallet_minor
    assert NeedsAwareWorkProvider().decide(request).action == "decline"
    reloaded = PaidWorkCommitment(SQLiteStore(tmp_path / "enterprise.sqlite3"), world.world_id)
    assert reloaded.decide(request, at=at).action == "work"
    assert reloaded.decide(request, at=start + timedelta(days=5)).action == "decline"
    assert reloaded.decide(request, at=start + timedelta(days=1)).action == "decline"
    assert reloaded.decide(request.model_copy(update={"actor_id": outsider.character_id}), at=at).action == "decline"
    assert reloaded.decide(request.model_copy(update={"contract_id": "other"}), at=at).action == "decline"
    assert PaidWorkCommitment(store, "other-world").decide(request, at=at).action == "decline"
    assert reloaded.decide(request.model_copy(update={"hunger": 0.95}), at=at).action == "decline"
    assert reloaded.decide(request.model_copy(update={"energy": 0.1}), at=at).action == "decline"

    world.simulation_time = at
    worker.traits["initiative"] = 0.5
    worker.body.hunger = 0
    worker.body.energy = 1
    store.save_character(worker)
    store.save_world(world)
    job = EnterpriseWorkplace(
        org.organization_id, manager.character_id, worker.character_id,
        order.facility_id, contract.contract_id, order.recipe,
    )
    result = work_opportunities(
        store, world, [manager, worker], [job], day=2, individual_work=True,
        paid_work_commitment=reloaded,
    )
    assert result["work_choices_reinforced_by_pay"] == 1
    assert result["reinforced_work_committed"] == result["orders_completed"] == 1
    assert economy.get_account(wallet.account_id).balance_minor == 800

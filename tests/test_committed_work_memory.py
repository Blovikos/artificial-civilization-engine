"""Completed payroll, not proposed labor, becomes actor-private experience."""
from datetime import timedelta

from app.persistence.sqlite_store import SQLiteStore
from app.simulation.resident_experience import ResidentExperienceEngine
from test_organization_employment import enterprise


def test_verified_wages_become_private_replay_safe_memory(tmp_path):
    store, world, manager, worker, outsider, economy, orgs, org, employment, contract, order, wallet = enterprise(tmp_path)
    start = world.simulation_time
    history = ResidentExperienceEngine(store)
    assert history.record_day(world.world_id, 0, start, [worker.character_id]) == 0
    orgs.cancel_production(order.order_id, manager.character_id, start)
    first = employment.record_work(contract.contract_id, worker.character_id, 350, start, "first-paid")
    assert first.wage_paid_minor > 0 and first.transaction_id
    assert history.record_day(world.world_id, 0, start, [worker.character_id]) == 1
    own = history.private_context(world.world_id, worker.character_id)
    assert own["personal_intention"] == "Reconsider paid work using personally completed, verified shifts."
    assert own["recent_experiences"][0]["tags"] == ["success", "work", "paid"]
    assert history.private_context(world.world_id, outsider.character_id)["recent_experiences"] == []
    assert history.private_context(world.world_id, manager.character_id)["recent_experiences"] == []

    reloaded = ResidentExperienceEngine(SQLiteStore(tmp_path / "enterprise.sqlite3"))
    assert reloaded.record_day(world.world_id, 0, start, [worker.character_id]) == 0
    assert reloaded.private_context(world.world_id, worker.character_id) == own

    second_time = start + timedelta(days=1)
    employment.record_work(contract.contract_id, worker.character_id, 350, second_time, "second-paid")
    assert reloaded.record_day(world.world_id, 1, second_time, [worker.character_id]) == 1
    later = reloaded.private_context(world.world_id, worker.character_id)
    assert len(later["recent_experiences"]) == 2
    assert later["personal_intention"] == own["personal_intention"]
    assert reloaded.record_day(world.world_id, 1, second_time, [worker.character_id]) == 0


def test_unpaid_or_unverified_records_do_not_become_paid_memories(tmp_path):
    store, world, manager, worker, outsider, economy, orgs, org, employment, contract, order, wallet = enterprise(tmp_path)
    history = ResidentExperienceEngine(store)
    start = world.simulation_time
    with store._connect() as c:
        c.execute(
            "INSERT INTO work_records VALUES (?,?,?,?,?)",
            ("fake-no-receipt", world.world_id, contract.contract_id,
             "fake-no-receipt", '{"work_record_id":"fake-no-receipt","worker_character_id":"'
             + worker.character_id + '","occurred_at":"' + start.isoformat()
             + '","wage_paid_minor":100,"transaction_id":"nonexistent"}'),
        )
    assert history.record_day(world.world_id, 0, start, [worker.character_id]) == 0
    assert history.private_context(world.world_id, worker.character_id)["recent_experiences"] == []

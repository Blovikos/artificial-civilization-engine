"""#151 v3 restart probes across worker consent, input reservation and eaten stock."""
from dataclasses import replace
from datetime import timedelta

import pytest

from app.simulation.individual_economic_agency import HarvestChoice, WorkChoice
from app.simulation.organizations import OrganizationEngine
from app.domain.organization import OrganizationProductionStatus
from app.persistence.sqlite_store import SQLiteStore
from test_six_firm_transactional_time import _six_firms
from test_v3_economic_slots import _reach, _head, _snapshot


def _reopen(fixture):
    reopened = SQLiteStore(fixture.store.database_path)
    return replace(fixture, store=reopened, world=reopened.load_world(fixture.world.world_id))


def test_manager_offer_then_independent_worker_declines_no_time_or_loan(tmp_path):
    f = _six_firms(tmp_path / "worker-refusal", fee=20)
    dispatcher = f.dispatcher()
    world, ap, token = _reach(dispatcher, "harvest")
    job = sorted(f.jobs, key=lambda x: x.manager_id)[0]

    class Refusal:
        seen = []

        def decide(self, opportunity):
            self.seen.append(opportunity.actor_id)
            return HarvestChoice(quantity=int(opportunity.actor_id == job.manager_id),
                                 reason="Independent manager offer or worker refusal")

    refusal = Refusal()
    dispatcher.economic.harvest_policy.provider = refusal
    before = _snapshot(f)
    result = dispatcher.step()
    assert result.status == "worker_declined"
    assert refusal.seen == [job.manager_id, job.worker_id]
    assert len(result.receipt_ids) == 1 and result.receipt_ids[0].startswith("harvest-agreement:")
    assert _snapshot(f) == before
    with f.store._connect() as c:
        agreements = c.execute(
            "SELECT status FROM harvest_service_agreements_v1 WHERE world_id=?",
            (f.world.world_id,),
        ).fetchall()
        accepted = c.execute(
            "SELECT consent_json FROM v3_economic_worker_consents WHERE world_id=?",
            (f.world.world_id,),
        ).fetchall()
    assert [x["status"] for x in agreements] == ["offered"]
    assert len(accepted) == 1
    d2 = _reopen(f).dispatcher()
    d2.economic.harvest_policy.provider = type("Forbidden", (), {
        "decide": lambda self, request: (_ for _ in ()).throw(
            AssertionError("Already decided worker cannot reconsider after restart")
        ),
    })()
    assert d2.economic.run(f.store.load_world(f.world.world_id), ap, token) == result
    assert _snapshot(f) == before


def test_reserved_production_reuses_same_order_after_restart_and_wage(tmp_path, monkeypatch):
    f = _six_firms(tmp_path / "work-reservation", fee=0)
    dispatcher = f.dispatcher()
    world, ap, token = _reach(dispatcher, "work")
    dispatcher.economic.work_policy = type("VoluntaryWork", (), {
        "decide": lambda self, req: WorkChoice(action="work", reason="Worker independently accepts"),
    })()
    original = dispatcher.economic._action

    def fail_after_reservation(*args, **kwargs):
        raise RuntimeError("after reserved production input before worker action")

    monkeypatch.setattr(dispatcher.economic, "_action", fail_after_reservation)
    before = _snapshot(f)
    with pytest.raises(RuntimeError, match="reserved production"):
        dispatcher.step()
    with f.store._connect() as c:
        active = c.execute(
            "SELECT order_id FROM organization_production_orders WHERE status='active'"
        ).fetchall()
        reserved = c.execute(
            "SELECT COUNT(*) AS n FROM organization_production_reservations"
        ).fetchone()["n"]
    assert len(active) == 1 and reserved > 0
    assert _snapshot(f)[0] == before[0]
    assert f.store.load_world(f.world.world_id).simulation_time == world.simulation_time

    monkeypatch.setattr(dispatcher.economic, "_action", original)
    restarted = _reopen(f)
    runner = restarted.dispatcher()
    runner.economic.work_policy = type("Forbidden", (), {
        "decide": lambda self, req: (_ for _ in ()).throw(
            AssertionError("Frozen work consent must not be sampled twice")
        ),
    })()
    completed = runner.step()
    assert completed.operation == "work"
    assert completed.status in ("committed", "domain_rejected")
    assert completed.action_id
    with restarted.store._connect() as c:
        orders = c.execute(
            "SELECT order_id FROM organization_production_orders"
        ).fetchall()
        wage_attributions = c.execute(
            "SELECT COUNT(*) AS n FROM production_payroll_attributions WHERE world_id=?",
            (f.world.world_id,),
        ).fetchone()["n"]
    assert [x["order_id"] for x in orders] == [active[0]["order_id"]]
    # The Core work validator, not the dispatcher, decides wage eligibility.
    assert wage_attributions == int(completed.status == "committed")
    after = _snapshot(restarted)
    assert runner.economic.run(restarted.store.load_world(f.world.world_id), ap, token) == completed
    assert _snapshot(restarted) == after


def test_paid_food_eaten_after_purchase_once_for_all_twelve(tmp_path):
    f = _six_firms(tmp_path / "purchase-eaten", h=6, fee=0)
    job = sorted(f.jobs, key=lambda x: x.manager_id)[0]
    OrganizationEngine(f.store).issue_resource(
        job.organization_id, job.manager_id, job.facility_id, "flour",
        "Explicit paid food fixture provision", 6, "units",
        "test_only_auditable_initial_endowment", f.world.simulation_time,
    )
    buyer = f.store.load_character("resident-000")
    buyer.body.hunger = 0.6
    f.store.save_character(buyer)
    dispatcher = f.dispatcher()
    _reach(dispatcher, "prework_market")
    bought = []
    for _ in range(6 + 6):
        result = dispatcher.step()
        if result.operation == "buy" and result.status == "committed":
            bought.append(result)
    assert any(x.actor_id == "resident-000" for x in bought)
    world, ap, token = _head(dispatcher)
    assert ap.phase == "prework_market" and token == "econ:12"
    before = world.simulation_time
    meal = dispatcher.step()
    assert meal.operation == "eat" and meal.actor_id == "resident-000"
    assert meal.status == "committed", meal
    assert f.store.load_world(f.world.world_id).simulation_time == before + timedelta(seconds=1800)
    with f.store._connect() as c:
        eaten = c.execute(
            "SELECT COUNT(*) AS n FROM household_food_consumption "
            "WHERE world_id=? AND buyer_character_id=? AND local_day=0",
            (f.world.world_id, "resident-000"),
        ).fetchone()["n"]
    assert eaten == 1
    restarted = _reopen(f)
    again = restarted.dispatcher()
    after = _snapshot(restarted)
    assert again.economic.run(restarted.store.load_world(f.world.world_id), ap, token) == meal
    assert _snapshot(restarted) == after



def test_postwork_retail_window_uses_frozen_manager_slot_and_restart(tmp_path):
    f = _six_firms(tmp_path / "postwork-restart", h=6, fee=0)
    d = f.dispatcher()
    world, ap, token = _reach(d, "postwork_market")
    assert token == "econ:0" and world.simulation_time >= ap.opens
    before_time = world.simulation_time
    decision = d.step()
    assert decision.phase == "postwork_market"
    assert decision.operation == "list"
    assert decision.status in ("committed", "no_offer", "market_rejected")
    assert f.store.load_world(f.world.world_id).simulation_time == before_time
    restarted = _reopen(f)
    d2 = restarted.dispatcher()
    after = _snapshot(restarted)
    assert d2.economic.run(restarted.store.load_world(f.world.world_id), ap, token) == decision
    assert _snapshot(restarted) == after

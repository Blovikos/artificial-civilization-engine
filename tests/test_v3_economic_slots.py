"""Economist #151: committed v3 decisions, not observer or scenario-loop replay."""
from dataclasses import replace
from datetime import timedelta

import pytest

from app.experiments.v3_dispatch import next_slot
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.individual_economic_agency import HarvestChoice, WorkChoice
from app.simulation.organizations import OrganizationEngine
from test_six_firm_transactional_time import _six_firms, _counts


def _head(dispatcher):
    world = dispatcher.store.load_world(dispatcher.world_id)
    with dispatcher.store._connect() as c:
        ap, token = next_slot(c, dispatcher.world_id)
    return world, ap, token


def _reach(dispatcher, phase):
    for _ in range(160):
        world, ap, token = _head(dispatcher)
        if ap.day == 0 and ap.phase == phase and world.simulation_time >= ap.opens:
            return world, ap, token
        dispatcher.step()
    raise AssertionError(f"Failed to reach {phase}: {_head(dispatcher)}")


class OneUnit:
    def decide(self, request):
        return HarvestChoice(quantity=1, reason="Independent one-unit consent")


class RejectUnexpectedDecision:
    def decide(self, request):
        raise AssertionError("Intent already persisted; no provider retry allowed")


def _snapshot(fixture):
    with fixture.store._connect() as c:
        c1 = c.execute("SELECT COUNT(*) AS n FROM enterprise_purchases WHERE world_id=?",
                       (fixture.world.world_id,)).fetchone()["n"]
        c2 = c.execute("SELECT COUNT(*) AS n FROM harvest_service_payments_v1 WHERE world_id=?",
                       (fixture.world.world_id,)).fetchone()["n"]
        c3 = c.execute("SELECT COUNT(*) AS n FROM renewable_harvests").fetchone()["n"]
        c4 = c.execute("SELECT COUNT(*) AS n FROM organization_production_orders").fetchone()["n"]
    return (_counts(fixture.store, fixture.world.world_id),
            fixture.store.load_world(fixture.world.world_id).model_dump_json(),
            c1, c2, c3, c4)


@pytest.mark.parametrize("h,fee", [(6, 0), (12, 20)])
def test_fixed_public_plan_reopens_unmodified_with_paired_cohorts(tmp_path, h, fee):
    f = _six_firms(tmp_path / f"plan-{h}-{fee}", h=h, fee=fee)
    runner = f.dispatcher()
    with f.store._connect() as c:
        rows = c.execute(
            "SELECT phase,operation,COUNT(*) AS n FROM v3_economic_slot_plan "
            "WHERE world_id=? GROUP BY phase,operation ORDER BY phase,operation",
            (f.world.world_id,),
        ).fetchall()
        counts = {(r["phase"], r["operation"]): r["n"] for r in rows}
    assert counts == {
        ("harvest", "harvest"): 6, ("work", "work"): 6,
        ("prework_market", "list"): 6, ("postwork_market", "list"): 6,
        ("prework_market", "buy"): h, ("postwork_market", "buy"): h,
        ("prework_market", "eat"): h, ("postwork_market", "eat"): h,
    }
    reopened = SQLiteStore(f.store.database_path)
    restarted = replace(f, store=reopened, world=reopened.load_world(f.world.world_id))
    again = restarted.dispatcher()
    assert _head(runner) == _head(again)
    bad = replace(restarted, invited_buyers=frozenset({"resident-000"}))
    with pytest.raises(ValueError, match="immutable slot plan"):
        bad.dispatcher()


@pytest.mark.parametrize("fee", [0, 20])
def test_harvest_receipts_one_payment_and_600_seconds_after_reopen(tmp_path, fee):
    f = _six_firms(tmp_path / f"harvest-{fee}", fee=fee)
    d = f.dispatcher()
    world, ap, token = _reach(d, "harvest")
    d.economic.harvest_policy.provider = OneUnit()
    before = _counts(f.store, f.world.world_id)
    start = world.simulation_time
    result = d.step()
    assert result.operation == "harvest" and result.status == "committed"
    assert result.action_id is not None
    assert f.store.load_world(f.world.world_id).simulation_time == start + timedelta(seconds=600)
    with f.store._connect() as c:
        wages = c.execute(
            "SELECT amount_minor FROM harvest_service_payments_v1 WHERE action_id=?",
            (result.action_id,),
        ).fetchall()
        material = c.execute("SELECT COUNT(*) AS n FROM renewable_harvests").fetchone()["n"]
    assert [r["amount_minor"] for r in wages] == [fee]
    assert material == 1
    after = _snapshot(f)
    assert after[0][1] == before[1]  # balanced money stays inside the world.
    restarted_store = SQLiteStore(f.store.database_path)
    restarted_fixture = replace(
        f, store=restarted_store,
        world=restarted_store.load_world(f.world.world_id),
    )
    restored = restarted_fixture.dispatcher()
    restored.economic.harvest_policy.provider = RejectUnexpectedDecision()
    same = restored.economic.run(restarted_fixture.world, ap, token)
    assert same == result
    assert _snapshot(restarted_fixture) == after


def test_offer_and_accept_crash_reuses_frozen_intent_without_second_wage(tmp_path, monkeypatch):
    f = _six_firms(tmp_path / "offer-crash", fee=20)
    d = f.dispatcher()
    world, ap, token = _reach(d, "harvest")
    d.economic.harvest_policy.provider = OneUnit()
    before = _snapshot(f)
    original = d.economic._action

    def crash(*args, **kwargs):
        raise RuntimeError("after durable offer and acceptance")

    monkeypatch.setattr(d.economic, "_action", crash)
    with pytest.raises(RuntimeError, match="durable offer"):
        d.step()
    assert _snapshot(f) == before
    with f.store._connect() as c:
        agreements = c.execute(
            "SELECT status FROM harvest_service_agreements_v1 WHERE world_id=?",
            (f.world.world_id,),
        ).fetchall()
    assert len(agreements) == 1 and agreements[0]["status"] == "accepted"
    monkeypatch.setattr(d.economic, "_action", original)
    d.economic.harvest_policy.provider = RejectUnexpectedDecision()
    result = d.step()
    assert result.status == "committed"
    assert d.economic.run(f.store.load_world(f.world.world_id), ap, token) == result
    with f.store._connect() as c:
        assert c.execute("SELECT COUNT(*) AS n FROM harvest_service_agreements_v1").fetchone()["n"] == 1
        assert c.execute("SELECT COUNT(*) AS n FROM harvest_service_payments_v1").fetchone()["n"] == 1


def test_market_purchase_crash_after_settlement_recovers_one_stock_and_transfer(tmp_path, monkeypatch):
    f = _six_firms(tmp_path / "purchase-crash", h=6, fee=0)
    job = f.jobs[0]
    OrganizationEngine(f.store).issue_resource(
        job.organization_id, job.manager_id, job.facility_id,
        "flour", "Test opening edible stock", 6, "units",
        "test_fixture_endowment", f.world.simulation_time,
    )
    hungry = f.store.load_character("resident-000")
    hungry.body.hunger = 0.55  # Initial physical stratum, before virtual time.
    f.store.save_character(hungry)
    d = f.dispatcher()
    _reach(d, "prework_market")
    # Exactly one manager listing decision per step.
    for i in range(6):
        result = d.step()
        assert result.phase == "prework_market"
        assert result.operation == "list"
    world, ap, token = _head(d)
    assert token == "econ:6"
    first_buyer = d.economic.household._request(f.world.world_id, "resident-000", 0)
    assert first_buyer.offers  # Actual local owned stock was offered.
    original = d.economic._finish

    def crash_after_payment(appointment, slot, status, action_id=None, receipts=()):
        if slot["operation"] == "buy" and status == "committed":
            raise RuntimeError("after purchase commit before journal")
        return original(appointment, slot, status, action_id, receipts)

    monkeypatch.setattr(d.economic, "_finish", crash_after_payment)
    with pytest.raises(RuntimeError, match="before journal"):
        d.step()
    before_replay = _snapshot(f)
    monkeypatch.setattr(d.economic, "_finish", original)
    recovered = d.step()
    assert recovered.operation == "buy" and recovered.status == "committed"
    assert len(recovered.receipt_ids) == 3
    assert _snapshot(f) == before_replay
    assert d.economic.run(f.store.load_world(f.world.world_id), ap, token) == recovered


def test_voluntary_no_offer_and_missed_slots_are_terminal_without_fake_seconds(tmp_path):
    f = _six_firms(tmp_path / "no-offer", fee=0, regeneration=0)
    d = f.dispatcher()
    world, ap, token = _reach(d, "harvest")
    d.economic.harvest_policy.provider = type("Decline", (), {
        "decide": lambda self, request: HarvestChoice(quantity=0, reason="Voluntary no offer"),
    })()
    start = world.simulation_time
    result = d.step()
    assert result.status in ("manager_no_offer", "source_unavailable")
    assert f.store.load_world(f.world.world_id).simulation_time == start
    assert d.economic.run(f.store.load_world(f.world.world_id), ap, token) == result
    assert f.store.load_world(f.world.world_id).simulation_time == start

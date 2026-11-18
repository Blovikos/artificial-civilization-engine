"""#141: real six-firm entry point, not an isolated empty Core time queue."""
from datetime import timedelta
import sqlite3

import pytest

from app.domain.models import ActionProposal, EventType
from app.experiments.renewable_economy import renewable_trial, SixFirmTimeFixture
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.causal_time import (
    CoreWorldIntervalEngine, CoreWorldIntervalRequestV1, WorldIntervalBlocked,
)
from app.simulation.engine import SimulationEngine
from app.simulation.enterprise import EnterpriseEngine
from app.simulation.organizations import OrganizationEngine
from app.simulation.six_firm_transactional_time import SixFirmTransactionalWorldTime
from app.simulation.supply_chain import SupplyChainEngine
from app.simulation.world_scheduler import WorldSimulationScheduler


def _six_firms(root, *, h=12, fee=0, regeneration=6):
    fixture = renewable_trial(
        output=root, seed=77, days=30,
        adaptive=True, regeneration_per_day=regeneration,
        individual_households=True, individual_work_and_harvest=True,
        harvest_reserve_batches=4, coordinated_labor_market=True,
        firm_cash_discipline=True, individual_recovery=True,
        sequential_care=True, paid_morning_care=True,
        paid_food_world_time=True, finite_community_food=True,
        community_meals_per_location=0, food_capacity_profile="dense-meals",
        opening_wallet_minor=100, opening_flour_per_mill=0,
        study_food_invites=h, timed_harvest_fee_minor=fee,
        transactional_world_time_setup=True,
    )
    assert isinstance(fixture, SixFirmTimeFixture)
    assert len(fixture.jobs) == 6 and len(fixture.residents) == 12
    assert len(fixture.invited_buyers) == h
    assert fixture.world.tick_duration_seconds == 60
    assert fixture.paired_order.public_policy()["schema"] == "ace.paired_public_offer_order.v1"
    return fixture


def _scheduler(fixture, *, quiet=True):
    engine = SimulationEngine(fixture.store)
    hooks = SixFirmTransactionalWorldTime(
        fixture.store, fixture.world.world_id, quiet_authorized=lambda: quiet,
    )
    runner = WorldSimulationScheduler(
        engine, quiet_interval_engine=CoreWorldIntervalEngine(engine, hooks),
    )
    return runner, hooks


def _request(world, key="six-firm-boundary", *, cap=3600):
    return CoreWorldIntervalRequestV1(
        world_id=world.world_id, interval_id=key,
        start_utc=world.simulation_time, expected_tick=world.simulation_tick,
        max_seconds=cap,
    )


def _counts(store, world_id):
    with store._connect() as c:
        return (
            c.execute("SELECT COUNT(*) AS n FROM economic_ledger_entries WHERE world_id=?",
                      (world_id,)).fetchone()["n"],
            c.execute("SELECT SUM(balance_minor) AS n FROM economic_accounts WHERE world_id=?",
                      (world_id,)).fetchone()["n"],
        )


def _bodies(fixture):
    return [fixture.store.load_character(p.character_id).body.model_dump_json()
            for p in fixture.residents]


def _make_real_900s_shipment(fixture, *, job_index=0):
    """Use existing initial endowment and real manager/route/stock validators."""
    store, world = fixture.store, fixture.world
    job = fixture.jobs[job_index]
    manager = store.load_character(job.manager_id)
    home = manager.body.location_id
    dest = world.locations[home].properties["exits"][0]
    manager.known_exits[home] = [dest]
    store.save_character(manager)  # Explicit local route knowledge before dispatch.
    orgs = OrganizationEngine(store)
    facility = orgs.register_facility(
        job.organization_id, job.manager_id, dest, "Receiving warehouse",
        "workshop", occurred_at=world.simulation_time,
    )
    world.properties["shipment_seconds_per_edge"] = 900
    store.save_world(world)
    available = next(s for s in orgs.list_resources(job.organization_id, home)
                     if s.resource_type == job.recipe.inputs[0].resource_type)
    service = SupplyChainEngine(store, EnterpriseEngine(store))
    shipped = service.dispatch(
        job.organization_id, job.manager_id, job.facility_id,
        facility.facility_id, available.stack_id, 2, [home, dest],
        world.simulation_time, f"900s-shipment:{job_index}",
    )
    assert shipped.arrives_at == world.simulation_time + timedelta(seconds=900)
    assert shipped.received_stack_id is None
    fixture.residents[:] = [store.load_character(f"resident-{i:03d}")
                            for i in range(12)]
    return shipped, service


def test_real_six_firm_shipment_clips_3600_to_900_and_survives_restart(tmp_path):
    f = _six_firms(tmp_path / "six-firm")
    shipped, service = _make_real_900s_shipment(f)
    start = f.world.simulation_time
    before_money = _counts(f.store, f.world.world_id)
    old_bodies = [p.body.model_copy(deep=True) for p in f.residents]
    runner, _ = _scheduler(f)
    request = _request(f.world)
    receipt = runner.run_quiet_interval(request, f.world, f.residents)
    assert receipt.duration_seconds == 900
    assert f.world.simulation_time == start + timedelta(seconds=900)
    assert f.world.simulation_tick == receipt.new_tick
    delivered = service.get_shipment(shipped.shipment_id)
    assert delivered.received_stack_id is not None
    resources = OrganizationEngine(f.store).list_resources(delivered.organization_id)
    assert sum(s.quantity for s in resources
               if s.stack_id == delivered.received_stack_id) == 2
    assert _counts(f.store, f.world.world_id) == before_money
    events = [e for e in f.store.list_events(f.world.world_id)
              if e.event_type == EventType.ORGANIZATION_SHIPMENT_DELIVERED
              and e.payload.get("shipment_id") == shipped.shipment_id]
    assert len(events) == 1
    assert f"world-event:{events[0].event_id}" in receipt.domain_receipt_ids
    assert len(receipt.domain_receipt_ids) == 1
    for person, old in zip(f.residents, old_bodies):
        assert person.body.hunger == pytest.approx(min(1, old.hunger + .03 * .25))
        assert person.body.thirst == pytest.approx(min(1, old.thirst + .05 * .25))
        assert person.body.energy == pytest.approx(max(0, old.energy - .02 * .25))
    restarted = SQLiteStore(f.store.database_path)
    world, people = restarted.load_world(f.world.world_id), [
        restarted.load_character(f"resident-{i:03d}") for i in range(12)
    ]
    runner2 = WorldSimulationScheduler(
        SimulationEngine(restarted),
        quiet_interval_engine=CoreWorldIntervalEngine(
            SimulationEngine(restarted), SixFirmTransactionalWorldTime(
                restarted, f.world.world_id, quiet_authorized=lambda: True,
            )
        ),
    )
    assert runner2.run_quiet_interval(request, world, people) == receipt
    assert _counts(restarted, f.world.world_id) == before_money
    assert service.get_shipment(shipped.shipment_id).received_stack_id == delivered.received_stack_id
    assert len([e for e in restarted.list_events(f.world.world_id)
                if e.event_type == EventType.ORGANIZATION_SHIPMENT_DELIVERED
                and e.payload.get("shipment_id") == shipped.shipment_id]) == 1
    with pytest.raises(WorldIntervalBlocked, match="different request"):
        runner2.run_quiet_interval(_request_dummy_changed(request), world, people)


def _request_dummy_changed(req):
    return req.__class__(
        world_id=req.world_id, interval_id=req.interval_id, start_utc=req.start_utc,
        expected_tick=req.expected_tick, max_seconds=901,
    )


def test_sql_failure_after_real_delivery_rolls_back_clock_stock_receipt_and_bodies(
        tmp_path, monkeypatch):
    f = _six_firms(tmp_path / "rollback", regeneration=0)
    shipment, _ = _make_real_900s_shipment(f)
    runner, hooks = _scheduler(f)
    before_world = f.store.load_world(f.world.world_id).model_dump_json()
    bodies = _bodies(f)
    before_money = _counts(f.store, f.world.world_id)
    before_events = len(f.store.list_events(f.world.world_id))
    base = hooks.shipments.advance_world

    def broken(*args, **kwargs):
        assert len(base(*args, **kwargs)) == 1
        raise sqlite3.OperationalError("fault after shipment delivery insert")

    monkeypatch.setattr(hooks.shipments, "advance_world", broken)
    with pytest.raises(sqlite3.OperationalError, match="fault after shipment"):
        runner.run_quiet_interval(_request(f.world), f.world, f.residents)
    assert f.store.load_world(f.world.world_id).model_dump_json() == before_world
    assert _bodies(f) == bodies
    assert _counts(f.store, f.world.world_id) == before_money
    assert len(f.store.list_events(f.world.world_id)) == before_events
    assert SupplyChainEngine(f.store, EnterpriseEngine(f.store)).get_shipment(
        shipment.shipment_id
    ).received_stack_id is None
    with f.store._connect() as c:
        assert c.execute("SELECT COUNT(*) AS n FROM core_world_intervals_v1").fetchone()["n"] == 0


def test_action_then_quiet_then_due_delivery_handoff(tmp_path):
    f = _six_firms(tmp_path / "handoff", regeneration=0)
    shipped, service = _make_real_900s_shipment(f)
    start = f.world.simulation_time
    action = ActionProposal(
        action_id="real-six-firm-ordinary-denial", world_id=f.world.world_id,
        actor_character_id=f.residents[0].character_id, action_type="claim",
        parameters={"object_id": "not-in-the-real-world"},
    )
    result = SimulationEngine(f.store).step(
        f.world, f.residents[0], action, world_characters=f.residents,
    )
    assert not result.result.accepted and result.result.failure_code == "target_unavailable"
    runner, _ = _scheduler(f)
    receipt = runner.run_quiet_interval(
        _request(f.world, "after-valid-denial"), f.world, f.residents,
    )
    assert receipt.duration_seconds == 840
    assert service.get_shipment(shipped.shipment_id).received_stack_id is not None
    assert f.world.simulation_time == start + timedelta(seconds=900)


@pytest.mark.parametrize("h", [6, 12])
def test_six_firm_invitation_does_not_change_all_twelve_natural_bodies(tmp_path, h):
    f = _six_firms(tmp_path / f"h{h}", h=h, fee=20, regeneration=6)
    prior = [p.body.model_copy(deep=True) for p in f.residents]
    runner, _ = _scheduler(f)
    receipt = runner.run_quiet_interval(_request(f.world, "H-natural"), f.world, f.residents)
    assert receipt.duration_seconds == 3600
    assert receipt.domain_receipt_ids == ()
    for p, b in zip(f.residents, prior):
        assert p.body.hunger == pytest.approx(min(1, b.hunger + .03))
        assert p.body.thirst == pytest.approx(min(1, b.thirst + .05))
        assert p.body.energy == pytest.approx(max(0, b.energy - .02))
    with f.store._connect() as c:
        # This table is created lazily by the legacy daily-needs writer.
        assert c.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='household_daily_needs'"
        ).fetchone() is None
        assert c.execute(
            "SELECT COUNT(*) AS n FROM enterprise_purchases WHERE world_id=?",
            (f.world.world_id,),
        ).fetchone()["n"] == 0


def test_unsupported_active_service_and_unattested_quiet_both_fail_closed(tmp_path):
    f = _six_firms(tmp_path / "unsupported", regeneration=0)
    with pytest.raises(WorldIntervalBlocked, match="Unsupported"):
        SixFirmTransactionalWorldTime(
            f.store, f.world.world_id, quiet_authorized=lambda: True,
            active_services=frozenset({"production", "shipment", "unsupported"}),
        )
    runner, _ = _scheduler(f, quiet=False)
    before = f.store.load_world(f.world.world_id)
    with pytest.raises(WorldIntervalBlocked, match="action-free"):
        runner.run_quiet_interval(_request(f.world), f.world, f.residents)
    assert f.store.load_world(f.world.world_id) == before


def test_red_issue144_sixteen_denials_cross_unsettled_900s_delivery(tmp_path):
    """Before #144: action time can bypass a due shipment at 900 seconds."""
    f = _six_firms(tmp_path / "due-action-red", regeneration=0)
    shipment, shipping = _make_real_900s_shipment(f)
    start = f.world.simulation_time
    engine = SimulationEngine(f.store)
    for i in range(16):
        action = ActionProposal(
            action_id=f"cross-due-{i}", world_id=f.world.world_id,
            actor_character_id=f.residents[0].character_id, action_type="claim",
            parameters={"object_id": "not-in-the-real-world"},
        )
        step = engine.step(f.world, f.residents[0], action, world_characters=f.residents)
        assert not step.result.accepted
    assert shipment.arrives_at == start + timedelta(seconds=900)
    # Desired invariant: no clock may pass an unprocessed delivery.
    assert f.world.simulation_time <= shipment.arrives_at
    assert shipping.get_shipment(shipment.shipment_id).received_stack_id is not None

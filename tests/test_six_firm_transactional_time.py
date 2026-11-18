"""#141: real six-firm entry point, not an isolated empty Core time queue."""
from datetime import timedelta
import json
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
from app.simulation.timed_renewable_harvest import TimedRenewableHarvestAuthority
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


def _action_engine(fixture, *, hooks=None, authority=None):
    # Voluntary action authority is independent of permission to declare quiet.
    hooks = hooks or SixFirmTransactionalWorldTime(
        fixture.store, fixture.world.world_id, quiet_authorized=lambda: False,
    )
    return SimulationEngine(
        fixture.store, timed_harvest_authority=authority, v3_domain_time=hooks,
    )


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
    result = _action_engine(f).step(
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



def _denial(f, action_id):
    return ActionProposal(
        action_id=action_id, world_id=f.world.world_id,
        actor_character_id=f.residents[0].character_id, action_type="claim",
        parameters={"object_id": "not-in-the-real-world"},
    )


def _exercise(f, action_id, seconds):
    return ActionProposal(
        action_id=action_id, world_id=f.world.world_id,
        actor_character_id=f.residents[0].character_id, action_type="exercise",
        parameters={"exercise_type": "endurance", "intensity": 0.3,
                    "duration_seconds": seconds},
    )


def _shipment_events(f, shipment):
    return [event for event in f.store.list_events(f.world.world_id)
            if event.event_type == EventType.ORGANIZATION_SHIPMENT_DELIVERED
            and event.payload.get("shipment_id") == shipment.shipment_id]


def test_issue144_sixteen_denials_settle_900s_delivery_once(tmp_path):
    """RED on ecbf03d: old code reaches 960s with shipment in_transit."""
    f = _six_firms(tmp_path / "due-action-green", regeneration=0)
    shipment, shipping = _make_real_900s_shipment(f)
    start = f.world.simulation_time
    before_money = _counts(f.store, f.world.world_id)
    old_bodies = [p.body.model_copy(deep=True) for p in f.residents]
    engine = _action_engine(f)
    actions = [_denial(f, f"cross-due-{i}") for i in range(16)]
    for i, action in enumerate(actions):
        result = engine.step(f.world, f.residents[0], action, world_characters=f.residents)
        assert not result.result.accepted
        assert f.world.simulation_time == start + timedelta(seconds=(i + 1) * 60)
        if i < 14:
            assert shipping.get_shipment(shipment.shipment_id).received_stack_id is None
        else:
            assert shipping.get_shipment(shipment.shipment_id).received_stack_id is not None
    assert shipment.arrives_at == start + timedelta(seconds=900)
    assert len(_shipment_events(f, shipment)) == 1
    event_id = _shipment_events(f, shipment)[0].event_id
    with f.store._connect() as c:
        rows = c.execute(
            "SELECT action_id,domain_receipts_json FROM core_action_time_settlements_v1 "
            "WHERE world_id=? ORDER BY rowid", (f.world.world_id,),
        ).fetchall()
        assert len(rows) == 16
        assert json.loads(rows[14]["domain_receipts_json"]) == [f"world-event:{event_id}"]
        assert json.loads(rows[15]["domain_receipts_json"]) == []
    assert _counts(f.store, f.world.world_id) == before_money
    for old, new in zip(old_bodies, f.residents):
        assert new.body.age_days == pytest.approx(old.age_days + 960 / 86400)
        assert f.store.load_character(new.character_id).body == new.body
    before = (f.store.load_world(f.world.world_id).model_dump_json(), _bodies(f))
    replay = _action_engine(f).step(f.world, f.residents[0], actions[14],
                                    world_characters=f.residents)
    assert not replay.result.accepted and replay.events == []
    assert (f.store.load_world(f.world.world_id).model_dump_json(), _bodies(f)) == before
    assert len(_shipment_events(f, shipment)) == 1
    with pytest.raises(ValueError, match="changed world, actor, type or parameters"):
        _action_engine(f).step(
            f.world, f.residents[0],
            ActionProposal(
                action_id=actions[14].action_id, world_id=f.world.world_id,
                actor_character_id=f.residents[0].character_id, action_type="claim",
                parameters={"object_id": "changed-target"},
            ),
            world_characters=f.residents,
        )
    assert (f.store.load_world(f.world.world_id).model_dump_json(), _bodies(f)) == before


def test_issue144_exact_900s_action_settles_stock_and_twelve_bodies(tmp_path):
    f = _six_firms(tmp_path / "exact", regeneration=0)
    shipment, service = _make_real_900s_shipment(f)
    start = f.world.simulation_time
    original = [p.body.model_copy(deep=True) for p in f.residents]
    money = _counts(f.store, f.world.world_id)
    action = _exercise(f, "exact-due-exercise", 900)
    step = _action_engine(f).step(f.world, f.residents[0], action,
                                  world_characters=f.residents)
    assert step.result.accepted
    assert f.world.simulation_time == start + timedelta(seconds=900)
    assert f.world.simulation_tick == 1
    assert len(_shipment_events(f, shipment)) == 1
    delivered = service.get_shipment(shipment.shipment_id)
    assert delivered.received_stack_id is not None
    assert _counts(f.store, f.world.world_id) == money
    for person, old in zip(f.residents, original):
        assert person.body.age_days == pytest.approx(old.age_days + 900 / 86400)
        assert f.store.load_character(person.character_id).body == person.body
    with f.store._connect() as c:
        row = c.execute(
            "SELECT domain_receipts_json FROM core_action_time_settlements_v1 "
            "WHERE action_id=?", (action.action_id,),
        ).fetchone()
        assert json.loads(row["domain_receipts_json"]) == [
            f"world-event:{_shipment_events(f, shipment)[0].event_id}"
        ]


def test_issue144_crossing_1200s_action_is_atomic_non_action(tmp_path):
    f = _six_firms(tmp_path / "cross1200", regeneration=0)
    shipment, service = _make_real_900s_shipment(f)
    before = f.store.load_world(f.world.world_id).model_dump_json()
    bodies = _bodies(f)
    money = _counts(f.store, f.world.world_id)
    events = len(f.store.list_events(f.world.world_id))
    action = _exercise(f, "cross-1200", 1200)
    with pytest.raises(WorldIntervalBlocked, match="crosses the next economic due"):
        _action_engine(f).step(f.world, f.residents[0], action,
                               world_characters=f.residents)
    assert f.store.load_world(f.world.world_id).model_dump_json() == before
    assert _bodies(f) == bodies and f.world.simulation_tick == 0
    assert _counts(f.store, f.world.world_id) == money
    assert len(f.store.list_events(f.world.world_id)) == events
    assert service.get_shipment(shipment.shipment_id).received_stack_id is None
    assert f.store.get_action_result(action.action_id) is None


def test_issue144_timed_harvest_crosses_due_without_material_or_body_debit(tmp_path):
    f = _six_firms(tmp_path / "harvest-cross", regeneration=0)
    shipment, service = _make_real_900s_shipment(f)
    for i in range(10):
        result = _action_engine(f).step(
            f.world, f.residents[0], _denial(f, f"harvest-prefix-{i}"),
            world_characters=f.residents,
        )
        assert not result.result.accepted
    assert f.world.simulation_time == shipment.arrives_at - timedelta(seconds=300)
    job = f.jobs[0]
    actor = next(p for p in f.residents if p.character_id == job.manager_id)
    source_id = next(sid for source_job, sid in f.sources
                     if source_job.organization_id == job.organization_id)
    from app.simulation.renewable_resources import RenewableResourceEngine
    nature = RenewableResourceEngine(f.store)
    stock = nature.get_source(source_id).available_quantity
    action = ActionProposal(
        action_id="harvest-cross-900", world_id=f.world.world_id,
        actor_character_id=actor.character_id, action_type="harvest_renewable",
        parameters={"source_id": source_id, "organization_id": job.organization_id,
                    "facility_id": job.facility_id, "local_day": 0, "quantity": 1},
    )
    before = f.store.load_world(f.world.world_id).model_dump_json()
    bodies = _bodies(f)
    with pytest.raises(WorldIntervalBlocked, match="crosses the next economic due"):
        _action_engine(f, authority=TimedRenewableHarvestAuthority()).step(
            f.world, actor, action, world_characters=f.residents,
        )
    assert f.store.load_world(f.world.world_id).model_dump_json() == before
    assert _bodies(f) == bodies
    assert nature.get_source(source_id).available_quantity == stock
    assert service.get_shipment(shipment.shipment_id).received_stack_id is None
    assert f.store.get_action_result(action.action_id) is None


def test_issue144_action_sql_fault_after_delivery_rolls_back_everything(tmp_path, monkeypatch):
    f = _six_firms(tmp_path / "action-rollback", regeneration=0)
    shipment, service = _make_real_900s_shipment(f)
    hooks = SixFirmTransactionalWorldTime(
        f.store, f.world.world_id, quiet_authorized=lambda: False,
    )
    old_advance = hooks.shipments.advance_world
    before = f.store.load_world(f.world.world_id).model_dump_json()
    bodies = _bodies(f)
    money = _counts(f.store, f.world.world_id)
    events = len(f.store.list_events(f.world.world_id))
    action = _exercise(f, "atomic-delivery-fault", 900)

    def after_domain_sql(*args, **kwargs):
        assert len(old_advance(*args, **kwargs)) == 1
        raise sqlite3.OperationalError("after domain delivery SQL")

    monkeypatch.setattr(hooks.shipments, "advance_world", after_domain_sql)
    with pytest.raises(sqlite3.OperationalError, match="after domain delivery"):
        _action_engine(f, hooks=hooks).step(
            f.world, f.residents[0], action, world_characters=f.residents,
        )
    assert f.store.load_world(f.world.world_id).model_dump_json() == before
    assert _bodies(f) == bodies and f.world.simulation_tick == 0
    assert _counts(f.store, f.world.world_id) == money
    assert len(f.store.list_events(f.world.world_id)) == events
    assert service.get_shipment(shipment.shipment_id).received_stack_id is None
    assert f.store.get_action_result(action.action_id) is None
    with f.store._connect() as c:
        assert c.execute("SELECT COUNT(*) FROM core_action_time_settlements_v1").fetchone()[0] == 0
    monkeypatch.setattr(hooks.shipments, "advance_world", old_advance)
    assert _action_engine(f, hooks=hooks).step(
        f.world, f.residents[0], action, world_characters=f.residents,
    ).result.accepted
    assert len(_shipment_events(f, shipment)) == 1


def test_issue144_due_at_head_restarts_and_drains_without_clock_or_metabolism(tmp_path):
    f = _six_firms(tmp_path / "due-at-restart", regeneration=0)
    shipment, service = _make_real_900s_shipment(f)
    # Import fixture for a previous unhandled exact-head checkpoint; this
    # seeds legacy persisted state, NOT an authorized new world-time action.
    f.world.simulation_time = shipment.arrives_at
    f.world.simulation_tick += 1
    f.store.save_world(f.world)
    before = f.store.load_world(f.world.world_id).model_dump_json()
    bodies = _bodies(f)
    money = _counts(f.store, f.world.world_id)
    restart = SQLiteStore(f.store.database_path)
    world = restart.load_world(f.world.world_id)
    people = [restart.load_character(f"resident-{i:03d}") for i in range(12)]
    engine = SimulationEngine(restart)
    hooks = SixFirmTransactionalWorldTime(
        restart, world.world_id, quiet_authorized=lambda: False,
    )
    runner = WorldSimulationScheduler(
        engine, quiet_interval_engine=CoreWorldIntervalEngine(engine, hooks),
    )
    receipt = runner.run_due_events(world, people)
    assert receipt.head_utc == shipment.arrives_at.isoformat()
    assert receipt.domain_receipt_ids == (
        f"world-event:{_shipment_events(f, shipment)[0].event_id}",
    )
    assert restart.load_world(world.world_id).model_dump_json() == before
    assert [restart.load_character(p.character_id).body.model_dump_json()
            for p in people] == bodies
    assert _counts(restart, world.world_id) == money
    assert service.get_shipment(shipment.shipment_id).received_stack_id is not None
    assert runner.run_due_events(world, people) == receipt
    assert len(_shipment_events(f, shipment)) == 1
    # A new real step may now progress past the delivery head.
    after = SimulationEngine(restart, v3_domain_time=hooks).step(
        world, people[0],
        ActionProposal(action_id="after-restart-due", world_id=world.world_id,
                       actor_character_id=people[0].character_id,
                       action_type="claim", parameters={"object_id": "missing"}),
        world_characters=people,
    )
    assert not after.result.accepted
    assert world.simulation_time == shipment.arrives_at + timedelta(seconds=60)


def test_issue144_due_at_head_fault_and_stale_cas_are_atomic(tmp_path, monkeypatch):
    f = _six_firms(tmp_path / "due-head-fault", regeneration=0)
    shipment, service = _make_real_900s_shipment(f)
    f.world.simulation_time = shipment.arrives_at
    f.world.simulation_tick += 1
    f.store.save_world(f.world)
    runner, hooks = _scheduler(f, quiet=False)
    snapshot = f.store.load_world(f.world.world_id).model_dump_json()
    bodies = _bodies(f)
    events = len(f.store.list_events(f.world.world_id))
    money = _counts(f.store, f.world.world_id)
    stale = f.residents[0].model_copy(deep=True)
    stale.body.hunger = min(1.0, stale.body.hunger + 0.1)
    with pytest.raises(WorldIntervalBlocked, match="population"):
        runner.run_due_events(f.world, [stale, *f.residents[1:]])
    original = hooks.shipments.advance_world

    def fault(*args, **kwargs):
        assert len(original(*args, **kwargs)) == 1
        raise sqlite3.OperationalError("due-head failure after SQL")

    monkeypatch.setattr(hooks.shipments, "advance_world", fault)
    with pytest.raises(sqlite3.OperationalError, match="due-head failure"):
        runner.run_due_events(f.world, f.residents)
    assert f.store.load_world(f.world.world_id).model_dump_json() == snapshot
    assert _bodies(f) == bodies
    assert _counts(f.store, f.world.world_id) == money
    assert len(f.store.list_events(f.world.world_id)) == events
    assert service.get_shipment(shipment.shipment_id).received_stack_id is None
    with f.store._connect() as c:
        assert c.execute("SELECT COUNT(*) FROM core_world_due_drains_v1").fetchone()[0] == 0
    monkeypatch.setattr(hooks.shipments, "advance_world", original)
    assert runner.run_due_events(f.world, f.residents) is not None
    assert len(_shipment_events(f, shipment)) == 1


def test_v3_rejects_second_production_advance_without_new_world_time(tmp_path):
    """#147 RED: a fresh legacy key cannot consume the same committed 900s twice."""
    from app.domain.production import ProductionRecipe, ResourceRequirement, ProductionStatus
    from app.simulation.economy import EconomicEngine
    from app.simulation.production import ProductionEngine, ProductionError

    f = _six_firms(tmp_path / "double-production", regeneration=0)
    shipment, _ = _make_real_900s_shipment(f)
    actor = f.residents[0]
    economy = EconomicEngine(f.store)
    economy.issue_resource(
        f.world.world_id, actor.body.location_id,
        "test-grain", "Test grain", 10, "kg",
        "explicit regression fixture stock", owner_character_id=actor.character_id,
    )
    prod = ProductionEngine(f.store)
    order = prod.start(
        f.world.world_id, actor.character_id,
        ProductionRecipe(
            recipe_id="regression-mill", name="Test mill",
            inputs=[ResourceRequirement(resource_type="test-grain", quantity=10, unit="kg")],
            output_resource_type="test-flour", output_name="Test flour",
            output_quantity=8, output_unit="kg", duration_seconds=1800,
        ),
        "start-regression",
    )
    start = f.world.simulation_time
    assert _action_engine(f).step(
        f.world, actor, _exercise(f, "exact-900-with-production", 900),
        world_characters=f.residents,
    ).result.accepted
    assert f.world.simulation_time == shipment.arrives_at == start + timedelta(seconds=900)
    assert prod.get_order(order.order_id).elapsed_seconds == 900
    assert prod.get_order(order.order_id).status == ProductionStatus.ACTIVE

    with pytest.raises(ProductionError, match="authoritative|trusted|Core|interval"):
        prod.advance_world(
            f.world.world_id, 900, f.world.simulation_time, "legacy-second-advance",
        )
    assert prod.get_order(order.order_id).elapsed_seconds == 900



def _general_production_1800(f):
    """Fixture-only initial material grant, tracked by the real inventory ledger."""
    from app.domain.production import ProductionRecipe, ResourceRequirement
    from app.simulation.economy import EconomicEngine
    from app.simulation.production import ProductionEngine

    actor = f.residents[0]
    EconomicEngine(f.store).issue_resource(
        f.world.world_id, actor.body.location_id,
        "test-grain", "Test grain", 10, "kg",
        "explicit issue-147 fixture stock", owner_character_id=actor.character_id,
    )
    engine = ProductionEngine(f.store)
    order = engine.start(
        f.world.world_id, actor.character_id,
        ProductionRecipe(
            recipe_id="issue147-mill", name="Test mill",
            inputs=[ResourceRequirement(resource_type="test-grain", quantity=10, unit="kg")],
            output_resource_type="test-flour", output_name="Test flour",
            output_quantity=8, output_unit="kg", duration_seconds=1800,
        ), "issue147-production-order",
    )
    return engine, order


def _production_event(f, event_type, order_id):
    return [e for e in f.store.list_events(f.world.world_id)
            if e.event_type == event_type and e.payload.get("order_id") == order_id]


def test_issue147_two_real_900s_intervals_produce_once_and_replay_zero(tmp_path):
    from app.domain.production import ProductionStatus
    from app.simulation.production import ProductionError

    f = _six_firms(tmp_path / "two-real-900s", regeneration=0)
    prod, order = _general_production_1800(f)
    start = f.world.simulation_time
    before_money = _counts(f.store, f.world.world_id)
    original_bodies = _bodies(f)
    stepper = _action_engine(f)
    a1 = _exercise(f, "real-production-900a", 900)
    a2 = _exercise(f, "real-production-900b", 900)

    assert stepper.step(f.world, f.residents[0], a1,
                        world_characters=f.residents).result.accepted
    assert f.world.simulation_time == start + timedelta(seconds=900)
    assert prod.get_order(order.order_id).elapsed_seconds == 900
    assert prod.get_order(order.order_id).status == ProductionStatus.ACTIVE
    assert len(_production_event(f, EventType.PRODUCTION_PROGRESS_UPDATED, order.order_id)) == 1
    with f.store._connect() as c:
        c.execute("BEGIN IMMEDIATE")
        with pytest.raises(ProductionError, match="trusted Core interval"):
            prod.advance_world(
                f.world.world_id, 900, f.world.simulation_time,
                "forged-same-store-connection", _connection=c,
            )

    assert stepper.step(f.world, f.residents[0], a2,
                        world_characters=f.residents).result.accepted
    assert f.world.simulation_time == start + timedelta(seconds=1800)
    done = prod.get_order(order.order_id)
    assert done.status == ProductionStatus.COMPLETED
    assert done.elapsed_seconds == 1800
    completed = _production_event(f, EventType.PRODUCTION_COMPLETED, order.order_id)
    assert len(completed) == 1
    assert len(_production_event(f, EventType.PRODUCTION_PROGRESS_UPDATED, order.order_id)) == 1
    output_id = completed[0].payload["output_stack_id"]
    with f.store._connect() as c:
        produced = c.execute(
            "SELECT quantity FROM resource_stacks WHERE stack_id=?", (output_id,)
        ).fetchone()
        assert produced is not None and produced["quantity"] == 8
        assert c.execute(
            "SELECT COUNT(*) FROM production_reservations WHERE order_id=?",
            (order.order_id,),
        ).fetchone()[0] == 0
        assert c.execute(
            "SELECT COUNT(*) FROM resource_stacks WHERE world_id=? AND resource_type='test-grain'",
            (f.world.world_id,),
        ).fetchone()[0] == 0
        advance_keys = c.execute(
            "SELECT idempotency_key FROM production_advances WHERE world_id=? ORDER BY created_at",
            (f.world.world_id,),
        ).fetchall()
        assert len(advance_keys) == 2
        assert {x["idempotency_key"] for x in advance_keys} == {
            f"world-interval:action:{a1.action_id}",
            f"world-interval:action:{a2.action_id}",
        }
    assert _counts(f.store, f.world.world_id) == before_money
    assert _bodies(f) != original_bodies

    # Rehydrate the actual writer and replay both action IDs; no third progress,
    # no new stock, no tick or body movement even under a new engine instance.
    store = SQLiteStore(f.store.database_path)
    world = store.load_world(f.world.world_id)
    people = [store.load_character(f"resident-{i:03d}") for i in range(12)]
    hooks = SixFirmTransactionalWorldTime(
        store, world.world_id, quiet_authorized=lambda: False,
    )
    restarted = SimulationEngine(store, v3_domain_time=hooks)
    clock = (world.simulation_time, world.simulation_tick)
    bodies = [p.body.model_dump_json() for p in people]
    for proposal in (a1, a2):
        assert restarted.step(world, people[0], proposal,
                              world_characters=people).result.accepted
    assert (world.simulation_time, world.simulation_tick) == clock
    assert [p.body.model_dump_json() for p in people] == bodies
    assert len(_production_event(f, EventType.PRODUCTION_COMPLETED, order.order_id)) == 1
    assert prod.get_order(order.order_id).elapsed_seconds == 1800
    with store._connect() as c:
        assert c.execute("SELECT COUNT(*) FROM resource_stacks WHERE stack_id=?",
                         (output_id,)).fetchone()[0] == 1


def _real_900s_freight_and_loan(f):
    """Three actual firms, employed driver, funded escrow and accepted credit."""
    from app.domain.freight import FreightStatus
    from app.domain.finance import LoanStatus
    from app.simulation.freight import FreightEngine
    from app.simulation.finance import EnterpriseFinanceEngine

    seller_job = f.jobs[0]
    seller_manager = f.store.load_character(seller_job.manager_id)
    source = seller_manager.body.location_id
    destination = f.world.locations[source].properties["exits"][0]
    def resident_location(character_id):
        return f.store.load_character(character_id).body.location_id

    buyer_job = next(
        j for j in f.jobs
        if j.organization_id != seller_job.organization_id
        and resident_location(j.manager_id) == destination
    )
    carrier_job = next(
        j for j in f.jobs
        if j.organization_id not in (seller_job.organization_id, buyer_job.organization_id)
        and resident_location(j.worker_id) == source
    )
    seller_manager.known_exits[source] = [destination]
    f.store.save_character(seller_manager)
    driver = f.store.load_character(carrier_job.worker_id)
    driver.known_exits[source] = [destination]
    if destination not in driver.known_location_ids:
        driver.known_location_ids.append(destination)
    f.store.save_character(driver)
    f.world.properties["shipment_seconds_per_edge"] = 900
    f.store.save_world(f.world)

    orgs = OrganizationEngine(f.store)
    stack = next(s for s in orgs.list_resources(seller_job.organization_id, source)
                 if s.quantity >= 2)
    now = f.world.simulation_time
    market = EnterpriseEngine(f.store)
    freight = FreightEngine(f.store, market)
    offered = freight.offer(
        seller_job.organization_id, seller_job.manager_id,
        buyer_job.organization_id, carrier_job.organization_id,
        seller_job.facility_id, buyer_job.facility_id,
        stack.stack_id, 2, 140, 30, [source, destination],
        now, now + timedelta(seconds=300), now + timedelta(seconds=600),
        "issue147-real-freight",
    )
    funded = freight.accept(offered.agreement_id, buyer_job.manager_id, now)
    assert funded.status == FreightStatus.FUNDED
    dispatched = freight.dispatch(offered.agreement_id, driver.character_id, now)
    assert dispatched.status == FreightStatus.IN_TRANSIT
    assert dispatched.arrives_at == now + timedelta(seconds=900)

    finance = EnterpriseFinanceEngine(f.store, market)
    loan = finance.offer(
        buyer_job.organization_id, buyer_job.manager_id,
        seller_job.organization_id,
        100, 120, 40, 900, 3,
        now + timedelta(seconds=300), now + timedelta(seconds=900),
        now, "issue147-real-loan",
    )
    accepted = finance.accept(loan.loan_id, seller_job.manager_id, now)
    assert accepted.status == LoanStatus.ACTIVE
    assert accepted.first_due_at == dispatched.arrives_at
    f.residents[:] = [
        f.store.load_character(f"resident-{i:03d}") for i in range(12)
    ]
    return (freight, dispatched, finance, accepted,
            seller_job, buyer_job, carrier_job)


def _money_snapshot(store, world_id):
    with store._connect() as c:
        balances = {r["account_id"]: r["balance_minor"] for r in c.execute(
            "SELECT account_id,balance_minor FROM economic_accounts WHERE world_id=?",
            (world_id,),
        )}
        transactions = {r["idempotency_key"] for r in c.execute(
            "SELECT idempotency_key FROM economic_transactions WHERE world_id=?",
            (world_id,),
        )}
        entries = c.execute(
            "SELECT transaction_id, SUM(amount_minor) AS net "
            "FROM economic_ledger_entries WHERE world_id=? GROUP BY transaction_id",
            (world_id,),
        ).fetchall()
        assert all(r["net"] == 0 for r in entries)
        ledger_count = c.execute(
            "SELECT COUNT(*) FROM economic_ledger_entries WHERE world_id=?", (world_id,)
        ).fetchone()[0]
    return balances, transactions, ledger_count


def _boundary_events(f, agreement_id, loan_id):
    events = f.store.list_events(f.world.world_id)
    goods = [e for e in events if e.event_type == EventType.FREIGHT_DELIVERED
             and e.payload.get("agreement_id") == agreement_id]
    repayment = [e for e in events if e.event_type == EventType.ENTERPRISE_LOAN_REPAID
                 and e.payload.get("loan_id") == loan_id]
    return goods, repayment


def _assert_one_money_boundary(f, freight, agreement, finance, loan, jobs, before):
    from app.domain.freight import FreightStatus
    from app.domain.finance import LoanStatus
    seller, buyer, carrier = jobs
    delivered = freight.get(agreement.agreement_id)
    paid = finance.get(loan.loan_id)
    assert delivered.status == FreightStatus.DELIVERED
    assert paid.status == LoanStatus.ACTIVE
    assert paid.installment_index == 1 and paid.paid_minor == 40
    assert delivered.received_stack_id is not None
    received = OrganizationEngine(f.store).list_resources(
        buyer.organization_id
    )
    assert sum(s.quantity for s in received
               if s.stack_id == delivered.received_stack_id) == 2
    after = _money_snapshot(f.store, f.world.world_id)
    assert sum(after[0].values()) == sum(before[0].values())
    assert after[2] == before[2] + 6  # two freight transfers, one installment
    assert after[1] - before[1] == {
        f"freight-goods:{agreement.agreement_id}",
        f"freight-carrier:{agreement.agreement_id}",
        f"loan-installment:{loan.loan_id}:0",
    }
    orgs = OrganizationEngine(f.store)
    for job, delta in ((seller, 100), (buyer, 40), (carrier, 30)):
        account = orgs.get_organization(job.organization_id).treasury_account_id
        assert after[0][account] - before[0][account] == delta
    assert after[0][agreement.escrow_account_id] == 0
    assert before[0][agreement.escrow_account_id] == 170
    goods, payments = _boundary_events(f, agreement.agreement_id, loan.loan_id)
    assert len(goods) == len(payments) == 1
    assert goods[0].payload["receipt_stack_id"] == delivered.received_stack_id
    return after, (goods[0].event_id, payments[0].event_id)


def test_issue147_freight_escrow_and_loan_installment_exact_900_action_restart(tmp_path):
    f = _six_firms(tmp_path / "money-tie", regeneration=0)
    freight, agreement, finance, loan, seller, buyer, carrier = _real_900s_freight_and_loan(f)
    before = _money_snapshot(f.store, f.world.world_id)
    old_bodies = _bodies(f)
    start = f.world.simulation_time
    action = _exercise(f, "money-boundary-action", 900)
    assert _action_engine(f).step(
        f.world, f.residents[0], action, world_characters=f.residents,
    ).result.accepted
    assert f.world.simulation_time == start + timedelta(seconds=900)
    after, event_ids = _assert_one_money_boundary(
        f, freight, agreement, finance, loan, (seller, buyer, carrier), before,
    )
    assert _bodies(f) != old_bodies
    with f.store._connect() as c:
        row = c.execute(
            "SELECT domain_receipts_json FROM core_action_time_settlements_v1 WHERE action_id=?",
            (action.action_id,),
        ).fetchone()
        assert set(json.loads(row["domain_receipts_json"])) == {
            f"world-event:{i}" for i in event_ids
        }

    reopened = SQLiteStore(f.store.database_path)
    world = reopened.load_world(f.world.world_id)
    people = [reopened.load_character(f"resident-{i:03d}") for i in range(12)]
    hooks = SixFirmTransactionalWorldTime(
        reopened, world.world_id, quiet_authorized=lambda: False,
    )
    reader = SimulationEngine(reopened, v3_domain_time=hooks)
    snapshot = (world.simulation_time, world.simulation_tick,
                [p.body.model_dump_json() for p in people])
    assert reader.step(world, people[0], action, world_characters=people).result.accepted
    assert snapshot == (world.simulation_time, world.simulation_tick,
                        [p.body.model_dump_json() for p in people])
    assert _money_snapshot(reopened, world.world_id) == after
    runner = WorldSimulationScheduler(
        reader, quiet_interval_engine=CoreWorldIntervalEngine(reader, hooks),
    )
    assert runner.run_due_events(world, people) is None
    assert _money_snapshot(reopened, world.world_id) == after
    assert tuple(len(x) for x in _boundary_events(
        f, agreement.agreement_id, loan.loan_id,
    )) == (1, 1)


def test_issue147_freight_and_loan_action_boundary_sql_fault_rolls_back(tmp_path, monkeypatch):
    f = _six_firms(tmp_path / "money-rollback", regeneration=0)
    freight, agreement, finance, loan, seller, buyer, carrier = _real_900s_freight_and_loan(f)
    before = _money_snapshot(f.store, f.world.world_id)
    world_json = f.store.load_world(f.world.world_id).model_dump_json()
    bodies = _bodies(f)
    events = len(f.store.list_events(f.world.world_id))
    hooks = SixFirmTransactionalWorldTime(
        f.store, f.world.world_id, quiet_authorized=lambda: False,
    )
    original = hooks.finance.advance_world
    action = _exercise(f, "money-rollback-exercise", 900)

    def fault(*args, **kwargs):
        results = original(*args, **kwargs)
        assert len(results) == 1 and results[0].paid_minor == 40
        raise sqlite3.OperationalError("after freight-and-loan settlement")

    monkeypatch.setattr(hooks.finance, "advance_world", fault)
    with pytest.raises(sqlite3.OperationalError, match="after freight-and-loan"):
        _action_engine(f, hooks=hooks).step(
            f.world, f.residents[0], action, world_characters=f.residents,
        )
    assert f.store.load_world(f.world.world_id).model_dump_json() == world_json
    assert _bodies(f) == bodies and f.world.simulation_tick == 0
    assert len(f.store.list_events(f.world.world_id)) == events
    assert _money_snapshot(f.store, f.world.world_id) == before
    assert freight.get(agreement.agreement_id).received_stack_id is None
    assert finance.get(loan.loan_id).installment_index == 0
    assert f.store.get_action_result(action.action_id) is None
    with f.store._connect() as c:
        assert c.execute("SELECT COUNT(*) FROM core_action_time_settlements_v1").fetchone()[0] == 0
    monkeypatch.setattr(hooks.finance, "advance_world", original)
    assert _action_engine(f, hooks=hooks).step(
        f.world, f.residents[0], action, world_characters=f.residents,
    ).result.accepted
    _assert_one_money_boundary(
        f, freight, agreement, finance, loan, (seller, buyer, carrier), before,
    )


def test_issue147_freight_and_loan_due_head_recovery_zero_seconds(tmp_path, monkeypatch):
    f = _six_firms(tmp_path / "money-due-head", regeneration=0)
    freight, agreement, finance, loan, seller, buyer, carrier = _real_900s_freight_and_loan(f)
    # Older persisted head with due economic obligations but no due receipts:
    # reconciliation is a zero-second Core drain, never a fabricated action.
    f.world.simulation_time = agreement.arrives_at
    f.world.simulation_tick += 1
    f.store.save_world(f.world)
    before_world = f.store.load_world(f.world.world_id).model_dump_json()
    before_bodies = _bodies(f)
    before = _money_snapshot(f.store, f.world.world_id)
    reopened = SQLiteStore(f.store.database_path)
    world = reopened.load_world(f.world.world_id)
    people = [reopened.load_character(f"resident-{i:03d}") for i in range(12)]
    hooks = SixFirmTransactionalWorldTime(
        reopened, world.world_id, quiet_authorized=lambda: False,
    )
    runner = WorldSimulationScheduler(
        SimulationEngine(reopened),
        quiet_interval_engine=CoreWorldIntervalEngine(SimulationEngine(reopened), hooks),
    )
    original = hooks.finance.advance_world

    def fault(*args, **kwargs):
        assert len(original(*args, **kwargs)) == 1
        raise sqlite3.OperationalError("due-head after loan SQL")

    monkeypatch.setattr(hooks.finance, "advance_world", fault)
    with pytest.raises(sqlite3.OperationalError, match="due-head after loan"):
        runner.run_due_events(world, people)
    assert reopened.load_world(world.world_id).model_dump_json() == before_world
    assert _bodies(f) == before_bodies
    assert _money_snapshot(reopened, world.world_id) == before
    assert freight.get(agreement.agreement_id).received_stack_id is None
    assert finance.get(loan.loan_id).installment_index == 0
    with reopened._connect() as c:
        assert c.execute("SELECT COUNT(*) FROM core_world_due_drains_v1").fetchone()[0] == 0

    monkeypatch.setattr(hooks.finance, "advance_world", original)
    receipt = runner.run_due_events(world, people)
    assert receipt.head_utc == agreement.arrives_at.isoformat()
    after, ids = _assert_one_money_boundary(
        f, freight, agreement, finance, loan, (seller, buyer, carrier), before,
    )
    assert set(receipt.domain_receipt_ids) == {f"world-event:{i}" for i in ids}
    assert runner.run_due_events(world, people) == receipt
    assert _money_snapshot(reopened, world.world_id) == after
    assert reopened.load_world(world.world_id).model_dump_json() == before_world
    assert _bodies(f) == before_bodies


def test_v3_dispatch_reopens_and_stops_for_first_resident_decision(tmp_path):
    fixture = _six_firms(tmp_path / "dispatch", regeneration=0)
    start = fixture.world.simulation_time
    for tick in range(6):
        receipt = fixture.dispatcher().step()
        assert receipt.duration_seconds == 3600
        assert fixture.store.load_world(fixture.world.world_id).simulation_time == (
            start + timedelta(hours=tick + 1)
        )
    fixture.dispatcher().step()
    with fixture.store._connect() as c:
        rows = c.execute(
            "SELECT actor_id FROM daily_recovery_decisions WHERE world_id=? AND local_day=0",
            (fixture.world.world_id,),
        ).fetchall()
        assert [r["actor_id"] for r in rows] == ["resident-000"]
        assert c.execute("SELECT COUNT(*) FROM v3_quiet_attestations").fetchone()[0] == 6

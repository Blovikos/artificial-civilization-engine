"""#137: Core ordinary-time implementation; no Research v3 outcomes generated."""
from datetime import timedelta
from math import exp

import pytest

from app.domain.models import EventType, PhysicalConditionState
from app.experiments.strict_study_clock import (
    DAY_SECONDS, STUDY_START_UTC, StrictStudyClock,
)
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.causal_time import (
    CoreWorldIntervalEngine, CoreWorldIntervalRequestV1, V3_END_UTC,
    V3_OPT_IN_PROPERTY, WorldIntervalBlocked,
)
from app.simulation.engine import SimulationEngine
from app.simulation.world_scheduler import WorldSimulationScheduler
from test_strict_study_clock import _case


class TrustedFixtureQueue:
    """Test-only complete domain clock. NOT a production Economy adapter."""
    contract_version = "isolated-fixture-empty-economy-v1"

    def __init__(self, due=None, *, deny=False, fail_after_sql=False, effect=False):
        self.due = due
        self.deny = deny
        self.fail_after_sql = fail_after_sql
        self.effect = effect

    def require_quiet(self, connection, world):
        if self.deny:
            raise WorldIntervalBlocked("Eligible action or already-due event must dispatch first.")

    def next_due_at(self, connection, world):
        return self.due

    def settle_elapsed(self, connection, world, end_utc, seconds, interval_id):
        if self.effect or self.fail_after_sql:
            connection.execute("""CREATE TABLE IF NOT EXISTS fixture_time_effects(
                interval_id TEXT PRIMARY KEY, seconds INTEGER NOT NULL)""")
            connection.execute(
                "INSERT INTO fixture_time_effects VALUES (?,?)", (interval_id, seconds)
            )
        if self.fail_after_sql:
            raise RuntimeError("injected domain settlement failure after SQL")
        return (f"fixture-time:{interval_id}",) if self.effect else ()


def _enabled(tmp_path, *, hooks=None):
    store, world, people, _ = _case(tmp_path)
    world.properties[V3_OPT_IN_PROPERTY] = True
    assert world.tick_duration_seconds == 60
    store.save_world(world)
    hooks = hooks if hooks is not None else TrustedFixtureQueue()
    scheduler = WorldSimulationScheduler(
        SimulationEngine(store),
        quiet_interval_engine=CoreWorldIntervalEngine(SimulationEngine(store), hooks),
    )
    return store, world, people, scheduler, hooks


def _request(world, *, interval_id=None, max_seconds=3600):
    return CoreWorldIntervalRequestV1(
        world_id=world.world_id,
        interval_id=interval_id or f"quiet:{world.simulation_tick}",
        start_utc=world.simulation_time, expected_tick=world.simulation_tick,
        max_seconds=max_seconds,
    )


def _snapshots(store, people):
    return [store.load_character(p.character_id).model_dump_json() for p in people]


def test_opt_in_one_hour_ages_all_twelve_without_any_personal_action(tmp_path):
    store, world, people, scheduler, _ = _enabled(tmp_path)
    old = [p.body.model_copy(deep=True) for p in people]
    before = StrictStudyClock(store, world.world_id).read(world)
    receipt = scheduler.run_quiet_interval(_request(world), world, people)
    after = StrictStudyClock(store, world.world_id).read(world)
    assert receipt.duration_seconds == 3600
    assert receipt.start_utc == STUDY_START_UTC.isoformat()
    assert receipt.end_utc == (STUDY_START_UTC + timedelta(hours=1)).isoformat()
    assert receipt.old_tick == 0 and receipt.new_tick == 1
    assert after.elapsed_seconds - before.elapsed_seconds == 3600
    assert receipt.before_body_sha256 != receipt.after_body_sha256
    for resident, prior in zip(people, old):
        assert resident.body.age_days == pytest.approx(prior.age_days + 3600 / DAY_SECONDS)
        assert resident.body.hunger == pytest.approx(min(1.0, prior.hunger + .03))
        assert resident.body.thirst == pytest.approx(min(1.0, prior.thirst + .05))
        assert resident.body.energy == pytest.approx(max(0.0, prior.energy - .02))
        assert store.load_character(resident.character_id).body == resident.body
        assert resident.memory_ids == []
    events = store.list_events(world.world_id)
    interval_events = [e for e in events if e.event_type == EventType.WORLD_INTERVAL_ELAPSED]
    assert len(interval_events) == 1
    assert interval_events[0].actor_character_id is None
    assert interval_events[0].correlation_id == receipt.interval_id
    assert not any(e.event_type in (EventType.ACTION_EXECUTED,
                                   EventType.ACTION_REJECTED,
                                   EventType.ACTION_PROPOSED,
                                   EventType.WAGE_PAID) for e in events)
    with store._connect() as c:
        assert c.execute("SELECT COUNT(*) FROM action_results").fetchone()[0] == 0
        assert c.execute("SELECT COUNT(*) FROM character_memories").fetchone()[0] == 0


def test_clips_to_next_event_and_due_event_must_dispatch_first(tmp_path):
    due = STUDY_START_UTC + timedelta(seconds=27)
    hooks = TrustedFixtureQueue(due=due)
    store, world, people, scheduler, _ = _enabled(tmp_path, hooks=hooks)
    first = scheduler.run_quiet_interval(_request(world), world, people)
    assert first.duration_seconds == 27 and world.simulation_time == due
    before = store.load_world(world.world_id)
    with pytest.raises(WorldIntervalBlocked, match="Dispatch"):
        scheduler.run_quiet_interval(_request(world), world, people)
    assert store.load_world(world.world_id) == before
    # Simulate the trusted due-event dispatcher clearing its verified queue.
    hooks.due = None
    second = scheduler.run_quiet_interval(_request(world), world, people)
    assert second.duration_seconds == 3600
    assert second.start_utc == due.isoformat()


def test_dispatch_must_attest_quiet_and_domain_hooks_are_mandatory(tmp_path):
    hooks = TrustedFixtureQueue(deny=True)
    store, world, people, scheduler, _ = _enabled(tmp_path, hooks=hooks)
    with pytest.raises(WorldIntervalBlocked, match="Eligible"):
        scheduler.run_quiet_interval(_request(world), world, people)
    assert world.simulation_tick == 0 and not store.list_events(world.world_id)
    with pytest.raises(WorldIntervalBlocked, match="Missing domain clock"):
        CoreWorldIntervalEngine(SimulationEngine(store), object())
    with pytest.raises(ValueError, match="not configured"):
        WorldSimulationScheduler(SimulationEngine(store)).run_quiet_interval(
            _request(world), world, people,
        )


def test_midnight_and_exclusive_study_cutoff_are_strict(tmp_path):
    store, world, people, scheduler, _ = _enabled(tmp_path)
    world.simulation_time = STUDY_START_UTC + timedelta(seconds=DAY_SECONDS - 11)
    store.save_world(world)  # Test fixture placement, not earned time.
    first = scheduler.run_quiet_interval(_request(world), world, people)
    assert first.duration_seconds == 11
    assert world.simulation_time == STUDY_START_UTC + timedelta(days=1)
    assert scheduler.run_quiet_interval(_request(world), world, people).duration_seconds == 3600
    world.simulation_time = V3_END_UTC - timedelta(seconds=19)
    store.save_world(world)  # Place the fixture at the final boundary.
    last = scheduler.run_quiet_interval(_request(world), world, people)
    assert last.duration_seconds == 19 and world.simulation_time == V3_END_UTC
    before = _snapshots(store, people)
    with pytest.raises(WorldIntervalBlocked, match="epoch"):
        scheduler.run_quiet_interval(_request(world), world, people)
    assert _snapshots(store, people) == before


def test_restart_exact_replay_returns_same_receipt_and_different_payload_fails(tmp_path):
    hooks = TrustedFixtureQueue(effect=True)
    store, world, people, scheduler, _ = _enabled(tmp_path, hooks=hooks)
    req = _request(world, interval_id="once-only")
    receipt = scheduler.run_quiet_interval(req, world, people)
    events_before = store.list_events(world.world_id)
    bodies_before = _snapshots(store, people)
    restarted = SQLiteStore(store.database_path)
    current_world = restarted.load_world(world.world_id)
    current_people = [restarted.load_character(p.character_id) for p in people]
    new_scheduler = WorldSimulationScheduler(
        SimulationEngine(restarted),
        quiet_interval_engine=CoreWorldIntervalEngine(SimulationEngine(restarted), hooks),
    )
    assert new_scheduler.run_quiet_interval(req, current_world, current_people) == receipt
    assert restarted.load_world(world.world_id) == current_world
    assert _snapshots(restarted, current_people) == bodies_before
    assert restarted.list_events(world.world_id) == events_before
    with pytest.raises(WorldIntervalBlocked, match="different request"):
        new_scheduler.run_quiet_interval(
            CoreWorldIntervalRequestV1(world.world_id, "once-only", req.start_utc,
                                       req.expected_tick, max_seconds=10),
            current_world, current_people,
        )
    with restarted._connect() as c:
        assert c.execute("SELECT COUNT(*) FROM fixture_time_effects").fetchone()[0] == 1
        assert c.execute("SELECT COUNT(*) FROM core_world_intervals_v1").fetchone()[0] == 1


@pytest.mark.parametrize("corrupt", ["missing", "stale", "foreign", "duplicate", "world"])
def test_population_and_world_cas_refuse_without_partial_progress(tmp_path, corrupt):
    store, world, people, scheduler, _ = _enabled(tmp_path)
    request = _request(world)
    before_world = store.load_world(world.world_id)
    before_events = store.list_events(world.world_id)
    if corrupt == "missing":
        supplied = people[:-1]
    elif corrupt == "duplicate":
        supplied = people[:-1] + [people[0]]
    elif corrupt == "foreign":
        fake = people[-1].model_copy(deep=True)
        fake.world_id = "other-world"
        supplied = people[:-1] + [fake]
    elif corrupt == "stale":
        supplied = people
        people[0].body.hunger += .1
    else:
        supplied = people
        world.name += " modified"
    with pytest.raises(WorldIntervalBlocked):
        scheduler.run_quiet_interval(request, world, supplied)
    assert store.load_world(world.world_id) == before_world
    assert store.list_events(world.world_id) == before_events
    with store._connect() as connection:
        assert connection.execute(
            "SELECT 1 FROM core_world_intervals_v1 WHERE interval_id=?",
            (request.interval_id,),
        ).fetchone() is None


def test_partial_sql_fault_rolls_back_world_bodies_events_and_effects(tmp_path):
    hooks = TrustedFixtureQueue(fail_after_sql=True)
    store, world, people, scheduler, _ = _enabled(tmp_path, hooks=hooks)
    before_world = store.load_world(world.world_id)
    before_people = _snapshots(store, people)
    before_events = store.list_events(world.world_id)
    with pytest.raises(RuntimeError, match="injected"):
        scheduler.run_quiet_interval(_request(world), world, people)
    assert store.load_world(world.world_id) == before_world
    assert _snapshots(store, people) == before_people
    assert store.list_events(world.world_id) == before_events
    assert world.simulation_tick == 0
    with store._connect() as c:
        assert c.execute("SELECT COUNT(*) FROM core_world_intervals_v1").fetchone()[0] == 0
        # CREATE TABLE in aborted transaction must be rolled back as well.
        assert c.execute("""SELECT 1 FROM sqlite_master WHERE name='fixture_time_effects'""").fetchone() is None


def test_research_thirty_actual_days_of_empty_economy_are_persisted_not_labels(tmp_path):
    store, world, people, scheduler, _ = _enabled(tmp_path)
    before = StrictStudyClock(store, world.world_id).read(world)
    total = 0
    for index in range(30 * 24):
        receipt = scheduler.run_quiet_interval(_request(world), world, people)
        total += receipt.duration_seconds
        assert receipt.old_tick == index and receipt.new_tick == index + 1
    final = StrictStudyClock(store, world.world_id).read(world)
    assert total == 30 * DAY_SECONDS
    assert final.elapsed_seconds - before.elapsed_seconds == 30 * DAY_SECONDS
    assert world.simulation_time == V3_END_UTC and world.simulation_tick == 720
    assert len([e for e in store.list_events(world.world_id)
                if e.event_type == EventType.WORLD_INTERVAL_ELAPSED]) == 720
    assert all(store.load_character(p.character_id).body.age_days
               == pytest.approx(p.body.age_days) for p in people)
    # Engineering-only empty economy, not v3 P0/P20, wages or scientific proof.


def test_crash_after_partial_body_sql_never_publishes_a_half_interval(tmp_path, monkeypatch):
    store, world, people, scheduler, _ = _enabled(tmp_path)
    original_upsert = store._upsert_character
    called = 0

    def fail_after_first_body(connection, person):
        nonlocal called
        original_upsert(connection, person)
        called += 1
        if called == 2:
            raise RuntimeError("injected after first partial body SQL")

    before_world = store.load_world(world.world_id)
    before_people = _snapshots(store, people)
    monkeypatch.setattr(store, "_upsert_character", fail_after_first_body)
    with pytest.raises(RuntimeError, match="partial body"):
        scheduler.run_quiet_interval(_request(world), world, people)
    assert called == 2
    assert store.load_world(world.world_id) == before_world
    assert _snapshots(store, people) == before_people
    assert world.simulation_tick == 0 and not store.list_events(world.world_id)
    with store._connect() as connection:
        assert connection.execute("SELECT COUNT(*) FROM core_world_intervals_v1").fetchone()[0] == 0


@pytest.mark.parametrize("denied", [True, False])
def test_v3_authoritative_harvest_preflight_prevents_cross_day_60_or_600(tmp_path, denied):
    from app.simulation.engine import SimulationEngine
    from test_timed_harvest_gateway import _proposal

    store, world, people, authority = _case(tmp_path)
    world.properties[V3_OPT_IN_PROPERTY] = True
    world.simulation_time = STUDY_START_UTC + timedelta(seconds=DAY_SECONDS - 30)
    store.save_world(world)  # Negative test fixture, not an earned day.
    authority.denied = denied
    if not denied:
        authority.duration = 600
    previous = store.load_world(world.world_id)
    bodies = _snapshots(store, people)
    action = _proposal(action_id=f"v3-overflow-{denied}",
                       actor=people[0].character_id, quantity=1)
    with pytest.raises(ValueError, match="crosses next event day"):
        SimulationEngine(store, timed_harvest_authority=authority).step(
            world, people[0], action, world_characters=people,
        )
    assert store.load_world(world.world_id) == previous
    assert _snapshots(store, people) == bodies
    assert store.get_action_result(action.action_id) is None


def test_v3_non_harvest_denial_requires_all_twelve_and_authoritative_day_preflight(tmp_path):
    from app.domain.models import ActionProposal

    store, world, people, scheduler, _ = _enabled(tmp_path)
    actor = people[0]
    action = ActionProposal(
        action_id="v3-ordinary-claim-denial",
        world_id=world.world_id, actor_character_id=actor.character_id,
        action_type="claim", parameters={"object_id": "missing-object"},
    )
    engine = SimulationEngine(store)
    previous = store.load_world(world.world_id)
    with pytest.raises(ValueError, match="full world"):
        engine.step(world, actor, action, world_characters=people[:-1])
    assert store.load_world(world.world_id) == previous

    result = engine.step(world, actor, action, world_characters=people)
    assert not result.result.accepted
    assert result.result.failure_code == "target_unavailable"
    assert (world.simulation_time - STUDY_START_UTC).total_seconds() == 60
    assert all(store.load_character(p.character_id).body == p.body for p in people)
    assert store.get_action_result(action.action_id) == result.result

    # At a strict UTC boundary even a standard 60s action cannot be padded
    # or silently truncated, regardless of its domain response.
    world.simulation_time = STUDY_START_UTC + timedelta(seconds=DAY_SECONDS - 20)
    store.save_world(world)  # Boundary-only negative fixture placement.
    blocked = ActionProposal(
        action_id="v3-cross-day-claim",
        world_id=world.world_id, actor_character_id=actor.character_id,
        action_type="claim", parameters={"object_id": "missing-object"},
    )
    before = store.load_world(world.world_id)
    bodies = _snapshots(store, people)
    with pytest.raises(ValueError, match="crosses next UTC day"):
        engine.step(world, actor, blocked, world_characters=people)
    assert store.load_world(world.world_id) == before
    assert _snapshots(store, people) == bodies
    assert store.get_action_result(blocked.action_id) is None


def test_midnight_ordinary_physiology_is_charged_once_for_all_twelve(tmp_path):
    store, world, people, scheduler, _ = _enabled(tmp_path)
    start = STUDY_START_UTC + timedelta(hours=23, minutes=30)
    world.simulation_time = start
    store.save_world(world)
    assert len(people) == 12
    for person in people:
        body = person.body
        body.hunger, body.thirst, body.energy = 0.20, 0.10, 0.15
        body.age_days = 6570
        body.weight_kg = 70.0
        body.physical_condition = PhysicalConditionState(
            skeletal_muscle_mass_kg=25, fat_mass_kg=15,
            strength_capacity=0.5, endurance_capacity=0.5, acute_fatigue=0.4,
        )
        store.save_character(person)

    for request_seconds, elapsed, total in [(3600, 1800, 1800), (900, 900, 2700)]:
        receipt = scheduler.run_quiet_interval(
            _request(world, max_seconds=request_seconds), world, people,
        )
        assert receipt.duration_seconds == elapsed
        assert store.load_world(world.world_id).simulation_time == start + timedelta(seconds=total)
        hours = total / 3600
        for person in people:
            body = store.load_character(person.character_id).body
            assert body.age_days == pytest.approx(6570 + total / 86400, abs=1e-8, rel=0)
            assert body.hunger == pytest.approx(0.20 + 0.03 * hours)
            assert body.thirst == pytest.approx(0.10 + 0.05 * hours)
            assert body.energy == pytest.approx(0.15 - 0.02 * hours)
            assert body.physical_condition.acute_fatigue == pytest.approx(0.4 * exp(-0.12 * hours))

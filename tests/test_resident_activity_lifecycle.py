"""#178: staged B lifecycle; all physical/economic adapters here are TEST ONLY.

These tests prove clock/occupancy/SQLite behavior, not signed Biology #181
or Economist payroll/loan settlement. No research scenario is executed.
"""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from app.persistence.sqlite_store import SQLiteStore
from app.simulation.causal_time import V3_END_UTC
from app.simulation.resident_activity_lifecycle import (
    ActivityBlocked, ActivityBoundaryV1, ActivityStartV1, ActivityTerminalV1,
    ResidentActivityLifecycleV1, ResourceClaimV1, LIFECYCLE_PROPERTY,
    PHYSICAL_PROPERTY, DUE_PROPERTY, RESOURCE_PROPERTY,
)
from test_strict_study_clock import _case


class FixtureResources:
    contract_version = "fixture-actor-rights-no-real-assets-v1"

    def __init__(self, capacity=1, place=None):
        self.units = capacity
        self.place = place

    def authorize(self, c, world, actor, kind, claims):
        if actor.world_id != world.world_id or actor.body.health <= 0:
            raise ActivityBlocked("Unauthorized actor.")
        for claim in claims:
            if claim.resource_key != "fixture:shared-bed":
                raise ActivityBlocked("Foreign or unknown resource.")
            if self.place is not None and actor.body.location_id != self.place:
                raise ActivityBlocked("Resource is not co-located.")

    def capacity(self, c, world, actor, resource_key):
        if resource_key != "fixture:shared-bed":
            raise ActivityBlocked("Unknown resource.")
        return self.units


class FixturePhysical:
    contract_version = "fixture-additive-needs-not-approved-biology-v1"

    def advance_all(self, people, seconds, at_utc):
        assert len(people) == 12 and seconds > 0
        for resident in people:
            body = resident.body
            body.age_days += seconds / 86400
            body.hunger = min(1, body.hunger + .03 * seconds / 3600)
            body.thirst = min(1, body.thirst + .05 * seconds / 3600)
            body.energy = max(0, body.energy - .02 * seconds / 3600)
        # No rest benefit, development or adaptation: fixture infrastructure only.


class FixtureDue:
    contract_version = "fixture-due-no-economic-obligations-v1"

    def __init__(self, at=None):
        self.at = at

    def next_due_at(self, c, world):
        if self.at is None:
            return None
        c.execute("""CREATE TABLE IF NOT EXISTS fixture_due_settled(
            world_id TEXT NOT NULL, at_utc TEXT NOT NULL,
            PRIMARY KEY(world_id,at_utc))""")
        found = c.execute("SELECT 1 FROM fixture_due_settled WHERE world_id=? AND at_utc=?",
                          (world.world_id,self.at.isoformat())).fetchone()
        return None if found is not None else self.at

    def next_opportunity_at(self, c, world):
        return None

    def settle_progress(self, c, world, end_utc, seconds, boundary_id):
        c.execute("""CREATE TABLE IF NOT EXISTS fixture_progress(
            boundary_id TEXT PRIMARY KEY,seconds INTEGER NOT NULL)""")
        c.execute("INSERT INTO fixture_progress VALUES(?,?)", (boundary_id,seconds))
        return (f"fixture-progress:{boundary_id}",)

    def settle_due(self, c, world, end_utc, boundary_id):
        if self.at is not None and end_utc == self.at:
            c.execute("INSERT INTO fixture_due_settled VALUES(?,?)",
                      (world.world_id,self.at.isoformat()))
            return ("fixture-due",)
        return ()


class FixtureCompletion:
    contract_version = "fixture-terminal-no-domain-effects-v1"

    def complete(self, c, world, actor, action):
        c.execute("""CREATE TABLE IF NOT EXISTS fixture_completions(
            action_id TEXT PRIMARY KEY)""")
        c.execute("INSERT INTO fixture_completions VALUES(?)", (action["action_id"],))
        return ("fixture-no-physical-credit:" + action["action_id"],)


def enabled(tmp_path, *, due=None, resources=None, completion=None, fault=None,
            at=None, fixture_mode=True):
    store, world, people, _ = _case(tmp_path)
    world.simulation_time = at or world.simulation_time.replace(hour=6)
    resource_hook = resources or FixtureResources()
    physics = FixturePhysical()
    due_hook = due or FixtureDue()
    world.properties[LIFECYCLE_PROPERTY] = 1
    world.properties[PHYSICAL_PROPERTY] = physics.contract_version
    world.properties[DUE_PROPERTY] = due_hook.contract_version
    world.properties[RESOURCE_PROPERTY] = resource_hook.contract_version
    store.save_world(world)
    gateway = ResidentActivityLifecycleV1(
        store, resource_hook, physics, due_hook, completion,
        fixture_mode=fixture_mode, fault=fault,
    )
    gateway.install_schema(world)
    return store, world, people, gateway


def start(world, actor, *, name=None, duration=7200, claims=(), phase=0):
    return ActivityStartV1(
        world.world_id, name or "rest:" + actor,
        actor, "sleep", world.simulation_time, duration, phase, tuple(claims),
    )


def boundary(world, *, name="boundary", horizon=None):
    return ActivityBoundaryV1(
        world.world_id, name, world.simulation_time, world.simulation_tick,
        horizon or min(world.simulation_time + timedelta(hours=3), V3_END_UTC),
    )


def bodies(store, people):
    return tuple(store.load_character(p.character_id).body.model_dump_json() for p in people)


def totals(store):
    with store._connect() as c:
        return (
            c.execute("SELECT COUNT(*) FROM core_activity_actions_v1").fetchone()[0],
            c.execute("SELECT COUNT(*) FROM core_activity_events_v1").fetchone()[0],
            c.execute("SELECT COUNT(*) FROM core_activity_boundaries_v1").fetchone()[0],
        )


def test_twelve_simultaneous_pending_sleeps_one_real_world_interval(tmp_path):
    store, world, people, core = enabled(tmp_path)
    original_bodies = bodies(store, people)
    starts = [core.start(start(world, person.character_id),world,people) for person in people]
    assert all(s["status"] == "active" for s in starts)
    assert world.simulation_tick == 0 and world.simulation_time.hour == 6
    assert totals(store) == (12,12,0)
    tick = core.advance_to_next_boundary(boundary(world),world,people)
    assert tick["elapsed_seconds"] == 7200
    assert tick["ending_action_ids"] == sorted(s["action_id"] for s in starts)
    assert world.simulation_time.hour == 8 and world.simulation_tick == 1
    for old, person in zip(original_bodies, people):
        before = store.load_character(person.character_id)
        assert before == person
        assert before.body.energy == pytest.approx(0.96)
        assert before.body.age_days > 18 * 365
    # These are pending, NOT completed sleep; Biology has not signed rewards.
    with store._connect() as c:
        assert c.execute("""SELECT COUNT(*) FROM core_activity_actions_v1
            WHERE status='completed'""").fetchone()[0] == 0
        assert c.execute("SELECT COUNT(*) FROM action_results").fetchone()[0] == 0
        assert c.execute("SELECT COUNT(*) FROM character_memories").fetchone()[0] == 0
    with pytest.raises(ActivityBlocked,match="Domain completion"):
        core.complete_or_cancel(ActivityTerminalV1(
            world.world_id, starts[0]["action_id"], "complete:0",
            world.simulation_time, "complete"), world, people)


def test_0700_due_partitions_one_7200_without_double_all12(tmp_path):
    due_time = datetime(2035,1,1,7,tzinfo=timezone.utc)
    store, world, people, core = enabled(tmp_path,due=FixtureDue(due_time))
    for person in people:
        core.start(start(world,person.character_id),world,people)
    first = core.advance_to_next_boundary(boundary(world,name="to-due"),world,people)
    assert first["elapsed_seconds"] == 3600 and first["due_receipt_ids"] == ["fixture-due"]
    second = core.advance_to_next_boundary(boundary(world,name="to-completion"),world,people)
    assert second["elapsed_seconds"] == 3600
    assert world.simulation_time.hour == 8
    for person in people:
        assert person.body.age_days == pytest.approx(18*365 + 7200/86400)
        assert person.body.energy == pytest.approx(.96)
        assert person.body.thirst == pytest.approx(.1)
    with store._connect() as c:
        assert c.execute("SELECT SUM(seconds) FROM fixture_progress").fetchone()[0] == 7200
        assert c.execute("SELECT COUNT(*) FROM fixture_due_settled").fetchone()[0] == 1


def test_one_capacity_and_occupied_actor_reject_second_start(tmp_path):
    store, world, people, core = enabled(tmp_path)
    bed = (ResourceClaimV1("fixture:shared-bed",1),)
    first = core.start(start(world,people[0].character_id,claims=bed),world,people)
    assert first["status"] == "active"
    with pytest.raises(ActivityBlocked,match="occupied"):
        core.start(start(world,people[0].character_id,name="second"),world,people)
    with pytest.raises(ActivityBlocked,match="capacity"):
        core.start(start(world,people[1].character_id,claims=bed),world,people)
    with pytest.raises(ActivityBlocked,match="unknown resource|Foreign"):
        core.start(start(world,people[1].character_id,claims=(
            ResourceClaimV1("world-other:water",1),)),world,people)
    cancelled = core.complete_or_cancel(ActivityTerminalV1(
        world.world_id,first["action_id"],"cancel-first",world.simulation_time,"cancel"),world,people)
    assert cancelled["status"] == "cancelled"
    assert core.start(start(world,people[1].character_id,claims=bed),world,people)["status"] == "active"


def test_fixture_completion_is_ordered_and_once_only_no_sleep_credit(tmp_path):
    store, world, people, core = enabled(tmp_path,completion=FixtureCompletion())
    for person in people[:2]:
        core.start(start(world,person.character_id),world,people)
    core.advance_to_next_boundary(boundary(world),world,people)
    later = ActivityTerminalV1(world.world_id,people[1].character_id.replace(
        "resident","rest:resident"),"complete-later",world.simulation_time,"complete")
    with pytest.raises(ActivityBlocked,match="stable"):
        core.complete_or_cancel(later,world,people)
    early = ActivityTerminalV1(world.world_id,"rest:"+people[0].character_id,
                               "complete-first",world.simulation_time,"complete")
    done = core.complete_or_cancel(early,world,people)
    assert done == core.complete_or_cancel(early,world,people)
    with pytest.raises(ActivityBlocked,match="changed"):
        core.complete_or_cancel(replace(early,outcome="cancel"),world,people)
    core.complete_or_cancel(later,world,people)
    with store._connect() as c:
        assert c.execute("SELECT COUNT(*) FROM fixture_completions").fetchone()[0] == 2
    assert people[0].body.energy == pytest.approx(.96)


def test_replay_after_restart_and_changed_identity_blocked(tmp_path):
    store, world, people, core = enabled(tmp_path)
    req = start(world,people[0].character_id)
    original = core.start(req,world,people)
    first = boundary(world,name="durable-boundary")
    receipt = core.advance_to_next_boundary(first,world,people)
    reopened = SQLiteStore(store.database_path)
    current_world = reopened.load_world(world.world_id)
    current_people = [reopened.load_character(p.character_id) for p in people]
    restarted = ResidentActivityLifecycleV1(
        reopened,FixtureResources(),FixturePhysical(),FixtureDue(),fixture_mode=True)
    assert restarted.start(req,current_world,current_people) == original
    assert restarted.advance_to_next_boundary(first,current_world,current_people) == receipt
    with pytest.raises(ActivityBlocked,match="changed"):
        restarted.start(replace(req,duration_seconds=1),current_world,current_people)
    with pytest.raises(ActivityBlocked,match="changed"):
        restarted.advance_to_next_boundary(
            replace(first,horizon_utc=first.horizon_utc-timedelta(seconds=1)),
            current_world,current_people)
    assert totals(store) == (1,2,1)
    assert current_world == reopened.load_world(world.world_id)


@pytest.mark.parametrize("defect", ["missing","duplicate","foreign","stale","world"])
def test_full_population_cas_rejects_start_or_boundary(tmp_path,defect):
    store, world, people, core = enabled(tmp_path)
    original_world = store.load_world(world.world_id)
    original_bodies = bodies(store,people)
    supplied = list(people)
    if defect == "missing":
        supplied.pop()
    elif defect == "duplicate":
        supplied[-1] = supplied[0]
    elif defect == "foreign":
        supplied[-1] = supplied[-1].model_copy(update={"world_id":"foreign"})
    elif defect == "stale":
        supplied[0] = supplied[0].model_copy(deep=True)
        supplied[0].body.hunger = min(1,supplied[0].body.hunger+.1)
    else:
        world.name += " stale"
    with pytest.raises(ActivityBlocked):
        core.start(start(world,people[0].character_id),world,supplied)
    assert store.load_world(original_world.world_id) == original_world
    assert bodies(store,people) == original_bodies
    assert totals(store) == (0,0,0)


@pytest.mark.parametrize("stage", [
    "after_body_sql","after_progress_sql","after_due_sql","after_receipt_sql",
])
def test_failure_after_each_boundary_sql_stage_rolls_all_back(tmp_path,stage):
    def explode(actual):
        if actual == stage:
            raise RuntimeError(stage)
    store, world, people, core = enabled(tmp_path,fault=explode)
    core.start(start(world,people[0].character_id),world,people)
    before = (store.load_world(world.world_id),bodies(store,people),totals(store))
    with pytest.raises(RuntimeError,match=stage):
        core.advance_to_next_boundary(boundary(world),world,people)
    assert (store.load_world(world.world_id),bodies(store,people),totals(store)) == before
    assert world.simulation_time.hour == 6 and world.simulation_tick == 0
    assert core.advance_to_next_boundary is not None


@pytest.mark.parametrize("stage", ["after_completion_sql","after_terminal_sql"])
def test_terminal_fault_rolls_back_owner_effects_and_occupancy(tmp_path,stage):
    def explode(actual):
        if actual == stage:
            raise RuntimeError(stage)
    store, world, people, core = enabled(tmp_path,completion=FixtureCompletion(),fault=explode)
    core.start(start(world,people[0].character_id),world,people)
    core.advance_to_next_boundary(boundary(world),world,people)
    terminal = ActivityTerminalV1(
        world.world_id,"rest:"+people[0].character_id,"terminal",
        world.simulation_time,"complete")
    with pytest.raises(RuntimeError,match=stage):
        core.complete_or_cancel(terminal,world,people)
    with store._connect() as c:
        assert c.execute("""SELECT status FROM core_activity_actions_v1
            WHERE action_id=?""",(terminal.action_id,)).fetchone()[0] == "active"
        try:
            assert c.execute("SELECT COUNT(*) FROM fixture_completions").fetchone()[0] == 0
        except Exception as exc:
            # On rollback, CREATE TABLE itself may have rolled back.
            assert "no such table" in str(exc)


def test_start_failure_rolls_back_event_claim_and_occupied_slot(tmp_path):
    def fault(stage):
        if stage == "after_start_sql":
            raise RuntimeError(stage)
    store, world, people, core = enabled(tmp_path,fault=fault)
    with pytest.raises(RuntimeError):
        core.start(start(world,people[0].character_id,claims=(
            ResourceClaimV1("fixture:shared-bed",1),)),world,people)
    assert totals(store) == (0,0,0)
    with store._connect() as c:
        assert c.execute("SELECT COUNT(*) FROM core_activity_claims_v1").fetchone()[0] == 0


def test_two_sqlite_writers_can_not_start_same_actor(tmp_path):
    store, world, people, core = enabled(tmp_path)
    reqs = [start(world,people[0].character_id,name="r0"),
            start(world,people[0].character_id,name="r1")]
    def writer(req):
        return core.start(req,world,people)
    with ThreadPoolExecutor(max_workers=2) as pool:
        tasks = [pool.submit(writer,req) for req in reqs]
    outcomes = [task.exception() or task.result() for task in tasks]
    assert sum(isinstance(x,dict) for x in outcomes) == 1
    assert sum(isinstance(x,ActivityBlocked) for x in outcomes) == 1
    assert totals(store) == (1,1,0)


def test_midnight_persists_exact_twelve_day_rows_and_jan31_cutoff(tmp_path):
    start_at = datetime(2035,1,30,23,59,tzinfo=timezone.utc)
    store, world, people, core = enabled(tmp_path,at=start_at)
    with pytest.raises(ActivityBlocked,match="horizon"):
        core.start(start(world,people[0].character_id,duration=120),world,people)
    receipt = core.advance_to_next_boundary(boundary(world,name="day30"),world,people)
    assert receipt["elapsed_seconds"] == 60
    assert world.simulation_time == V3_END_UTC
    with store._connect() as c:
        snapshots = c.execute("""SELECT actor_id,state_json
            FROM core_activity_day_snapshots_v1
            WHERE world_id=? AND day_end_utc=? ORDER BY actor_id""",
            (world.world_id,V3_END_UTC.isoformat())).fetchall()
        assert [r["actor_id"] for r in snapshots] == [
            f"resident-{i:03d}" for i in range(12)]
        assert all('"age_days"' in row["state_json"] for row in snapshots)
    with pytest.raises(ActivityBlocked):
        core.advance_to_next_boundary(ActivityBoundaryV1(
            world.world_id,"too-late",world.simulation_time,world.simulation_tick,
            world.simulation_time+timedelta(seconds=1)),world,people)


def test_legacy_worlds_do_not_opt_in_or_gain_new_writer_effects(tmp_path):
    store, world, people, _ = _case(tmp_path)
    rights, body, queue = FixtureResources(),FixturePhysical(),FixtureDue()
    core = ResidentActivityLifecycleV1(store,rights,body,queue,fixture_mode=True)
    with pytest.raises(ActivityBlocked,match="opt-in"):
        core.install_schema(world)
    with store._connect() as c:
        assert c.execute("""SELECT COUNT(*) FROM sqlite_master
            WHERE type='table' AND name='core_activity_actions_v1'""").fetchone()[0] == 0


def test_no_unsigned_biology_time_or_financial_completion_in_production(tmp_path):
    # Production installs now reject an unsigned fixture BEFORE start. Never
    # weaken the stronger guard just to reach an obsolete late assertion.
    store, world, people, _ = _case(tmp_path)
    world.simulation_time = world.simulation_time.replace(hour=6)
    resources, physical, due = FixtureResources(), FixturePhysical(), FixtureDue()
    world.properties.update({
        LIFECYCLE_PROPERTY: 1,
        PHYSICAL_PROPERTY: physical.contract_version,
        DUE_PROPERTY: due.contract_version,
        RESOURCE_PROPERTY: resources.contract_version,
    })
    store.save_world(world)
    old_world = store.load_world(world.world_id)
    old_people = bodies(store, people)
    core = ResidentActivityLifecycleV1(
        store, resources, physical, due, FixtureCompletion(), fixture_mode=False)
    with pytest.raises(ActivityBlocked, match="Unapproved production lifecycle adapter"):
        core.install_schema(world)
    with store._connect() as c:
        assert c.execute("""SELECT COUNT(*) FROM sqlite_master
            WHERE type='table' AND name='core_activity_schema_v1'""").fetchone()[0] == 0
    assert store.load_world(world.world_id) == old_world
    assert bodies(store, people) == old_people


def test_post_install_signed_physics_rejects_unauthorized_transitions(tmp_path):
    from test_core_biology_integration_v1 import integration
    store, world, people, core = integration(tmp_path)
    old_world = store.load_world(world.world_id)
    old_people = bodies(store, people)
    with pytest.raises(ActivityBlocked, match="Paid work requires signed Economic completion"):
        core.start(ActivityStartV1(
            world.world_id, "forged-work", people[0].character_id, "work",
            world.simulation_time, 100), world, people)
    with pytest.raises(ActivityBlocked, match="Real completion"):
        core.complete_or_cancel(ActivityTerminalV1(
            world.world_id, "forged-work", "bad-complete",
            world.simulation_time, "complete"), world, people)
    assert store.load_world(world.world_id) == old_world
    assert bodies(store, people) == old_people
    assert totals(store) == (0, 0, 0)

def test_legacy_entrypoints_reject_b_world_without_touching_any_snapshot(tmp_path):
    from app.domain.models import ActionResult
    from app.simulation.engine import SimulationEngine
    from app.simulation.world_scheduler import WorldSimulationScheduler
    from app.simulation.causal_time import (
        CoreWorldIntervalEngine, CoreWorldIntervalRequestV1, WorldIntervalBlocked,
    )
    store, world, people, core = enabled(tmp_path)
    initial = store.load_world(world.world_id)
    initial_bodies = bodies(store,people)
    with pytest.raises(ValueError,match="B lifecycle"):
        store.commit_step(world,people[0],[],[],ActionResult(
            action_id="legacy-mixing",accepted=False,reason="test"))
    legacy = WorldSimulationScheduler(SimulationEngine(store))
    with pytest.raises(ValueError,match="B lifecycle"):
        legacy.run_tick(world,people)
    class EmptyQuiet:
        contract_version = "test"
        def require_quiet(self,c,w): return None
        def next_due_at(self,c,w): return None
        def settle_elapsed(self,c,w,e,s,i): return ()
    legacy_clock = CoreWorldIntervalEngine(SimulationEngine(store), EmptyQuiet())
    quiet = CoreWorldIntervalRequestV1(
        world.world_id, "mixed-clock", world.simulation_time, world.simulation_tick)
    with pytest.raises(WorldIntervalBlocked,match="B lifecycle"):
        legacy_clock.commit(quiet,world,people)
    with pytest.raises(WorldIntervalBlocked,match="B lifecycle"):
        legacy_clock.drain_due_at_head(world,people)
    assert store.load_world(world.world_id) == initial
    assert bodies(store,people) == initial_bodies
    assert totals(store) == (0,0,0)


def test_active_resource_rights_or_capacity_lost_aborts_boundary(tmp_path):
    resources = FixtureResources(capacity=1)
    store, world, people, core = enabled(tmp_path,resources=resources)
    core.start(start(world,people[0].character_id,claims=(
        ResourceClaimV1("fixture:shared-bed",1),)),world,people)
    before = (store.load_world(world.world_id),bodies(store,people),totals(store))
    resources.units = 0
    with pytest.raises(ActivityBlocked,match="reservation"):
        core.advance_to_next_boundary(boundary(world),world,people)
    assert (store.load_world(world.world_id),bodies(store,people),totals(store)) == before
    resources.units = 1
    resources.place = "some-other-location"
    with pytest.raises(ActivityBlocked,match="co-located"):
        core.advance_to_next_boundary(boundary(world),world,people)
    assert (store.load_world(world.world_id),bodies(store,people),totals(store)) == before


def test_cancel_after_partial_real_elapsed_never_awards_full_rest(tmp_path):
    store,world,people,core=enabled(tmp_path)
    receipt=core.start(start(world,people[0].character_id),world,people)
    half=boundary(world,name="one-hour",horizon=world.simulation_time+timedelta(hours=1))
    assert core.advance_to_next_boundary(half,world,people)["elapsed_seconds"]==3600
    cancelled=ActivityTerminalV1(
        world.world_id,receipt["action_id"],"cancel-half",world.simulation_time,"cancel")
    assert core.complete_or_cancel(cancelled,world,people)["status"]=="cancelled"
    assert core.complete_or_cancel(cancelled,world,people)["status"]=="cancelled"
    assert people[0].body.energy == pytest.approx(.98)
    assert world.simulation_tick == 1
    with pytest.raises(ActivityBlocked,match="Terminal replay"):
        core.complete_or_cancel(replace(cancelled,outcome="complete"),world,people)
    with store._connect() as c:
        assert c.execute("""SELECT COUNT(*) FROM core_activity_actions_v1
            WHERE status='completed'""").fetchone()[0] == 0


def test_ending_action_blocks_future_time_until_terminal_receipt(tmp_path):
    store,world,people,core=enabled(tmp_path,completion=FixtureCompletion())
    first=core.start(start(world,people[0].character_id),world,people)
    core.advance_to_next_boundary(boundary(world,name="end"),world,people)
    with pytest.raises(ActivityBlocked,match="Already finished"):
        core.advance_to_next_boundary(boundary(world,name="forbidden"),world,people)
    core.complete_or_cancel(ActivityTerminalV1(
        world.world_id,first["action_id"],"finish",world.simulation_time,"complete"),world,people)
    assert core.advance_to_next_boundary(
        boundary(world,name="next",horizon=world.simulation_time+timedelta(minutes=1)),
        world,people)["elapsed_seconds"] == 60


def test_post_migration_standalone_snapshot_and_event_writes_are_blocked(tmp_path):
    from app.domain.models import WorldEvent, EventType
    store,world,people,core=enabled(tmp_path)
    before=(store.load_world(world.world_id),bodies(store,people))
    with pytest.raises(ValueError,match="atomic Core transaction"):
        store.save_world(world)
    with pytest.raises(ValueError,match="atomic Core transaction"):
        store.save_character(people[0])
    with pytest.raises(ValueError,match="atomic Core transaction"):
        store.append_event(WorldEvent(world_id=world.world_id,
            event_type=EventType.WORLD_INTERVAL_ELAPSED,
            occurred_at=world.simulation_time))
    assert (store.load_world(world.world_id),bodies(store,people)) == before


def test_recheck_resource_capacity_at_completion_not_only_start(tmp_path):
    resources=FixtureResources(capacity=1)
    store,world,people,core=enabled(
        tmp_path,resources=resources,completion=FixtureCompletion())
    proposal=start(world,people[0].character_id,
                   claims=(ResourceClaimV1("fixture:shared-bed",1),))
    core.start(proposal,world,people)
    core.advance_to_next_boundary(boundary(world),world,people)
    terminal=ActivityTerminalV1(world.world_id,proposal.action_id,
                                "finish-with-reserve",world.simulation_time,"complete")
    resources.units=0
    with pytest.raises(ActivityBlocked,match="reservation"):
        core.complete_or_cancel(terminal,world,people)
    with store._connect() as c:
        assert c.execute("""SELECT status FROM core_activity_actions_v1
            WHERE action_id=?""",(proposal.action_id,)).fetchone()[0]=="active"
    resources.units=1
    assert core.complete_or_cancel(terminal,world,people)["status"]=="completed"


def test_forged_legacy_world_cannot_downgrade_installed_b_writer(tmp_path):
    from app.domain.models import ActionResult
    store,world,people,core=enabled(tmp_path)
    # The caller strips the in-memory opt-in property; only the persisted
    # schema marker can defend an already-migrated B world at commit time.
    forged = world.model_copy(deep=True)
    forged.properties.pop(LIFECYCLE_PROPERTY)
    forged.properties.pop(PHYSICAL_PROPERTY)
    forged.properties.pop(DUE_PROPERTY)
    forged.properties.pop(RESOURCE_PROPERTY)
    before_world=store.load_world(world.world_id)
    before_bodies=bodies(store,people)
    with pytest.raises(ValueError,match="atomic Core transaction"):
        store.commit_step(forged,people[0],[],[],ActionResult(
            action_id="forged-old-writer", accepted=False, reason="fake fallback"))
    assert store.load_world(world.world_id)==before_world
    assert bodies(store,people)==before_bodies
    with store._connect() as c:
        assert c.execute("SELECT COUNT(*) FROM action_results").fetchone()[0]==0


def test_due_at_head_must_settle_before_admitting_new_action(tmp_path):
    instant=datetime(2035,1,1,6,tzinfo=timezone.utc)
    store,world,people,core=enabled(tmp_path,due=FixtureDue(instant))
    before=(store.load_world(world.world_id),bodies(store,people),totals(store))
    with pytest.raises(ActivityBlocked,match="Settle due obligations"):
        core.start(start(world,people[0].character_id),world,people)
    assert (store.load_world(world.world_id),bodies(store,people),totals(store))==before


def test_test_fixture_cannot_downgrade_already_migrated_production_world(tmp_path):
    from test_core_biology_integration_v1 import integration
    store, world, people, _ = integration(tmp_path)
    rights, physics, due = FixtureResources(), FixturePhysical(), FixtureDue()
    # A caller may impersonate VERSION strings but may not turn signed
    # production physical carry into a fixture-only writer.
    rights.contract_version = world.properties[RESOURCE_PROPERTY]
    physics.contract_version = world.properties[PHYSICAL_PROPERTY]
    due.contract_version = world.properties[DUE_PROPERTY]
    forged = ResidentActivityLifecycleV1(
        store, rights, physics, due, FixtureCompletion(), fixture_mode=True)
    before = (store.load_world(world.world_id), bodies(store, people))
    with pytest.raises(ActivityBlocked, match="Fixture cannot access"):
        forged.start(start(world,people[0].character_id),world,people)
    assert (store.load_world(world.world_id), bodies(store,people)) == before


def test_version_spoof_after_signed_install_cannot_reenter_production(tmp_path):
    from test_core_biology_integration_v1 import integration
    from app.simulation.resident_activity_biology_v1 import (
        BiologyPhysicalTimeAdapterV1, BiologyResourcesV1, BiologyNoDueV1,
        BiologyActivityCompletionV1,
    )
    store, world, people, core = integration(tmp_path)
    class UnsignedSubclass(BiologyPhysicalTimeAdapterV1):
        pass
    attacker = ResidentActivityLifecycleV1(
        store, BiologyResourcesV1(), UnsignedSubclass(),
        BiologyNoDueV1(), BiologyActivityCompletionV1(), fixture_mode=False)
    before = (store.load_world(world.world_id), bodies(store,people))
    with pytest.raises(ActivityBlocked, match="Unapproved production"):
        attacker.start(start(world,people[0].character_id),world,people)
    assert (store.load_world(world.world_id), bodies(store,people)) == before

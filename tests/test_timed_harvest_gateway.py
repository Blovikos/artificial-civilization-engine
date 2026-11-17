"""Core contract tests: voluntary timed harvest with a fake trusted domain.

The fake models ONLY atomic material transfer, not Biology/Economist policy.
It is intentionally usable offline without an LLM or domain coefficients.
"""
import sqlite3
from datetime import datetime, timedelta, timezone
from uuid import NAMESPACE_URL, uuid5

import pytest

from app.domain.models import (
    ActionProposal, BodyState, CharacterState, EventType, Location,
    WorldEvent, WorldState,
)
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.engine import SimulationEngine
from app.simulation.timed_harvest import TimedHarvestAuthorization, TimedHarvestReceipt


class _FiniteStubAuthority:
    def __init__(self, duration=7200):
        self.duration = duration
        self.fail_after_debit = False
        self.bad_receipt = False
        self.denied = False

    def authorize(self, world, actor, request, store):
        if self.denied:
            raise ValueError("No domain permission.")
        with store._connect() as c:
            row = c.execute(
                "SELECT world_id,location_id,quantity FROM finite_test_source WHERE source_id=?",
                (request.source_id,),
            ).fetchone()
        if (row is None or row["world_id"] != world.world_id
                or row["location_id"] != actor.body.location_id
                or request.organization_id != "cooperative"
                or request.facility_id != "local-facility"
                or request.quantity > row["quantity"]):
            raise ValueError("Not local, authorized, or physically available.")
        return TimedHarvestAuthorization(duration_seconds=self.duration)

    def settle(self, connection, world, actor, request, authorization, completed_at, action_id):
        row = connection.execute(
            "SELECT world_id,location_id,quantity FROM finite_test_source WHERE source_id=?",
            (request.source_id,),
        ).fetchone()
        if (row is None or row["world_id"] != world.world_id
                or row["location_id"] != actor.body.location_id
                or request.organization_id != "cooperative"
                or request.facility_id != "local-facility"
                or row["quantity"] < request.quantity):
            raise ValueError("Material authorization changed before commit.")
        connection.execute(
            "UPDATE finite_test_source SET quantity=quantity-? WHERE source_id=?",
            (request.quantity, request.source_id),
        )
        stack_id = f"stack:{action_id}"
        connection.execute(
            "INSERT INTO owned_test_stack VALUES(?,?,?,?)",
            (stack_id, world.world_id, request.organization_id, request.quantity),
        )
        if self.fail_after_debit:
            raise RuntimeError("Injected failure after material writes.")
        harvest_id = f"harvest:{action_id}"
        event = WorldEvent(
            event_id=str(uuid5(NAMESPACE_URL, "material:" + action_id)),
            world_id=world.world_id,
            actor_character_id=actor.character_id,
            event_type=EventType.NATURAL_RESOURCE_HARVESTED,
            location_id=actor.body.location_id,
            occurred_at=completed_at,
            correlation_id=action_id,
            payload={
                "source_id": request.source_id, "harvest_id": harvest_id,
                "organization_id": request.organization_id,
                "quantity": request.quantity, "stack_id": stack_id,
            },
        )
        SQLiteStore._insert_event(connection, event)
        return TimedHarvestReceipt(
            action_id=action_id, harvest_id=harvest_id,
            world_id=world.world_id, actor_id=actor.character_id,
            source_id=request.source_id, organization_id=request.organization_id,
            facility_id=request.facility_id, local_day=request.local_day,
            quantity=request.quantity + int(self.bad_receipt),
            resulting_stack_id=stack_id, harvest_event_id=event.event_id,
        )


def _setup(tmp_path, *, people=("alice", "bob"), quantity=4):
    store = SQLiteStore(tmp_path / "timed-harvest.sqlite3")
    store.initialize()
    world = WorldState(
        world_id="world-1", name="Timed harvest test",
        simulation_time=datetime(2030, 1, 1, tzinfo=timezone.utc),
        tick_duration_seconds=60,
        locations={
            "forest": Location(location_id="forest", name="Forest"),
            "town": Location(location_id="town", name="Town"),
        },
    )
    chars = [
        CharacterState(character_id=cid, world_id=world.world_id, name=cid,
                       body=BodyState(location_id="forest"))
        for cid in people
    ]
    store.save_world(world)
    for c in chars:
        store.save_character(c)
    with store._connect() as c:
        c.execute("""CREATE TABLE finite_test_source (
            source_id TEXT PRIMARY KEY, world_id TEXT NOT NULL,
            location_id TEXT NOT NULL, quantity INTEGER NOT NULL CHECK(quantity>=0))""")
        c.execute("""CREATE TABLE owned_test_stack (
            stack_id TEXT PRIMARY KEY, world_id TEXT NOT NULL,
            organization_id TEXT NOT NULL, quantity INTEGER NOT NULL CHECK(quantity>0))""")
        c.execute("INSERT INTO finite_test_source VALUES(?,?,?,?)",
                  ("trees", world.world_id, "forest", quantity))
    authority = _FiniteStubAuthority()
    return store, world, chars, authority


def _proposal(action_id="harvest-1", *, actor="alice", world="world-1", **changes):
    params = {
        "source_id": "trees", "organization_id": "cooperative",
        "facility_id": "local-facility", "local_day": 0, "quantity": 2,
    }
    params.update(changes)
    return ActionProposal(
        action_id=action_id, world_id=world, actor_character_id=actor,
        action_type="harvest_renewable", parameters=params,
    )


def _amounts(store):
    with store._connect() as c:
        source = c.execute("SELECT quantity FROM finite_test_source").fetchone()[0]
        stacks = c.execute("SELECT COALESCE(SUM(quantity),0) FROM owned_test_stack").fetchone()[0]
        actions = c.execute("SELECT COUNT(*) FROM timed_harvest_actions_v1").fetchone()[0]
        attempts = c.execute("SELECT COUNT(*) FROM timed_harvest_requests_v1").fetchone()[0]
    return source, stacks, actions, attempts


def test_timed_harvest_commits_one_clock_all_bodies_material_and_two_causal_events(tmp_path):
    store, world, people, authority = _setup(tmp_path)
    start = world.simulation_time
    prior_bodies = [p.body.model_dump_json() for p in people]
    step = SimulationEngine(store, timed_harvest_authority=authority).step(
        world, people[0], _proposal(), world_characters=people,
        scheduler_next_character_id="bob",
    )
    assert step.result.accepted
    assert world.simulation_time == start + timedelta(seconds=7200)
    assert world.simulation_tick == 1
    assert all(p.body.model_dump_json() != old for p, old in zip(people, prior_bodies))
    assert all(store.load_character(p.character_id).body == p.body for p in people)
    assert store.load_world(world.world_id).simulation_time == world.simulation_time
    assert store.load_scheduler_cursor(world.world_id) == "bob"
    assert _amounts(store) == (2, 2, 1, 1)
    result = store.get_action_result("harvest-1")
    assert result == step.result
    assert len(result.resulting_event_ids) == 2
    resource_event = next(e for e in store.list_events(world.world_id)
                          if e.event_type == EventType.NATURAL_RESOURCE_HARVESTED)
    assert resource_event.correlation_id == "harvest-1"
    assert resource_event.event_id in result.resulting_event_ids
    assert resource_event.event_id in {e.event_id for e in step.events}
    assert set(result.resulting_event_ids).issubset({e.event_id for e in step.events})
    assert all(e.world_id == world.world_id for e in store.list_events(world.world_id))


def test_crash_replay_and_changed_parameters_or_action_type_cannot_repeat_effects(tmp_path):
    store, world, people, authority = _setup(tmp_path)
    first = SimulationEngine(store, timed_harvest_authority=authority).step(
        world, people[0], _proposal(), world_characters=people,
    )
    old_clock = world.simulation_time
    reloaded_world = store.load_world(world.world_id)
    reloaded_people = [store.load_character(p.character_id) for p in people]
    new_engine = SimulationEngine(SQLiteStore(store.database_path),
                                  timed_harvest_authority=authority)
    again = new_engine.step(reloaded_world, reloaded_people[0], _proposal(),
                            world_characters=reloaded_people)
    assert again.result == first.result
    assert again.events == []
    assert reloaded_world.simulation_time == old_clock
    assert _amounts(store) == (2, 2, 1, 1)
    for altered in (_proposal(quantity=1), _proposal(actor="bob"),
                    _proposal(world="other")):
        with pytest.raises(ValueError, match="changed"):
            new_engine.step(reloaded_world, reloaded_people[0], altered,
                            world_characters=reloaded_people)
    switched = _proposal().model_copy(update={"action_type": "wait"})
    with pytest.raises(ValueError, match="changed"):
        new_engine.step(reloaded_world, reloaded_people[0], switched,
                        world_characters=reloaded_people)
    assert _amounts(store) == (2, 2, 1, 1)


def test_preflight_rejection_consumes_only_existing_rejection_tick_not_material(tmp_path):
    store, world, people, authority = _setup(tmp_path)
    authority.denied = True
    step = SimulationEngine(store, timed_harvest_authority=authority).step(
        world, people[0], _proposal(), world_characters=people,
    )
    assert not step.result.accepted
    assert step.result.failure_code == "harvest_preflight_rejected"
    assert world.simulation_time == datetime(2030, 1, 1, tzinfo=timezone.utc) + timedelta(seconds=60)
    assert _amounts(store) == (4, 0, 0, 1)
    with pytest.raises(ValueError, match="changed"):
        SimulationEngine(store, timed_harvest_authority=authority).step(
            world, people[0], _proposal(quantity=1), world_characters=people,
        )
    assert _amounts(store) == (4, 0, 0, 1)


@pytest.mark.parametrize("params", [
    {"quantity": 0}, {"quantity": True}, {"local_day": -1},
    {"duration_seconds": 1}, {"source_id": "remote"}, {"organization_id": "other"},
])
def test_invalid_or_untrusted_requests_cannot_create_material(tmp_path, params):
    store, world, people, authority = _setup(tmp_path)
    step = SimulationEngine(store, timed_harvest_authority=authority).step(
        world, people[0], _proposal(**params), world_characters=people,
    )
    assert not step.result.accepted
    assert _amounts(store) == (4, 0, 0, 1)


@pytest.mark.parametrize("extra", [{"actor": "intruder"}, {"world": "other"}])
def test_wrong_world_and_actor_cannot_extract(tmp_path, extra):
    store, world, people, authority = _setup(tmp_path)
    step = SimulationEngine(store, timed_harvest_authority=authority).step(
        world, people[0], _proposal(**extra), world_characters=people,
    )
    assert not step.result.accepted
    assert _amounts(store) == (4, 0, 0, 1)


def test_commit_fault_after_material_debit_rolls_everything_back(tmp_path):
    store, world, people, authority = _setup(tmp_path)
    authority.fail_after_debit = True
    with pytest.raises(RuntimeError, match="Injected failure"):
        SimulationEngine(store, timed_harvest_authority=authority).step(
            world, people[0], _proposal(), world_characters=people,
        )
    assert _amounts(store) == (4, 0, 0, 0)
    assert world.simulation_tick == 0
    assert store.load_world(world.world_id).simulation_tick == 0
    assert store.get_action_result("harvest-1") is None
    assert store.list_events(world.world_id) == []
    assert store.list_memories("alice") == []


def test_fault_at_action_result_sql_rolls_back_material_and_events(tmp_path):
    store, world, people, authority = _setup(tmp_path)
    with store._connect() as c:
        c.execute("""CREATE TRIGGER fail_harvest_result BEFORE INSERT ON action_results
                     BEGIN SELECT RAISE(ABORT, 'injected after material event'); END;""")
    with pytest.raises(sqlite3.IntegrityError, match="injected after material event"):
        SimulationEngine(store, timed_harvest_authority=authority).step(
            world, people[0], _proposal(), world_characters=people,
        )
    assert _amounts(store) == (4, 0, 0, 0)
    assert store.load_world(world.world_id).simulation_tick == 0
    assert store.list_events(world.world_id) == []


def test_inconsistent_material_receipt_is_not_authoritative_success(tmp_path):
    store, world, people, authority = _setup(tmp_path)
    authority.bad_receipt = True
    with pytest.raises(ValueError, match="receipt disagrees"):
        SimulationEngine(store, timed_harvest_authority=authority).step(
            world, people[0], _proposal(), world_characters=people,
        )
    assert _amounts(store) == (4, 0, 0, 0)
    assert store.get_action_result("harvest-1") is None


def test_stale_or_partial_population_refuses_commit_without_clock_change(tmp_path):
    store, world, people, authority = _setup(tmp_path, people=("alice", "bob", "clara"))
    with pytest.raises(ValueError, match="Population changed"):
        SimulationEngine(store, timed_harvest_authority=authority).step(
            world, people[0], _proposal(), world_characters=people[:2],
        )
    assert _amounts(store) == (4, 0, 0, 0)
    assert world.simulation_tick == 0

    class _StaleAuthority(_FiniteStubAuthority):
        def authorize(self, world, actor, request, store):
            terms = super().authorize(world, actor, request, store)
            changed = store.load_world(world.world_id)
            changed.properties["external_change"] = "after-preflight"
            store.save_world(changed)
            return terms

    with pytest.raises(ValueError, match="World changed"):
        SimulationEngine(store, timed_harvest_authority=_StaleAuthority()).step(
            world, people[0], _proposal(), world_characters=people,
        )
    assert _amounts(store) == (4, 0, 0, 0)
    assert world.simulation_tick == 0


def test_save_reload_continue_and_incompatible_duration_fail_closed(tmp_path):
    store, world, people, authority = _setup(tmp_path)
    engine = SimulationEngine(store, timed_harvest_authority=authority)
    engine.step(world, people[0], _proposal(quantity=1), world_characters=people)
    reload_store = SQLiteStore(store.database_path)
    reload_store.initialize()  # additive migration is safe to rerun
    updated_world = reload_store.load_world(world.world_id)
    updated_people = [reload_store.load_character(p.character_id) for p in people]
    SimulationEngine(reload_store, timed_harvest_authority=authority).step(
        updated_world, updated_people[0],
        _proposal(action_id="harvest-2", quantity=2),
        world_characters=updated_people,
    )
    assert updated_world.simulation_tick == 2
    assert _amounts(store) == (1, 3, 2, 2)

    invalid = _FiniteStubAuthority(duration=True)
    rejected = SimulationEngine(reload_store, timed_harvest_authority=invalid).step(
        updated_world, updated_people[0],
        _proposal(action_id="harvest-3", quantity=1),
        world_characters=updated_people,
    )
    assert not rejected.result.accepted
    assert rejected.result.failure_code == "harvest_preflight_rejected"
    assert _amounts(store) == (1, 3, 2, 3)


def test_missing_authority_and_unavailable_local_actor_fail_closed(tmp_path):
    store, world, people, authority = _setup(tmp_path)
    missing = SimulationEngine(store).step(
        world, people[0], _proposal(), world_characters=people,
    )
    assert not missing.result.accepted
    assert missing.result.failure_code == "harvest_authority_missing"
    assert _amounts(store) == (4, 0, 0, 1)

    people[0].body.location_id = "town"
    store.save_character(people[0])
    denied = SimulationEngine(store, timed_harvest_authority=authority).step(
        world, people[0], _proposal(action_id="harvest-2"), world_characters=people,
    )
    assert not denied.result.accepted
    assert denied.result.failure_code == "harvest_preflight_rejected"
    assert _amounts(store) == (4, 0, 0, 2)


@pytest.mark.parametrize("bad_parameters", [False, True])
def test_private_policy_rationale_is_not_in_events_memories_or_replay_ledger(tmp_path, bad_parameters):
    store, world, people, authority = _setup(tmp_path)
    proposal = _proposal()
    proposal.rationale = "PRIVATE_POLICY_REASONING_CANARY"
    if bad_parameters:
        proposal.parameters["model_private_trace"] = "PRIVATE_POLICY_REASONING_CANARY"
    step = SimulationEngine(store, timed_harvest_authority=authority).step(
        world, people[0], proposal, world_characters=people,
    )
    assert step.result.accepted != bad_parameters
    with store._connect() as c:
        all_persisted = "\\n".join(
            row[0] for table, column in (
                ("world_events", "event_json"),
                ("character_memories", "memory_json"),
                ("timed_harvest_requests_v1", "request_fingerprint"),
            ) for row in c.execute(f"SELECT {column} FROM {table}")
        )
    assert "PRIVATE_POLICY_REASONING_CANARY" not in all_persisted
    digest = store.get_timed_harvest_attempt_identity("harvest-1")
    assert len(digest) == 64
    assert digest.isascii()

from datetime import datetime, timezone

from app.domain.models import BodyState, CharacterState, Location, WorldState
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.engine import SimulationEngine
from app.simulation.world_scheduler import WorldSimulationScheduler


def make_character(identifier, world_id):
    return CharacterState(character_id=identifier, world_id=world_id, name=identifier, body=BodyState(location_id="room"))


def test_world_scheduler_rotates_and_advances_all_needs_atomically(tmp_path):
    store = SQLiteStore(tmp_path / "world.sqlite3")
    store.initialize()
    world = WorldState(world_id="w", name="test", simulation_time=datetime(2030, 1, 1, tzinfo=timezone.utc), tick_duration_seconds=60, locations={"room": Location(location_id="room", name="Room")})
    alice, bob = make_character("alice", "w"), make_character("bob", "w")
    scheduler = WorldSimulationScheduler(SimulationEngine(store))

    first = scheduler.run_tick(world, [bob, alice])
    assert first.acting_character_id == "alice"
    assert world.simulation_tick == 1
    assert alice.body.hunger > 0
    assert bob.body.hunger > 0
    assert store.load_character("bob").body.hunger == bob.body.hunger

    second = scheduler.run_tick(world, [alice, bob])
    assert second.acting_character_id == "bob"
    assert world.simulation_tick == 2
    assert alice.body.hunger == bob.body.hunger
    assert store.load_character("alice").body.hunger == alice.body.hunger
    assert store.load_character("bob").body.hunger == bob.body.hunger


def test_world_scheduler_rejects_duplicate_character_ids(tmp_path):
    store = SQLiteStore(tmp_path / "world.sqlite3")
    store.initialize()
    world = WorldState(world_id="w", name="test")
    alice = make_character("alice", "w")
    scheduler = WorldSimulationScheduler(SimulationEngine(store))
    try:
        scheduler.run_tick(world, [alice, alice])
    except ValueError as exc:
        assert "unique" in str(exc)
    else:
        raise AssertionError("duplicate IDs must be rejected")


def test_world_scheduler_restores_round_robin_cursor_after_restart(tmp_path):
    database = tmp_path / "world.sqlite3"
    store = SQLiteStore(database)
    store.initialize()
    world = WorldState(
        world_id="w", name="test",
        simulation_time=datetime(2030, 1, 1, tzinfo=timezone.utc),
        tick_duration_seconds=60,
        locations={"room": Location(location_id="room", name="Room")},
    )
    alice, bob = make_character("alice", "w"), make_character("bob", "w")

    first_scheduler = WorldSimulationScheduler(SimulationEngine(store))
    first = first_scheduler.run_tick(world, [alice, bob])
    assert first.acting_character_id == "alice"

    restarted_scheduler = WorldSimulationScheduler(SimulationEngine(store))
    second = restarted_scheduler.run_tick(world, [alice, bob])
    assert second.acting_character_id == "bob"
    assert store.load_scheduler_cursor("w") == "alice"



def test_world_scheduler_advances_age_and_records_stage_changes_for_all(tmp_path):
    store = SQLiteStore(tmp_path / "biology-world.sqlite3")
    store.initialize()
    world = WorldState(
        world_id="biology-world",
        name="Biology world",
        tick_duration_seconds=864,
        locations={"room": Location(location_id="room", name="Room")},
        properties={"life_stage_thresholds_days": {"newborn": 0, "adult": 10}},
    )
    alice = CharacterState(
        character_id="alice", world_id=world.world_id, name="Alice",
        body=BodyState(location_id="room", age_days=9.99, life_stage="newborn"),
    )
    bob = CharacterState(
        character_id="bob", world_id=world.world_id, name="Bob",
        body=BodyState(location_id="room", age_days=9.99, life_stage="newborn"),
    )

    result = WorldSimulationScheduler(SimulationEngine(store)).run_tick(world, [alice, bob])

    assert alice.body.age_days == 10.0
    assert bob.body.age_days == 10.0
    assert alice.body.life_stage == "adult"
    assert bob.body.life_stage == "adult"
    transitions = [
        event for event in result.step.events
        if event.event_type.value == "biology.life_stage_changed"
    ]
    assert {event.actor_character_id for event in transitions} == {"alice", "bob"}
    persisted = store.list_events(world.world_id)
    assert len([event for event in persisted if event.event_type.value == "biology.life_stage_changed"]) == 2



def test_world_scheduler_runs_autonomous_ownership_responses(tmp_path):
    from app.domain.models import WorldObject
    from app.simulation.ownership_requests import OwnershipRequestEngine
    from app.simulation.ownership_response import (
        OwnershipResponseDecision,
        OwnershipResponseScheduler,
    )

    class AcceptProvider:
        def __init__(self, request_id):
            self.request_id = request_id

        def decide(self, context):
            assert context.actor_id == "alice"
            return OwnershipResponseDecision(
                action="accept", request_id=self.request_id
            )

    store = SQLiteStore(tmp_path / "ownership-world.sqlite3")
    store.initialize()
    world = WorldState(
        world_id="ownership-world",
        name="Ownership world",
        locations={"room": Location(location_id="room", name="Room")},
        objects={
            "lamp": WorldObject(
                object_id="lamp", name="Lamp", location_id="room",
                owner_character_id="alice",
            )
        },
    )
    alice, bob = make_character("alice", world.world_id), make_character("bob", world.world_id)
    request = OwnershipRequestEngine().request_object(world, bob, alice, "lamp", store)
    ownership_scheduler = OwnershipResponseScheduler(
        store, AcceptProvider(request.request_id)
    )
    scheduler = WorldSimulationScheduler(
        SimulationEngine(store),
        ownership_response_scheduler=ownership_scheduler,
    )

    result = scheduler.run_tick(world, [alice, bob])

    assert len(result.ownership_response_results) == 2
    assert result.ownership_response_results[0].status == "responded_accept"
    assert world.objects["lamp"].owner_character_id == "bob"
    assert store.load_world(world.world_id).objects["lamp"].owner_character_id == "bob"

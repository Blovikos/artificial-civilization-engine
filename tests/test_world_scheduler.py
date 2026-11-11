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

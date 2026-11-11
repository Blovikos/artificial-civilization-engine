from datetime import datetime, timedelta, timezone

from app.domain.models import (
    ActionProposal,
    BodyState,
    CharacterState,
    EventType,
    Goal,
    Location,
    WorldObject,
    WorldState,
)
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.engine import (
    ActionExecutor,
    PerceptionEngine,
    SimulationEngine,
)


def build_world_and_character():
    room = Location(
        location_id="room",
        name="Room",
        description="A quiet room.",
        properties={
            "exits": ["garden"],
            "travel_durations_seconds": {"garden": 600},
        },
    )
    garden = Location(
        location_id="garden",
        name="Garden",
        description="A small green garden.",
        properties={"exits": ["room"]},
    )
    lamp = WorldObject(
        object_id="lamp",
        name="Lamp",
        description="A desk lamp.",
        location_id="room",
    )
    world = WorldState(
        world_id="test-world",
        name="Test world",
        simulation_time=datetime(2026, 1, 1, 9, 0, tzinfo=timezone.utc),
        tick_duration_seconds=60,
        locations={"room": room, "garden": garden},
        objects={"lamp": lamp},
    )
    character = CharacterState(
        character_id="mira",
        world_id=world.world_id,
        name="Mira",
        body=BodyState(location_id="room"),
        goals=[
            Goal(
                description="Explore the garden",
                priority=0.8,
                target_conditions={"destination_id": "garden"},
            )
        ],
    )
    return world, character


def test_perception_only_returns_objects_in_current_location():
    world, character = build_world_and_character()
    observation = PerceptionEngine().observe(world, character)

    assert observation.location_id == "room"
    assert observation.visible_object_ids == ["lamp"]
    assert "garden" in observation.visible_exit_ids
    assert "A small green garden" not in observation.location_description


def test_action_executor_rejects_unreachable_destination():
    world, character = build_world_and_character()
    proposal = ActionProposal(
        world_id=world.world_id,
        actor_character_id=character.character_id,
        action_type="move",
        parameters={"destination_id": "secret-lab"},
    )
    execution = ActionExecutor().execute(world, character, proposal)

    assert execution.result.accepted is False
    assert execution.event is None
    assert character.body.location_id == "room"


def test_action_executor_uses_one_return_contract_for_wait_and_move():
    world, character = build_world_and_character()
    wait = ActionProposal(
        world_id=world.world_id,
        actor_character_id=character.character_id,
        action_type="wait",
    )
    move = ActionProposal(
        world_id=world.world_id,
        actor_character_id=character.character_id,
        action_type="move",
        parameters={"destination_id": "garden"},
    )

    wait_execution = ActionExecutor().execute(world, character, wait)
    move_execution = ActionExecutor().execute(world, character, move)

    assert wait_execution.result.accepted is True
    assert wait_execution.event is None
    assert move_execution.result.accepted is True
    assert move_execution.event is not None


def test_simulation_step_perceives_remembers_moves_and_persists(tmp_path):
    store = SQLiteStore(tmp_path / "simulation.sqlite3")
    store.initialize()
    world, character = build_world_and_character()
    engine = SimulationEngine(store)

    step = engine.step(world, character)

    assert step.observation.location_id == "room"
    assert step.proposal.action_type == "move"
    assert step.result.accepted is True
    assert character.body.location_id == "garden"
    assert len(character.memory_ids) == 2
    assert [event.event_type for event in step.events] == [
        EventType.OBSERVATION_RECORDED,
        EventType.MEMORY_RECORDED,
        EventType.ACTION_PROPOSED,
        EventType.ACTION_EXECUTED,
    ]

    restored_world = store.load_world(world.world_id)
    restored_character = store.load_character(character.character_id)
    assert restored_world is not None
    assert restored_character is not None
    assert restored_character.body.location_id == "garden"
    assert len(store.list_memories(character.character_id)) == 2
    assert len(store.list_events(world.world_id)) == 4
    assert store.get_action_result(step.proposal.action_id) == step.result


def test_replayed_action_id_does_not_apply_or_persist_twice(tmp_path):
    store = SQLiteStore(tmp_path / "idempotency.sqlite3")
    store.initialize()
    world, character = build_world_and_character()
    engine = SimulationEngine(store)
    proposal = ActionProposal(
        action_id="stable-action-001",
        world_id=world.world_id,
        actor_character_id=character.character_id,
        action_type="move",
        parameters={"destination_id": "garden"},
    )

    first = engine.step(world, character, proposal=proposal)
    event_count = len(store.list_events(world.world_id))
    memory_count = len(store.list_memories(character.character_id))

    replay = engine.step(world, character, proposal=proposal)

    assert first.result.accepted is True
    assert replay.result == first.result
    assert replay.events == []
    assert replay.memories == []
    assert character.body.location_id == "garden"
    assert len(store.list_events(world.world_id)) == event_count
    assert len(store.list_memories(character.character_id)) == memory_count


def test_failed_step_commit_rolls_back_database_and_live_state(tmp_path):
    import sqlite3
    import pytest

    database = tmp_path / "rollback.sqlite3"
    store = SQLiteStore(database)
    store.initialize()
    world, character = build_world_and_character()

    with sqlite3.connect(database) as connection:
        connection.execute("""
            CREATE TRIGGER reject_memory_insert
            BEFORE INSERT ON character_memories
            BEGIN
                SELECT RAISE(ABORT, 'simulated persistence failure');
            END;
        """)

    with pytest.raises(sqlite3.IntegrityError, match="simulated persistence failure"):
        SimulationEngine(store).step(world, character)

    assert character.body.location_id == "room"
    assert character.memory_ids == []
    assert store.load_world(world.world_id) is None
    assert store.load_character(character.character_id) is None
    assert store.list_events(world.world_id) == []
    assert store.list_memories(character.character_id) == []



def test_successful_step_advances_virtual_clock_by_one_tick(tmp_path):
    store = SQLiteStore(tmp_path / "clock.sqlite3")
    store.initialize()
    world, character = build_world_and_character()
    start_time = world.simulation_time

    step = SimulationEngine(store).step(world, character)

    assert world.simulation_tick == 1
    assert world.simulation_time == start_time + timedelta(minutes=10)
    assert step.observation.observed_at == start_time
    assert all(event.occurred_at == start_time for event in step.events[:-1])
    assert step.events[-1].occurred_at == start_time + timedelta(minutes=10)
    assert step.memories[0].occurred_at == start_time
    assert step.memories[1].occurred_at == start_time + timedelta(minutes=10)
    assert step.result.completed_at == world.simulation_time

    restored = store.load_world(world.world_id)
    assert restored is not None
    assert restored.simulation_tick == 1
    assert restored.simulation_time == world.simulation_time


def test_wait_also_consumes_one_simulation_tick(tmp_path):
    store = SQLiteStore(tmp_path / "wait-clock.sqlite3")
    store.initialize()
    world, character = build_world_and_character()
    start_time = world.simulation_time
    wait = ActionProposal(
        world_id=world.world_id,
        actor_character_id=character.character_id,
        action_type="wait",
        proposed_at=start_time,
    )

    step = SimulationEngine(store).step(world, character, proposal=wait)

    assert step.result.accepted is True
    assert step.result.completed_at == start_time + timedelta(seconds=world.tick_duration_seconds)
    assert world.simulation_tick == 1
    assert world.simulation_time == start_time + timedelta(seconds=world.tick_duration_seconds)
    assert character.body.location_id == "room"


def test_failed_step_does_not_advance_live_world_clock(tmp_path):
    import sqlite3
    import pytest

    database = tmp_path / "clock-rollback.sqlite3"
    store = SQLiteStore(database)
    store.initialize()
    world, character = build_world_and_character()
    original_time = world.simulation_time
    original_tick = world.simulation_tick

    with sqlite3.connect(database) as connection:
        connection.execute("""
            CREATE TRIGGER reject_clock_memory
            BEFORE INSERT ON character_memories
            BEGIN
                SELECT RAISE(ABORT, 'clock persistence failure');
            END;
        """)

    with pytest.raises(sqlite3.IntegrityError, match="clock persistence failure"):
        SimulationEngine(store).step(world, character)

    assert world.simulation_time == original_time
    assert world.simulation_tick == original_tick



def test_move_uses_travel_duration_defined_by_world_rules(tmp_path):
    store = SQLiteStore(tmp_path / "travel-duration.sqlite3")
    store.initialize()
    world, character = build_world_and_character()
    start = world.simulation_time

    step = SimulationEngine(store).step(world, character)

    assert step.result.accepted is True
    assert step.result.completed_at == start + timedelta(minutes=10)
    assert step.events[-1].occurred_at == step.result.completed_at
    assert world.simulation_time == step.result.completed_at


def test_invalid_travel_duration_rejects_move_without_mutation(tmp_path):
    store = SQLiteStore(tmp_path / "invalid-duration.sqlite3")
    store.initialize()
    world, character = build_world_and_character()
    world.locations["room"].properties["travel_durations_seconds"] = {"garden": -10}

    step = SimulationEngine(store).step(world, character)

    assert step.result.accepted is False
    assert "positive integer" in step.result.reason
    assert character.body.location_id == "room"
    assert world.simulation_time == datetime(2026, 1, 1, 9, 1, tzinfo=timezone.utc)

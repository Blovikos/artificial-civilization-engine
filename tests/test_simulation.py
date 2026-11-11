from app.domain.models import (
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
        properties={"exits": ["garden"]},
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
    from app.domain.models import ActionProposal

    proposal = ActionProposal(
        world_id=world.world_id,
        actor_character_id=character.character_id,
        action_type="move",
        parameters={"destination_id": "secret-lab"},
    )
    result = ActionExecutor().execute(world, character, proposal)

    assert result.accepted is False
    assert character.body.location_id == "room"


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


def test_second_step_observes_new_location(tmp_path):
    store = SQLiteStore(tmp_path / "two-steps.sqlite3")
    store.initialize()
    world, character = build_world_and_character()
    engine = SimulationEngine(store)

    engine.step(world, character)
    second = engine.step(world, character)

    assert second.observation.location_id == "garden"
    assert second.proposal.action_type == "wait"
    assert second.result.accepted is True
    assert character.body.location_id == "garden"

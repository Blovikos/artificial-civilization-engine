from datetime import datetime, timezone

from app.domain.models import (
    BodyState, CharacterState, EventType, Location, MemoryEntry,
    MemorySource, WorldObject, WorldState,
)
from app.simulation.engine import BeliefEngine, PerceptionEngine


def make_world(owner_id=None):
    return WorldState(
        world_id="awareness-world",
        name="Ownership awareness test",
        simulation_time=datetime(2030, 1, 1, tzinfo=timezone.utc),
        locations={
            "room": Location(location_id="room", name="Room"),
            "hidden": Location(location_id="hidden", name="Hidden room"),
        },
        objects={
            "visible": WorldObject(
                object_id="visible", name="Visible object", location_id="room",
                owner_character_id=owner_id,
            ),
            "hidden": WorldObject(
                object_id="hidden", name="Hidden object", location_id="hidden",
                owner_character_id="secret-owner",
            ),
        },
    )


def make_character(world):
    return CharacterState(
        character_id="observer", world_id=world.world_id, name="Observer",
        body=BodyState(location_id="room"),
    )


def observed_memory(character, occurred_at):
    return MemoryEntry(
        character_id=character.character_id,
        source=MemorySource.OBSERVED,
        content="I observed the room.",
        occurred_at=occurred_at,
        recorded_at=occurred_at,
    )


def current_owner_belief(character):
    return next(
        belief for belief in character.beliefs
        if belief.subject_id == "visible"
        and belief.predicate == "current_owner"
        and belief.is_current
    )


def test_perception_only_exposes_ownership_of_visible_objects():
    world = make_world(owner_id="owner-1")
    character = make_character(world)

    observation = PerceptionEngine().observe(world, character)

    assert observation.visible_object_owners == {"visible": "owner-1"}
    assert "hidden" not in observation.visible_object_owners


def test_direct_observation_creates_belief_about_object_owner():
    world = make_world(owner_id="owner-1")
    character = make_character(world)
    observation = PerceptionEngine().observe(world, character)
    observation.observed_at = world.simulation_time
    memory = observed_memory(character, world.simulation_time)

    events = BeliefEngine().record_observation(character, observation, memory)
    belief = current_owner_belief(character)

    assert belief.object_value == "owner-1"
    assert "owner-1" in belief.statement
    assert belief.source_memory_ids == [memory.memory_id]
    assert any(
        event.event_type == EventType.BELIEF_CREATED
        and event.payload.get("predicate") == "current_owner"
        for event in events
    )


def test_unowned_object_is_distinguished_from_unknown_ownership():
    world = make_world(owner_id=None)
    character = make_character(world)
    observation = PerceptionEngine().observe(world, character)
    memory = observed_memory(character, world.simulation_time)

    BeliefEngine().record_observation(character, observation, memory)

    belief = current_owner_belief(character)
    assert belief.object_value == "__unowned__"
    assert "unowned" in belief.statement


def test_new_direct_observation_supersedes_previous_owner_belief():
    world = make_world(owner_id="owner-1")
    character = make_character(world)
    engine = BeliefEngine()
    first_observation = PerceptionEngine().observe(world, character)
    first_observation.observed_at = world.simulation_time
    first_memory = observed_memory(character, world.simulation_time)
    engine.record_observation(character, first_observation, first_memory)
    old_belief = current_owner_belief(character)

    world.objects["visible"].owner_character_id = "owner-2"
    later_time = datetime(2030, 1, 1, 0, 1, tzinfo=timezone.utc)
    second_observation = PerceptionEngine().observe(world, character)
    second_observation.observed_at = later_time
    second_memory = observed_memory(character, later_time)
    events = engine.record_observation(character, second_observation, second_memory)

    new_belief = current_owner_belief(character)
    assert old_belief.is_current is False
    assert old_belief.superseded_by_belief_id == new_belief.belief_id
    assert new_belief.object_value == "owner-2"
    assert any(
        event.event_type == EventType.BELIEF_SUPERSEDED
        and event.payload.get("predicate") == "current_owner"
        for event in events
    )


def test_repeated_observation_adds_evidence_without_duplicate_current_belief():
    world = make_world(owner_id="owner-1")
    character = make_character(world)
    engine = BeliefEngine()
    first = PerceptionEngine().observe(world, character)
    first.observed_at = world.simulation_time
    engine.record_observation(character, first, observed_memory(character, world.simulation_time))

    later_time = datetime(2030, 1, 1, 0, 1, tzinfo=timezone.utc)
    second = PerceptionEngine().observe(world, character)
    second.observed_at = later_time
    engine.record_observation(character, second, observed_memory(character, later_time))

    current = [
        belief for belief in character.beliefs
        if belief.subject_id == "visible"
        and belief.predicate == "current_owner"
        and belief.is_current
    ]
    assert len(current) == 1
    assert current[0].evidence_count == 2

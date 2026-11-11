import pytest
from pydantic import ValidationError

from app.domain.models import (
    ActionProposal,
    BodyState,
    CharacterState,
    EventType,
    MemoryEntry,
    MemorySource,
    WorldEvent,
    WorldState,
)


def test_character_has_persistent_identity_and_separate_state_layers():
    world = WorldState(name="Test world")
    character = CharacterState(
        world_id=world.world_id,
        name="Mira",
        body=BodyState(location_id="home"),
    )

    assert character.character_id
    assert character.body.location_id == "home"
    assert character.cognition.stress == 0.0


def test_memory_requires_explicit_provenance():
    memory = MemoryEntry(
        character_id="c-1",
        source=MemorySource.REPORTED,
        content="A neighbor said the shop is closed.",
        source_character_id="c-2",
    )

    assert memory.source == MemorySource.REPORTED
    assert memory.source_character_id == "c-2"


def test_memory_confidence_is_bounded():
    with pytest.raises(ValidationError):
        MemoryEntry(
            character_id="c-1",
            source=MemorySource.INFERRED,
            content="Unsupported certainty",
            confidence=1.5,
        )


def test_world_event_is_structured():
    event = WorldEvent(
        world_id="w-1",
        event_type=EventType.OBSERVATION_RECORDED,
        actor_character_id="c-1",
        payload={"object_id": "door-1"},
    )

    assert event.event_type.value == "perception.observation_recorded"
    assert event.payload["object_id"] == "door-1"


def test_action_proposal_does_not_execute_itself():
    proposal = ActionProposal(
        world_id="w-1",
        actor_character_id="c-1",
        action_type="move",
        parameters={"destination_id": "park"},
    )

    assert proposal.action_type == "move"
    assert proposal.proposed_at is not None

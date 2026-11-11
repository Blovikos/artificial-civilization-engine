from datetime import datetime, timezone

import pytest

from app.domain.models import (
    ActionProposal, BodyState, CharacterState, EventType, Location,
    WorldObject, WorldState,
)
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.engine import ActionExecutor, SimulationEngine


def population():
    room = Location(location_id="room", name="Room")
    world = WorldState(
        world_id="ownership-world", name="Ownership test",
        simulation_time=datetime(2030, 1, 1, tzinfo=timezone.utc),
        tick_duration_seconds=60,
        locations={"room": room},
        objects={"tool": WorldObject(
            object_id="tool", name="Tool", location_id="room",
            properties={"quantity": 3},
        )},
    )
    owner = CharacterState(
        character_id="owner", world_id=world.world_id, name="Owner",
        body=BodyState(location_id="room"),
    )
    recipient = CharacterState(
        character_id="recipient", world_id=world.world_id, name="Recipient",
        body=BodyState(location_id="room"),
    )
    return world, owner, recipient


def proposal(world, actor, action_type, **parameters):
    return ActionProposal(
        world_id=world.world_id, actor_character_id=actor.character_id,
        action_type=action_type, parameters=parameters,
    )


def test_claim_unowned_object_is_persisted_atomically(tmp_path):
    store = SQLiteStore(tmp_path / "claim.sqlite3")
    store.initialize()
    world, owner, recipient = population()

    step = SimulationEngine(store).step(
        world, owner, proposal=proposal(world, owner, "claim", object_id="tool"),
        world_characters=[owner, recipient],
    )

    assert step.result.accepted is True
    assert world.objects["tool"].owner_character_id == "owner"
    assert step.events[-1].event_type == EventType.OBJECT_CLAIMED
    restored = store.load_world(world.world_id)
    assert restored is not None
    assert restored.objects["tool"].owner_character_id == "owner"
    assert store.list_events(world.world_id)[-1].event_type == EventType.OBJECT_CLAIMED


def test_cannot_claim_an_already_owned_object():
    world, owner, recipient = population()
    world.objects["tool"].owner_character_id = "owner"

    execution = ActionExecutor().execute(
        world, recipient, proposal(world, recipient, "claim", object_id="tool"),
    )

    assert execution.result.accepted is False
    assert execution.result.failure_code == "already_owned"
    assert world.objects["tool"].owner_character_id == "owner"


def test_only_owner_can_transfer_object():
    world, owner, recipient = population()
    world.objects["tool"].owner_character_id = "owner"

    execution = ActionExecutor().execute(
        world, recipient,
        proposal(world, recipient, "transfer", object_id="tool", recipient_character_id="owner"),
        world_characters=[owner, recipient],
    )

    assert execution.result.accepted is False
    assert execution.result.failure_code == "not_owner"
    assert world.objects["tool"].owner_character_id == "owner"


def test_transfer_requires_present_colocated_recipient():
    world, owner, recipient = population()
    world.objects["tool"].owner_character_id = "owner"
    recipient.body.location_id = "elsewhere"

    execution = ActionExecutor().execute(
        world, owner,
        proposal(world, owner, "transfer", object_id="tool", recipient_character_id="recipient"),
        world_characters=[owner, recipient],
    )

    assert execution.result.accepted is False
    assert execution.result.failure_code == "recipient_not_co_located"
    assert world.objects["tool"].owner_character_id == "owner"


def test_transfer_changes_owner_without_changing_quantity(tmp_path):
    store = SQLiteStore(tmp_path / "transfer.sqlite3")
    store.initialize()
    world, owner, recipient = population()
    world.objects["tool"].owner_character_id = "owner"
    store.save_world(world)
    store.save_character(owner)
    store.save_character(recipient)

    step = SimulationEngine(store).step(
        world, owner,
        proposal=proposal(world, owner, "transfer", object_id="tool", recipient_character_id="recipient"),
        world_characters=[owner, recipient],
    )

    assert step.result.accepted is True
    assert step.events[-1].event_type == EventType.OBJECT_TRANSFERRED
    assert world.objects["tool"].owner_character_id == "recipient"
    assert world.objects["tool"].properties["quantity"] == 3
    restored = store.load_world(world.world_id)
    assert restored is not None
    assert restored.objects["tool"].owner_character_id == "recipient"
    event = store.list_events(world.world_id)[-1]
    assert event.payload["from_character_id"] == "owner"
    assert event.payload["to_character_id"] == "recipient"


def test_transfer_rejects_unknown_recipient():
    world, owner, recipient = population()
    world.objects["tool"].owner_character_id = "owner"

    execution = ActionExecutor().execute(
        world, owner,
        proposal(world, owner, "transfer", object_id="tool", recipient_character_id="missing"),
        world_characters=[owner, recipient],
    )

    assert execution.result.accepted is False
    assert execution.result.failure_code == "recipient_unavailable"
    assert world.objects["tool"].owner_character_id == "owner"

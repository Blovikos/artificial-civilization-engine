from datetime import datetime, timezone

import pytest

from app.domain.models import (
    BodyState,
    CharacterState,
    EventType,
    Location,
    MemorySource,
    OwnershipRequestStatus,
    WorldObject,
    WorldState,
)
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.ownership_requests import (
    OwnershipRequestEngine,
    OwnershipRequestError,
)


def build_owned_world():
    world = WorldState(
        world_id="request-world",
        name="Request test world",
        simulation_time=datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc),
        locations={"room": Location(location_id="room", name="Room")},
        objects={
            "lamp": WorldObject(
                object_id="lamp",
                name="Desk lamp",
                location_id="room",
                owner_character_id="owner",
            )
        },
    )
    owner = CharacterState(
        character_id="owner",
        world_id=world.world_id,
        name="Alex",
        body=BodyState(location_id="room"),
    )
    requester = CharacterState(
        character_id="requester",
        world_id=world.world_id,
        name="Mira",
        body=BodyState(location_id="room"),
    )
    return world, owner, requester


def initialized_store(tmp_path):
    store = SQLiteStore(tmp_path / "ownership-requests.sqlite3")
    store.initialize()
    return store


def test_request_is_persisted_and_does_not_transfer_ownership(tmp_path):
    store = initialized_store(tmp_path)
    world, owner, requester = build_owned_world()

    request = OwnershipRequestEngine().request_object(
        world, requester, owner, "lamp", store, request_id="request-001"
    )

    assert request.status == OwnershipRequestStatus.PENDING
    assert world.objects["lamp"].owner_character_id == "owner"
    assert store.load_ownership_request("request-001") == request
    assert len(store.list_ownership_requests(world.world_id, "pending")) == 1
    assert len(store.list_memories(owner.character_id)) == 1
    assert len(store.list_memories(requester.character_id)) == 1
    owner_memory = store.list_memories(owner.character_id)[0]
    requester_memory = store.list_memories(requester.character_id)[0]
    assert owner_memory.source == "reported"
    assert owner_memory.source_character_id == requester.character_id
    assert requester_memory.source == "experienced"
    assert "asked" in requester_memory.content


def test_owner_acceptance_transfers_object_and_records_both_histories(tmp_path):
    store = initialized_store(tmp_path)
    world, owner, requester = build_owned_world()
    engine = OwnershipRequestEngine()
    request = engine.request_object(world, requester, owner, "lamp", store)

    resolved = engine.respond_to_request(
        world, owner, requester, request.request_id, "accept", store
    )

    assert resolved.status == OwnershipRequestStatus.ACCEPTED
    assert resolved.resolved_at == world.simulation_time
    assert world.objects["lamp"].owner_character_id == requester.character_id
    assert store.load_world(world.world_id).objects["lamp"].owner_character_id == requester.character_id
    assert store.load_ownership_request(request.request_id).status == OwnershipRequestStatus.ACCEPTED
    events = store.list_events(world.world_id)
    assert any(event.event_type == EventType.OBJECT_TRANSFERRED for event in events)
    assert any(event.event_type == EventType.OWNERSHIP_REQUEST_ACCEPTED for event in events)
    assert len(store.list_memories(owner.character_id)) == 2
    assert len(store.list_memories(requester.character_id)) == 2
    requester_memories = store.list_memories(requester.character_id)
    response_memory = next(memory for memory in requester_memories if memory.source == MemorySource.REPORTED)
    assert response_memory.source_character_id == owner.character_id


def test_owner_decline_keeps_ownership_unchanged(tmp_path):
    store = initialized_store(tmp_path)
    world, owner, requester = build_owned_world()
    engine = OwnershipRequestEngine()
    request = engine.request_object(world, requester, owner, "lamp", store)

    resolved = engine.respond_to_request(
        world, owner, requester, request.request_id, "decline", store,
        note="I still need it.",
    )

    assert resolved.status == OwnershipRequestStatus.DECLINED
    assert resolved.response_note == "I still need it."
    assert world.objects["lamp"].owner_character_id == owner.character_id
    assert not any(
        event.event_type == EventType.OBJECT_TRANSFERRED
        for event in store.list_events(world.world_id)
    )
    assert any(
        event.event_type == EventType.OWNERSHIP_REQUEST_DECLINED
        for event in store.list_events(world.world_id)
    )


def test_only_addressed_owner_can_respond(tmp_path):
    store = initialized_store(tmp_path)
    world, owner, requester = build_owned_world()
    engine = OwnershipRequestEngine()
    request = engine.request_object(world, requester, owner, "lamp", store)
    impostor = CharacterState(
        character_id="impostor", world_id=world.world_id, name="Sam",
        body=BodyState(location_id="room"),
    )

    with pytest.raises(OwnershipRequestError, match="Only the addressed"):
        engine.respond_to_request(
            world, impostor, requester, request.request_id, "accept", store
        )

    assert world.objects["lamp"].owner_character_id == owner.character_id
    assert store.load_ownership_request(request.request_id).status == OwnershipRequestStatus.PENDING


def test_request_requires_owner_requester_and_object_to_be_co_located(tmp_path):
    store = initialized_store(tmp_path)
    world, owner, requester = build_owned_world()
    requester.body.location_id = "elsewhere"

    with pytest.raises(OwnershipRequestError, match="share a location"):
        OwnershipRequestEngine().request_object(world, requester, owner, "lamp", store)

    assert store.list_ownership_requests(world.world_id) == []


def test_response_requires_object_to_still_be_owned_by_original_owner(tmp_path):
    store = initialized_store(tmp_path)
    world, owner, requester = build_owned_world()
    engine = OwnershipRequestEngine()
    request = engine.request_object(world, requester, owner, "lamp", store)
    world.objects["lamp"].owner_character_id = "someone-else"

    with pytest.raises(OwnershipRequestError, match="request is stale"):
        engine.respond_to_request(
            world, owner, requester, request.request_id, "accept", store
        )

    assert store.load_ownership_request(request.request_id).status == OwnershipRequestStatus.PENDING
    assert world.objects["lamp"].owner_character_id == "someone-else"


def test_request_cannot_be_resolved_twice(tmp_path):
    store = initialized_store(tmp_path)
    world, owner, requester = build_owned_world()
    engine = OwnershipRequestEngine()
    request = engine.request_object(world, requester, owner, "lamp", store)
    engine.respond_to_request(
        world, owner, requester, request.request_id, "decline", store
    )

    with pytest.raises(OwnershipRequestError, match="already been resolved"):
        engine.respond_to_request(
            world, owner, requester, request.request_id, "accept", store
        )

    assert world.objects["lamp"].owner_character_id == owner.character_id

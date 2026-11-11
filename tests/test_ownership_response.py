from datetime import datetime, timezone

from app.domain.models import (
    BodyState,
    CharacterState,
    Location,
    OwnershipRequestStatus,
    WorldObject,
    WorldState,
)
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.ownership_requests import OwnershipRequestEngine
from app.simulation.ownership_response import (
    OwnershipResponseDecision,
    OwnershipResponseScheduler,
)


class FixedProvider:
    def __init__(self, decision):
        self.decision = decision
        self.contexts = []

    def decide(self, context):
        self.contexts.append(context)
        return self.decision


def build_world():
    world = WorldState(
        world_id="response-world",
        name="Response test world",
        simulation_time=datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc),
        locations={"room": Location(location_id="room", name="Room")},
        objects={
            "lamp": WorldObject(
                object_id="lamp", name="Desk lamp", location_id="room",
                owner_character_id="owner",
            )
        },
    )
    owner = CharacterState(
        character_id="owner", world_id=world.world_id, name="Alex",
        body=BodyState(location_id="room"),
        traits={"generosity": 0.8},
    )
    requester = CharacterState(
        character_id="requester", world_id=world.world_id, name="Mira",
        body=BodyState(location_id="room"),
    )
    return world, owner, requester


def make_store(tmp_path):
    store = SQLiteStore(tmp_path / "ownership-response.sqlite3")
    store.initialize()
    return store


def create_request(store, world, owner, requester):
    return OwnershipRequestEngine().request_object(
        world, requester, owner, "lamp", store
    )


def test_owner_provider_can_accept_and_scheduler_applies_authoritative_transfer(tmp_path):
    store = make_store(tmp_path)
    world, owner, requester = build_world()
    request = create_request(store, world, owner, requester)
    provider = FixedProvider(OwnershipResponseDecision(
        action="accept", request_id=request.request_id,
        note="You can use it.", rationale="I do not need it right now.",
    ))
    scheduler = OwnershipResponseScheduler(store, provider)

    results = scheduler.run_cycle(world, [owner, requester])

    assert results[0].status == "responded_accept"
    assert world.objects["lamp"].owner_character_id == requester.character_id
    assert store.load_ownership_request(request.request_id).status == OwnershipRequestStatus.ACCEPTED
    assert len(provider.contexts) == 1
    context = provider.contexts[0]
    assert context.actor_id == owner.character_id
    assert context.actor_traits == {"generosity": 0.8}
    assert context.incoming_requests[0].requester_name == requester.name
    assert not hasattr(context, "requester_memories")
    assert len(store.list_memories(owner.character_id)) == 2
    assert len(store.list_memories(requester.character_id)) == 2


def test_owner_can_decline_without_transferring_object(tmp_path):
    store = make_store(tmp_path)
    world, owner, requester = build_world()
    request = create_request(store, world, owner, requester)
    provider = FixedProvider(OwnershipResponseDecision(
        action="decline", request_id=request.request_id,
    ))

    result = OwnershipResponseScheduler(store, provider).run_cycle(world, [owner, requester])

    assert result[0].status == "responded_decline"
    assert world.objects["lamp"].owner_character_id == owner.character_id
    assert store.load_ownership_request(request.request_id).status == OwnershipRequestStatus.DECLINED


def test_no_action_leaves_request_pending_and_does_not_repeat_before_cooldown(tmp_path):
    store = make_store(tmp_path)
    world, owner, requester = build_world()
    request = create_request(store, world, owner, requester)
    provider = FixedProvider(OwnershipResponseDecision(action="no_action"))
    scheduler = OwnershipResponseScheduler(store, provider, check_interval_seconds=900)

    first = scheduler.run_cycle(world, [owner, requester])
    second = scheduler.run_cycle(world, [owner, requester])

    assert first[0].status == "deferred"
    assert second[0].status == "cooldown"
    assert store.load_ownership_request(request.request_id).status == OwnershipRequestStatus.PENDING
    assert world.objects["lamp"].owner_character_id == owner.character_id
    assert len(provider.contexts) == 1


def test_scheduler_ignores_requests_when_participants_are_not_colocated(tmp_path):
    store = make_store(tmp_path)
    world, owner, requester = build_world()
    request = create_request(store, world, owner, requester)
    requester.body.location_id = "elsewhere"
    provider = FixedProvider(OwnershipResponseDecision(
        action="accept", request_id=request.request_id,
    ))

    result = OwnershipResponseScheduler(store, provider).run_cycle(world, [owner, requester])

    assert result[0].status == "no_pending_requests"
    assert provider.contexts == []
    assert store.load_ownership_request(request.request_id).status == OwnershipRequestStatus.PENDING


def test_provider_cannot_select_a_request_outside_owner_inbox(tmp_path):
    store = make_store(tmp_path)
    world, owner, requester = build_world()
    create_request(store, world, owner, requester)
    provider = FixedProvider(OwnershipResponseDecision(
        action="accept", request_id="not-in-inbox",
    ))

    result = OwnershipResponseScheduler(store, provider).run_cycle(world, [owner, requester])

    assert result[0].status == "invalid_decision"
    assert world.objects["lamp"].owner_character_id == owner.character_id

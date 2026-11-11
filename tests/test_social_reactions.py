from app.domain.models import (
    BodyState,
    CharacterState,
    Location,
    Relationship,
    WorldObject,
    WorldState,
)
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.ownership_requests import OwnershipRequestEngine
from app.simulation.social_reactions import (
    SocialReaction,
    SocialReactionEngine,
)


class AsymmetricReactionProvider:
    def __init__(self):
        self.contexts = []

    def assess(self, context):
        self.contexts.append(context)
        if context.subject_id == "owner":
            return SocialReaction(
                familiarity_delta=0.02,
                trust_delta=0.01,
                affection_delta=0.0,
                respect_delta=0.03,
                note="I felt comfortable sharing the lamp.",
            )
        return SocialReaction(
            familiarity_delta=0.02,
            trust_delta=-0.02,
            affection_delta=-0.01,
            respect_delta=0.0,
            note="I felt disappointed by the refusal.",
        )


def build_case(tmp_path):
    store = SQLiteStore(tmp_path / "social-reactions.sqlite3")
    store.initialize()
    world = WorldState(
        world_id="reaction-world",
        name="Reaction world",
        locations={"room": Location(location_id="room", name="Room")},
        objects={
            "lamp": WorldObject(
                object_id="lamp", name="Lamp", location_id="room",
                owner_character_id="owner",
            )
        },
    )
    owner = CharacterState(
        character_id="owner", world_id=world.world_id, name="Alex",
        body=BodyState(location_id="room"),
        relationships={
            "requester": Relationship(
                target_character_id="requester", trust=0.4, affection=0.3
            )
        },
    )
    requester = CharacterState(
        character_id="requester", world_id=world.world_id, name="Mira",
        body=BodyState(location_id="room"),
        relationships={
            "owner": Relationship(
                target_character_id="owner", trust=0.6, affection=0.5
            )
        },
    )
    request = OwnershipRequestEngine().request_object(
        world, requester, owner, "lamp", store
    )
    return store, world, owner, requester, request


def test_each_participant_gets_independent_relationship_reaction(tmp_path):
    store, world, owner, requester, request = build_case(tmp_path)
    provider = AsymmetricReactionProvider()
    reactions = SocialReactionEngine(provider)

    OwnershipRequestEngine().respond_to_request(
        world, owner, requester, request.request_id, "decline", store,
        reaction_engine=reactions,
    )

    assert owner.relationships["requester"].trust == 0.41
    assert owner.relationships["requester"].respect == 0.03
    assert requester.relationships["owner"].trust == 0.58
    assert requester.relationships["owner"].affection == 0.49
    assert len(provider.contexts) == 2
    assert {item.subject_id for item in provider.contexts} == {"owner", "requester"}
    assert provider.contexts[0].subject_id != provider.contexts[0].target_id
    assert len(store.list_memories(owner.character_id)) == 3
    assert len(store.list_memories(requester.character_id)) == 3
    assert len([
        event for event in store.list_events(world.world_id)
        if event.event_type.value == "social.relationship_updated"
    ]) == 2
    restored_owner = store.load_character(owner.character_id)
    restored_requester = store.load_character(requester.character_id)
    assert restored_owner.relationships["requester"].trust == 0.41
    assert restored_requester.relationships["owner"].trust == 0.58


def test_social_reaction_is_optional_and_has_no_automatic_default(tmp_path):
    store, world, owner, requester, request = build_case(tmp_path)

    OwnershipRequestEngine().respond_to_request(
        world, owner, requester, request.request_id, "accept", store
    )

    assert owner.relationships == {}
    assert requester.relationships == {}
    assert len(store.list_memories(owner.character_id)) == 2
    assert len(store.list_memories(requester.character_id)) == 2


def test_invalid_reaction_rolls_back_request_and_world_state(tmp_path):
    store, world, owner, requester, request = build_case(tmp_path)

    class InvalidProvider:
        def assess(self, context):
            return SocialReaction(trust_delta=0.1)

    engine = SocialReactionEngine(InvalidProvider())
    # An out-of-range update must fail before the persistence transaction.
    owner.relationships["requester"].trust = 0.98
    requester.relationships["owner"].trust = 0.5

    class ExcessiveProvider:
        def assess(self, context):
            return SocialReaction(trust_delta=0.1)

    with __import__("pytest").raises(ValueError, match="outside"):
        OwnershipRequestEngine().respond_to_request(
            world, owner, requester, request.request_id, "accept", store,
            reaction_engine=SocialReactionEngine(ExcessiveProvider()),
        )

    assert world.objects["lamp"].owner_character_id == owner.character_id
    assert store.load_ownership_request(request.request_id).status.value == "pending"

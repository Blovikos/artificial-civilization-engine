from datetime import datetime, timezone

import pytest

from app.domain.models import BodyState, CharacterState, MemoryEntry, MemorySource, Relationship, SocialMotivation
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.social_opportunities import (
    SocialOpportunityDecision, SocialOpportunityEngine, SocialOpportunityError,
)


class Provider:
    def __init__(self, decision):
        self.decision = decision
        self.request = None

    def discover(self, request):
        self.request = request
        return self.decision


def make_actor():
    return CharacterState(
        character_id="alice", world_id="world", name="Alice",
        body=BodyState(location_id="home"),
        known_location_ids=["home", "park", "cafe"],
        known_exits={"home": ["park"], "park": ["home", "cafe"]},
        relationships={"bob": Relationship(target_character_id="bob")},
        social_motivations=[SocialMotivation(
            motivation_id="mot-1", kind="reconnect", target_character_id="bob",
            description="See Bob again",
        )],
    )


def test_discovery_receives_only_actor_knowledge_and_accepts_reachable_place(tmp_path):
    store = SQLiteStore(tmp_path / "opportunities.sqlite3")
    store.initialize()
    actor = make_actor()
    provider = Provider(SocialOpportunityDecision(
        action="visit", target_location_id="cafe",
        target_character_id="bob", motivation_id="mot-1",
    ))
    result = SocialOpportunityEngine(store, provider).discover(actor)

    assert result.target_location_id == "cafe"
    assert provider.request.actor_id == "alice"
    assert [item.character_id for item in provider.request.known_acquaintances] == ["bob"]
    assert provider.request.known_location_ids == ["cafe", "home", "park"]
    assert not hasattr(provider.request, "world_population")


def test_discovery_rejects_unknown_or_unreachable_location(tmp_path):
    store = SQLiteStore(tmp_path / "opportunities.sqlite3")
    store.initialize()
    provider = Provider(SocialOpportunityDecision(action="visit", target_location_id="secret"))
    with pytest.raises(SocialOpportunityError, match="known map"):
        SocialOpportunityEngine(store, provider).discover(make_actor())


def test_discovery_rejects_unknown_person_and_wrong_motivation_target(tmp_path):
    store = SQLiteStore(tmp_path / "opportunities.sqlite3")
    store.initialize()
    provider = Provider(SocialOpportunityDecision(
        action="visit", target_location_id="park", target_character_id="stranger"
    ))
    with pytest.raises(SocialOpportunityError, match="not known"):
        SocialOpportunityEngine(store, provider).discover(make_actor())

    provider.decision = SocialOpportunityDecision(
        action="visit", target_location_id="park", target_character_id=None,
        motivation_id="mot-1",
    )
    with pytest.raises(SocialOpportunityError, match="does not match"):
        SocialOpportunityEngine(store, provider).discover(make_actor())


def test_no_action_is_valid_and_does_not_mutate_actor(tmp_path):
    store = SQLiteStore(tmp_path / "opportunities.sqlite3")
    store.initialize()
    actor = make_actor()
    before = actor.model_dump()
    provider = Provider(SocialOpportunityDecision(action="no_action"))
    result = SocialOpportunityEngine(store, provider).discover(actor)
    assert result.action == "no_action"
    assert actor.model_dump() == before


def test_known_acquaintances_can_be_grounded_in_personal_memories(tmp_path):
    store = SQLiteStore(tmp_path / "opportunities.sqlite3")
    store.initialize()
    actor = make_actor()
    actor.relationships = {}
    store.record_memory(MemoryEntry(
        character_id="alice", source=MemorySource.REPORTED,
        content="Charlie was mentioned", source_character_id="charlie",
        occurred_at=datetime(2030, 1, 1, tzinfo=timezone.utc),
    ))
    provider = Provider(SocialOpportunityDecision(
        action="visit", target_location_id="park", target_character_id="charlie"
    ))
    SocialOpportunityEngine(store, provider).discover(actor)
    assert [item.character_id for item in provider.request.known_acquaintances] == ["charlie"]

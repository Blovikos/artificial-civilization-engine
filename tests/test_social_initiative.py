from datetime import datetime, timezone

import pytest

from app.domain.models import (
    BodyState, CharacterState, EventType, SocialMotivation,
)
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.dialogue import (
    DialogueDecision, DialogueEngine, DialogueError,
)


class MotivationAwareProvider:
    def __init__(self, decision):
        self.decision = decision
        self.requests = []

    def generate(self, request):
        self.requests.append(request)
        return self.decision


def setup(tmp_path, decision):
    store = SQLiteStore(tmp_path / "social-initiative.sqlite3")
    store.initialize()
    alice = CharacterState(
        character_id="alice", world_id="world", name="Alice",
        body=BodyState(location_id="room"),
        social_motivations=[
            SocialMotivation(
                motivation_id="reconnect-bob",
                kind="reconnect",
                target_character_id="bob",
                description="Restore contact with Bob",
                reason="I miss our conversations.",
                intensity=0.8,
            )
        ],
    )
    bob = CharacterState(
        character_id="bob", world_id="world", name="Bob",
        body=BodyState(location_id="room"),
    )
    provider = MotivationAwareProvider(decision)
    engine = DialogueEngine(store, provider)
    return store, alice, bob, provider, engine


def test_dialogue_provider_receives_active_motivations_and_can_ground_initiative(tmp_path):
    decision = DialogueDecision(
        action="initiate",
        recipient_character_id="bob",
        content="Hey, want to catch up?",
        motivation_id="reconnect-bob",
    )
    store, alice, bob, provider, engine = setup(tmp_path, decision)

    proposal = engine.propose(alice, [bob])

    assert proposal.motivation_id == "reconnect-bob"
    assert len(provider.requests) == 1
    assert provider.requests[0].active_social_motivations[0].kind == "reconnect"
    delivery = engine.execute(alice, [bob], proposal)

    assert delivery.message.content == "Hey, want to catch up?"
    interaction = next(
        event for event in store.list_events("world")
        if event.event_type == EventType.SOCIAL_INTERACTION_RECORDED
    )
    assert interaction.payload["source_motivation_id"] == "reconnect-bob"


def test_dialogue_rejects_motivation_for_another_recipient(tmp_path):
    decision = DialogueDecision(
        action="initiate",
        recipient_character_id="carol",
        content="Hello",
        motivation_id="reconnect-bob",
    )
    store, alice, bob, provider, engine = setup(tmp_path, decision)
    carol = CharacterState(
        character_id="carol", world_id="world", name="Carol",
        body=BodyState(location_id="room"),
    )

    with pytest.raises(DialogueError, match="does not match the motivation target"):
        engine.propose(alice, [bob, carol])


def test_dialogue_rejects_reference_to_inactive_or_unknown_motivation(tmp_path):
    decision = DialogueDecision(
        action="initiate",
        recipient_character_id="bob",
        content="Hello",
        motivation_id="unknown-id",
    )
    store, alice, bob, provider, engine = setup(tmp_path, decision)

    with pytest.raises(DialogueError, match="not active"):
        engine.propose(alice, [bob])


def test_dialogue_without_motivation_remains_available_for_spontaneous_initiative(tmp_path):
    decision = DialogueDecision(
        action="initiate",
        recipient_character_id="bob",
        content="Hey.",
    )
    store, alice, bob, provider, engine = setup(tmp_path, decision)

    proposal = engine.propose(alice, [bob])
    assert proposal.motivation_id is None
    delivery = engine.execute(alice, [bob], proposal)
    interaction = next(
        event for event in store.list_events("world")
        if event.event_type == EventType.SOCIAL_INTERACTION_RECORDED
    )
    assert interaction.payload["source_motivation_id"] is None
    assert delivery.message.sent_at.tzinfo is not None

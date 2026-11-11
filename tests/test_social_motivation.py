from datetime import datetime, timezone

import pytest

from app.domain.models import (
    BodyState, CharacterState, EventType, MemoryEntry, Relationship,
    SocialMotivationStatus,
)
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.social_motivation import (
    SocialMotivationAssessment, SocialMotivationEngine, SocialMotivationProposal,
)


def build_character():
    return CharacterState(
        character_id="alice",
        world_id="motivation-world",
        name="Alice",
        body=BodyState(location_id="room"),
        traits={"sociability": 0.7},
        relationships={
            "bob": Relationship(target_character_id="bob", familiarity=0.4, affection=0.6)
        },
    )


class SequenceProvider:
    def __init__(self, assessments):
        self.assessments = list(assessments)
        self.contexts = []

    def assess(self, context):
        self.contexts.append(context)
        return self.assessments.pop(0)


def test_social_motivation_creation_is_private_and_persisted_atomically(tmp_path):
    store = SQLiteStore(tmp_path / "social-motivation.sqlite3")
    store.initialize()
    character = build_character()
    provider = SequenceProvider([
        SocialMotivationAssessment(motivations=[
            SocialMotivationProposal(
                kind="reconnect",
                target_character_id="bob",
                description="Try to restore contact with Bob",
                reason="I miss how we used to talk.",
                intensity=0.8,
            ),
            SocialMotivationProposal(
                kind="seek_company",
                description="Spend more time with people",
                reason="I have felt isolated lately.",
                intensity=0.35,
            ),
        ])
    ])
    engine = SocialMotivationEngine(provider)
    memories = [
        MemoryEntry(
            character_id="alice",
            source="experienced",
            content="Bob and I used to talk often.",
        )
    ]
    at = datetime(2026, 11, 11, tzinfo=timezone.utc)

    result = engine.reconcile(character, memories=memories, occurred_at=at)

    assert character.social_motivations == []
    assert len(result.character.social_motivations) == 2
    assert len(result.events) == 2
    assert len(result.memories) == 2
    assert all(event.event_type == EventType.SOCIAL_MOTIVATION_CREATED for event in result.events)
    assert provider.contexts[0].character_id == "alice"
    assert provider.contexts[0].relationships[0].target_character_id == "bob"
    store.commit_social_motivation(result.character, result.memories, result.events)

    restored = store.load_character("alice")
    assert restored is not None
    assert len(restored.social_motivations) == 2
    assert restored.social_motivations[0].kind == "reconnect"
    assert restored.social_motivations[0].intensity == pytest.approx(0.8)
    assert len(store.list_memories("alice")) == 2
    assert len(store.list_events("motivation-world")) == 2


def test_social_motivation_updates_existing_identity_and_completes_independently(tmp_path):
    store = SQLiteStore(tmp_path / "social-motivation-lifecycle.sqlite3")
    store.initialize()
    character = build_character()
    first = SocialMotivationEngine(SequenceProvider([
        SocialMotivationAssessment(motivations=[
            SocialMotivationProposal(
                kind="reconcile", target_character_id="bob",
                description="Make peace with Bob", reason="I value this relationship.",
                intensity=0.5,
            ),
            SocialMotivationProposal(
                kind="meet_people", description="Meet new people", intensity=0.3,
            ),
        ])
    ])).reconcile(character, memories=[], occurred_at=datetime(2026, 11, 11, tzinfo=timezone.utc))
    store.commit_social_motivation(first.character, first.memories, first.events)
    original_ids = {item.kind: item.motivation_id for item in first.character.social_motivations}

    second_provider = SequenceProvider([
        SocialMotivationAssessment(
            motivations=[
                SocialMotivationProposal(
                    kind="reconcile", target_character_id="bob",
                    description="Ask Bob to talk", reason="I am ready to reach out.",
                    intensity=0.9,
                )
            ],
            completed_motivation_ids=[original_ids["meet_people"]],
        )
    ])
    second = SocialMotivationEngine(second_provider).reconcile(
        first.character, memories=first.memories,
        occurred_at=datetime(2026, 11, 12, tzinfo=timezone.utc),
    )
    assert len(second.character.social_motivations) == 2
    reconnect = next(item for item in second.character.social_motivations if item.kind == "reconcile")
    meet_people = next(item for item in second.character.social_motivations if item.kind == "meet_people")
    assert reconnect.motivation_id == original_ids["reconcile"]
    assert reconnect.intensity == pytest.approx(0.9)
    assert meet_people.status == SocialMotivationStatus.COMPLETED
    assert {event.event_type for event in second.events} == {
        EventType.SOCIAL_MOTIVATION_UPDATED,
        EventType.SOCIAL_MOTIVATION_COMPLETED,
    }
    store.commit_social_motivation(second.character, second.memories, second.events)
    restored = store.load_character("alice")
    assert restored is not None
    assert next(item for item in restored.social_motivations if item.kind == "meet_people").status == SocialMotivationStatus.COMPLETED


def test_social_motivation_rejects_unknown_terminal_id_without_mutating_character():
    character = build_character()
    provider = SequenceProvider([
        SocialMotivationAssessment(completed_motivation_ids=["not-active"])
    ])
    engine = SocialMotivationEngine(provider)

    with pytest.raises(ValueError, match="unknown active"):
        engine.reconcile(
            character,
            memories=[],
            occurred_at=datetime(2026, 11, 11, tzinfo=timezone.utc),
        )

    assert character.social_motivations == []


def test_social_motivation_rejects_duplicate_or_self_targeting_proposals():
    character = build_character()
    duplicate_provider = SequenceProvider([
        SocialMotivationAssessment(motivations=[
            SocialMotivationProposal(kind="seek_company", description="Find company"),
            SocialMotivationProposal(kind="seek_company", description="Find friends"),
        ])
    ])
    with pytest.raises(ValueError, match="unique kind/target"):
        SocialMotivationEngine(duplicate_provider).reconcile(
            character, memories=[], occurred_at=datetime(2026, 11, 11, tzinfo=timezone.utc)
        )

    self_target_provider = SequenceProvider([
        SocialMotivationAssessment(motivations=[
            SocialMotivationProposal(
                kind="befriend", target_character_id="alice",
                description="Befriend myself",
            )
        ])
    ])
    with pytest.raises(ValueError, match="cannot target its own"):
        SocialMotivationEngine(self_target_provider).reconcile(
            character, memories=[], occurred_at=datetime(2026, 11, 11, tzinfo=timezone.utc)
        )

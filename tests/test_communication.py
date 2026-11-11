import pytest

from app.domain.models import BodyState, CharacterState, MemorySource
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.communication import CommunicationEngine, CommunicationError


def character(identifier, location="room", world="world-1"):
    return CharacterState(
        character_id=identifier,
        world_id=world,
        name=identifier.title(),
        body=BodyState(location_id=location),
    )


def test_message_is_delivered_as_reported_memory_and_persisted(tmp_path):
    store = SQLiteStore(tmp_path / "messages.sqlite3")
    store.initialize()
    sender = character("alice")
    recipient = character("bob")

    delivery = CommunicationEngine(store).send(
        sender, recipient, "The bridge is closed.", message_id="msg-1"
    )

    assert delivery.message.sender_character_id == "alice"
    assert delivery.message.recipient_character_id == "bob"
    assert delivery.message.location_id == "room"
    assert delivery.recipient_memory.source == MemorySource.REPORTED
    assert delivery.recipient_memory.source_character_id == "alice"
    assert delivery.recipient_memory.memory_id in recipient.memory_ids
    assert store.list_messages("bob")[0] == delivery.message
    assert store.list_memories("bob")[0] == delivery.recipient_memory
    assert store.load_character("bob").memory_ids == recipient.memory_ids


def test_message_cannot_cross_locations_or_worlds(tmp_path):
    store = SQLiteStore(tmp_path / "messages.sqlite3")
    store.initialize()
    engine = CommunicationEngine(store)

    with pytest.raises(CommunicationError, match="same location"):
        engine.send(character("alice"), character("bob", "garden"), "Hello")

    with pytest.raises(CommunicationError, match="different worlds"):
        engine.send(character("alice"), character("bob", world="world-2"), "Hello")


def test_message_rejects_empty_content_and_self_delivery(tmp_path):
    store = SQLiteStore(tmp_path / "messages.sqlite3")
    store.initialize()
    engine = CommunicationEngine(store)

    with pytest.raises(CommunicationError, match="empty"):
        engine.send(character("alice"), character("bob"), "   ")

    with pytest.raises(CommunicationError, match="itself"):
        engine.send(character("alice"), character("alice"), "Hello")


def test_duplicate_message_id_rolls_back_recipient_memory(tmp_path):
    store = SQLiteStore(tmp_path / "messages.sqlite3")
    store.initialize()
    engine = CommunicationEngine(store)
    alice, bob, charlie = character("alice"), character("bob"), character("charlie")

    engine.send(alice, bob, "First", message_id="duplicate")
    before = list(charlie.memory_ids)
    with pytest.raises(Exception):
        engine.send(alice, charlie, "Second", message_id="duplicate")

    assert charlie.memory_ids == before
    assert store.load_character("charlie") is None


def test_conversation_turns_and_bounded_context(tmp_path):
    store = SQLiteStore(tmp_path / "chat.sqlite3")
    store.initialize()
    engine = CommunicationEngine(store)
    a, b = character("a"), character("b")
    engine.start_conversation([a, b], conversation_id="chat")
    engine.send_turn("chat", a, b, "one", message_id="m1")
    engine.send_turn("chat", b, a, "two", message_id="m2")
    engine.send_turn("chat", a, b, "three", message_id="m3")
    assert [m.turn_number for m in engine.get_context("chat", limit=3)] == [1, 2, 3]
    assert [m.message_id for m in engine.get_context("chat", limit=2)] == ["m2", "m3"]
    assert store.load_conversation("chat").turn_count == 3


def test_conversation_validates_participants_and_location(tmp_path):
    store = SQLiteStore(tmp_path / "chat.sqlite3")
    store.initialize()
    engine = CommunicationEngine(store)
    a, b, outsider = character("a"), character("b"), character("x")
    with pytest.raises(CommunicationError, match="same location"):
        engine.start_conversation([a, character("far", "garden")])
    engine.start_conversation([a, b], conversation_id="chat")
    with pytest.raises(CommunicationError, match="participate"):
        engine.send_turn("chat", a, outsider, "no")
    b.body.location_id = "garden"
    with pytest.raises(CommunicationError, match="remain at its location"):
        engine.send_turn("chat", a, b, "no")


def test_direct_message_updates_directional_interaction_history_atomically(tmp_path):
    from datetime import datetime, timezone
    from app.domain.models import EventType

    store = SQLiteStore(tmp_path / "relationship-continuity.sqlite3")
    store.initialize()
    sender, recipient = character("alice"), character("bob")
    timestamp = datetime(2030, 1, 2, tzinfo=timezone.utc)

    CommunicationEngine(store).send(
        sender, recipient, "Hello", message_id="continuity-1",
        occurred_at=timestamp,
    )

    outgoing = sender.relationships["bob"]
    incoming = recipient.relationships["alice"]
    assert outgoing.first_interaction_at == timestamp
    assert outgoing.last_interaction_at == timestamp
    assert outgoing.initiated_interaction_count == 1
    assert outgoing.received_interaction_count == 0
    assert incoming.first_interaction_at == timestamp
    assert incoming.last_interaction_at == timestamp
    assert incoming.initiated_interaction_count == 0
    assert incoming.received_interaction_count == 1

    assert store.load_character("alice").relationships["bob"] == outgoing
    assert store.load_character("bob").relationships["alice"] == incoming
    events = store.list_events("world-1")
    assert len(events) == 1
    assert events[0].event_type == EventType.SOCIAL_INTERACTION_RECORDED
    assert events[0].payload["message_id"] == "continuity-1"


def test_repeated_messages_accumulate_counts_without_changing_social_scores(tmp_path):
    store = SQLiteStore(tmp_path / "relationship-counts.sqlite3")
    store.initialize()
    sender, recipient = character("alice"), character("bob")
    engine = CommunicationEngine(store)

    engine.send(sender, recipient, "First", message_id="count-1")
    engine.send(recipient, sender, "Reply", message_id="count-2")
    engine.send(sender, recipient, "Again", message_id="count-3")

    a_to_b = sender.relationships["bob"]
    b_to_a = recipient.relationships["alice"]
    assert a_to_b.initiated_interaction_count == 2
    assert a_to_b.received_interaction_count == 1
    assert b_to_a.initiated_interaction_count == 1
    assert b_to_a.received_interaction_count == 2
    assert a_to_b.familiarity == 0.0
    assert a_to_b.trust == 0.0
    assert b_to_a.familiarity == 0.0
    assert b_to_a.trust == 0.0


def test_duplicate_message_rolls_back_both_relationship_snapshots_and_event(tmp_path):
    store = SQLiteStore(tmp_path / "relationship-rollback.sqlite3")
    store.initialize()
    engine = CommunicationEngine(store)
    sender, recipient = character("alice"), character("bob")
    engine.send(sender, recipient, "First", message_id="same-id")
    before_sender = sender.model_copy(deep=True)
    before_recipient = recipient.model_copy(deep=True)

    with pytest.raises(Exception):
        engine.send(sender, recipient, "Duplicate", message_id="same-id")

    assert sender.relationships == before_sender.relationships
    assert recipient.relationships == before_recipient.relationships
    assert len(store.list_events("world-1")) == 1


def test_direct_message_can_trigger_independent_private_social_reactions(tmp_path):
    from app.domain.models import Relationship, EventType
    from app.simulation.social_reactions import SocialReaction, SocialReactionEngine

    class Provider:
        def __init__(self):
            self.contexts = []

        def assess(self, context):
            self.contexts.append(context)
            if context.subject_id == "alice":
                return SocialReaction(trust_delta=0.03, affection_delta=0.02, note="I felt heard.")
            return SocialReaction(trust_delta=-0.04, affection_delta=-0.01, note="I felt uncomfortable.")

    store = SQLiteStore(tmp_path / "message-reactions.sqlite3")
    store.initialize()
    alice, bob = character("alice"), character("bob")
    alice.relationships["bob"] = Relationship(target_character_id="bob", trust=0.5)
    bob.relationships["alice"] = Relationship(target_character_id="alice", trust=0.5, affection=0.5)
    provider = Provider()
    engine = CommunicationEngine(store, SocialReactionEngine(provider))

    engine.send(alice, bob, "I can help you tomorrow.", message_id="react-1")

    assert alice.relationships["bob"].trust == pytest.approx(0.53)
    assert bob.relationships["alice"].trust == pytest.approx(0.46)
    assert alice.relationships["bob"].affection == pytest.approx(0.02)
    assert bob.relationships["alice"].affection == pytest.approx(0.49)
    assert len(provider.contexts) == 2
    assert {c.subject_id for c in provider.contexts} == {"alice", "bob"}
    assert all(c.interaction_kind == "direct_message" for c in provider.contexts)
    assert all(c.interaction_content == "I can help you tomorrow." for c in provider.contexts)
    assert len(store.list_memories("alice")) == 1
    assert len(store.list_memories("bob")) == 2
    assert len([e for e in store.list_events("world-1") if e.event_type == EventType.RELATIONSHIP_UPDATED]) == 2
    assert store.load_character("alice").relationships["bob"].trust == pytest.approx(0.53)
    assert store.load_character("bob").relationships["alice"].trust == pytest.approx(0.46)


def test_invalid_direct_message_reaction_aborts_delivery_atomically(tmp_path):
    from app.domain.models import Relationship
    from app.simulation.social_reactions import SocialReaction, SocialReactionEngine

    class ExcessiveProvider:
        def assess(self, context):
            return SocialReaction(trust_delta=0.1)

    store = SQLiteStore(tmp_path / "message-reaction-rollback.sqlite3")
    store.initialize()
    alice, bob = character("alice"), character("bob")
    alice.relationships["bob"] = Relationship(target_character_id="bob", trust=0.98)
    engine = CommunicationEngine(store, SocialReactionEngine(ExcessiveProvider()))

    with pytest.raises(ValueError, match="outside"):
        engine.send(alice, bob, "Hello", message_id="reject-reaction")

    assert store.list_messages("bob") == []
    assert store.list_events("world-1") == []
    assert store.load_character("alice") is None
    assert store.load_character("bob") is None
    assert alice.relationships["bob"].trust == pytest.approx(0.98)
    assert bob.relationships == {}

def test_direct_message_creates_conflict_from_one_participant_perspective(tmp_path):
    from app.domain.models import EventType
    from app.simulation.social_conflicts import ConflictAssessment, SocialConflictEngine

    class Provider:
        def __init__(self):
            self.subjects = []

        def assess(self, context):
            self.subjects.append(context.subject_id)
            if context.subject_id == "alice":
                return ConflictAssessment(
                    perceives_conflict=True, perceived_severity=0.7,
                    stance="I felt disrespected.", private_note="That came across as dismissive.",
                )
            return ConflictAssessment(
                perceives_conflict=False, perceived_severity=0.0,
                stance="I thought this was an ordinary disagreement.",
            )

    store = SQLiteStore(tmp_path / "social-conflict.sqlite3")
    store.initialize()
    alice, bob = character("alice"), character("bob")
    provider = Provider()
    engine = CommunicationEngine(store, conflict_engine=SocialConflictEngine(provider))

    engine.send(alice, bob, "I disagree with your decision.", message_id="conflict-1")

    conflicts = store.list_social_conflicts("world-1")
    assert len(conflicts) == 1
    conflict = conflicts[0]
    assert set(conflict.participant_ids) == {"alice", "bob"}
    assert conflict.perspectives["alice"].perceives_conflict is True
    assert conflict.perspectives["alice"].perceived_severity == pytest.approx(0.7)
    assert conflict.perspectives["bob"].perceives_conflict is False
    assert conflict.perspectives["bob"].perceived_severity == 0.0
    assert store.load_social_conflict(conflict.conflict_id) == conflict
    assert provider.subjects == ["alice", "bob"]
    assert len(store.list_memories("alice")) == 1
    assert len(store.list_memories("bob")) == 1
    assert len(alice.memory_ids) == 1
    assert bob.memory_ids == [store.list_memories("bob")[0].memory_id]
    conflict_events = [e for e in store.list_events("world-1") if e.event_type == EventType.SOCIAL_CONFLICT_IDENTIFIED]
    assert len(conflict_events) == 1
    assert conflict_events[0].payload["perceiving_participant_ids"] == ["alice"]


def test_direct_message_without_perceived_conflict_creates_no_episode(tmp_path):
    from app.simulation.social_conflicts import ConflictAssessment, SocialConflictEngine

    class NoConflictProvider:
        def assess(self, context):
            return ConflictAssessment(perceives_conflict=False)

    store = SQLiteStore(tmp_path / "no-social-conflict.sqlite3")
    store.initialize()
    alice, bob = character("alice"), character("bob")
    engine = CommunicationEngine(store, conflict_engine=SocialConflictEngine(NoConflictProvider()))

    engine.send(alice, bob, "Sure, let us do it another way.", message_id="no-conflict-1")

    assert store.list_social_conflicts("world-1") == []
    assert len(store.list_messages("bob")) == 1


def test_invalid_conflict_assessment_aborts_message_atomically(tmp_path):
    from app.simulation.social_conflicts import ConflictAssessment, SocialConflictEngine

    class InvalidProvider:
        def assess(self, context):
            return ConflictAssessment(perceives_conflict=False, perceived_severity=0.8)

    store = SQLiteStore(tmp_path / "invalid-social-conflict.sqlite3")
    store.initialize()
    alice, bob = character("alice"), character("bob")
    engine = CommunicationEngine(store, conflict_engine=SocialConflictEngine(InvalidProvider()))

    with pytest.raises(ValueError, match="zero severity"):
        engine.send(alice, bob, "Hello", message_id="invalid-conflict-1")

    assert store.list_messages("bob") == []
    assert store.list_events("world-1") == []
    assert store.list_social_conflicts("world-1") == []
    assert store.load_character("alice") is None
    assert store.load_character("bob") is None

def test_active_conflict_evolves_asymmetrically_and_can_be_resolved(tmp_path):
    from app.domain.models import EventType, SocialConflictStatus
    from app.simulation.social_conflicts import ConflictAssessment, SocialConflictEngine
    from app.simulation.conflict_dynamics import ConflictDynamicsDecision, ConflictDynamicsEngine

    class IdentificationProvider:
        def assess(self, context):
            if context.subject_id == "alice":
                return ConflictAssessment(perceives_conflict=True, perceived_severity=0.7, stance="I felt dismissed.")
            return ConflictAssessment(perceives_conflict=False)

    class DynamicsProvider:
        def assess(self, context):
            subject_id = context.interaction.subject_id
            if context.interaction.interaction_content == "Let's talk this through.":
                if subject_id == "alice":
                    return ConflictDynamicsDecision(tension_delta=0.2, private_note="It still bothers me.")
                return ConflictDynamicsDecision(recognizes_conflict=True, tension_delta=0.1, private_note="I see why it upset her.")
            return ConflictDynamicsDecision(resolution_action="resolve", private_note="I am ready to move on.")

    store = SQLiteStore(tmp_path / "conflict-dynamics.sqlite3")
    store.initialize()
    alice, bob = character("alice"), character("bob")
    engine = CommunicationEngine(
        store,
        conflict_engine=SocialConflictEngine(IdentificationProvider()),
        conflict_dynamics_engine=ConflictDynamicsEngine(DynamicsProvider()),
    )

    engine.send(alice, bob, "I disagree with your decision.", message_id="dynamics-1")
    conflict = store.list_social_conflicts("world-1")[0]
    conflict_id = conflict.conflict_id
    assert conflict.perspectives["alice"].tension == pytest.approx(0.7)
    assert conflict.perspectives["bob"].perceives_conflict is False

    engine.send(alice, bob, "Let's talk this through.", message_id="dynamics-2")
    conflict = store.load_social_conflict(conflict_id)
    assert conflict.status == SocialConflictStatus.ACTIVE
    assert conflict.perspectives["alice"].tension == pytest.approx(0.9)
    assert conflict.perspectives["bob"].perceives_conflict is True
    assert conflict.perspectives["bob"].tension == pytest.approx(0.1)

    engine.send(bob, alice, "I think we can put this behind us.", message_id="dynamics-3")
    conflict = store.load_social_conflict(conflict_id)
    assert conflict.status == SocialConflictStatus.RESOLVED
    assert conflict.perspectives["alice"].tension == 0.0
    assert conflict.perspectives["bob"].tension == 0.0
    assert conflict.resolved_at is not None
    events = store.list_events("world-1")
    assert sum(e.event_type == EventType.SOCIAL_CONFLICT_IDENTIFIED for e in events) == 1
    assert sum(e.event_type == EventType.SOCIAL_CONFLICT_UPDATED for e in events) == 1
    assert sum(e.event_type == EventType.SOCIAL_CONFLICT_RESOLVED for e in events) == 1
    assert len(store.list_social_conflicts("world-1", status="active")) == 0
    assert len(store.list_social_conflicts("world-1", status="resolved")) == 1
    assert any("It still bothers me." == m.content for m in store.list_memories("alice"))
    assert any("I see why it upset her." == m.content for m in store.list_memories("bob"))
    assert any("I am ready to move on." == m.content for m in store.list_memories("alice"))
    assert any("I am ready to move on." == m.content for m in store.list_memories("bob"))


def test_conflict_dynamics_failure_rolls_back_message_and_conflict(tmp_path):
    from app.simulation.social_conflicts import ConflictAssessment, SocialConflictEngine
    from app.simulation.conflict_dynamics import ConflictDynamicsEngine

    class IdentificationProvider:
        def assess(self, context):
            return ConflictAssessment(perceives_conflict=True, perceived_severity=0.5)

    class InvalidDynamicsProvider:
        def assess(self, context):
            return {"tension_delta": 2.0}

    store = SQLiteStore(tmp_path / "conflict-dynamics-rollback.sqlite3")
    store.initialize()
    alice, bob = character("alice"), character("bob")
    first_engine = CommunicationEngine(store, conflict_engine=SocialConflictEngine(IdentificationProvider()))
    first_engine.send(alice, bob, "That was unfair.", message_id="rollback-conflict-1")
    before = store.list_social_conflicts("world-1")[0]
    alice_before = alice.model_copy(deep=True)
    bob_before = bob.model_copy(deep=True)
    engine = CommunicationEngine(store, conflict_dynamics_engine=ConflictDynamicsEngine(InvalidDynamicsProvider()))

    with pytest.raises(Exception):
        engine.send(alice, bob, "Let's discuss it.", message_id="rollback-conflict-2")

    assert store.list_messages("bob")[-1].message_id == "rollback-conflict-1"
    assert store.load_social_conflict(before.conflict_id) == before
    assert alice.relationships == alice_before.relationships
    assert bob.relationships == bob_before.relationships
    assert alice.memory_ids == alice_before.memory_ids
    assert bob.memory_ids == bob_before.memory_ids
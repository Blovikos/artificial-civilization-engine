import pytest

from app.domain.models import BodyState, CharacterState, MemoryEntry, MemorySource
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.communication import CommunicationEngine
from app.simulation.dialogue import (
    DialogueDecision,
    DialogueEngine,
    DialogueError,
)


def character(identifier, location="room", world="world-1"):
    return CharacterState(
        character_id=identifier,
        world_id=world,
        name=identifier.title(),
        body=BodyState(location_id=location),
    )


class FixedProvider:
    def __init__(self, decision):
        self.decision = decision
        self.requests = []

    def generate(self, request):
        self.requests.append(request)
        return self.decision


def test_dialogue_can_initiate_and_deliver_a_conversation(tmp_path):
    store = SQLiteStore(tmp_path / "dialogue.sqlite3")
    store.initialize()
    alice, bob = character("alice"), character("bob")
    provider = FixedProvider(DialogueDecision(
        action="initiate",
        recipient_character_id="bob",
        content="Hi, do you have a moment?",
        rationale="Alice wants to speak with Bob.",
    ))
    engine = DialogueEngine(store, provider)

    decision = engine.propose(alice, [bob])
    delivery = engine.execute(alice, [bob], decision)

    assert delivery is not None
    assert delivery.message.content == "Hi, do you have a moment?"
    assert delivery.message.turn_number == 1
    assert delivery.message.conversation_id is not None
    assert store.load_conversation(delivery.message.conversation_id).turn_count == 1
    assert store.list_memories("bob")[0].source == MemorySource.REPORTED


def test_reply_receives_bounded_recent_context_and_actor_memories(tmp_path):
    store = SQLiteStore(tmp_path / "dialogue.sqlite3")
    store.initialize()
    alice, bob = character("alice"), character("bob")
    communication = CommunicationEngine(store)
    session = communication.start_conversation([alice, bob], conversation_id="chat")
    communication.send_turn("chat", alice, bob, "first", message_id="m1")
    communication.send_turn("chat", bob, alice, "second", message_id="m2")
    communication.send_turn("chat", alice, bob, "third", message_id="m3")

    own_memory = MemoryEntry(
        character_id="alice",
        source=MemorySource.EXPERIENCED,
        content="Alice remembers meeting Bob yesterday.",
    )
    store.save_memory(own_memory)
    provider = FixedProvider(DialogueDecision(
        action="reply",
        recipient_character_id="bob",
        content="I remember that too.",
    ))
    engine = DialogueEngine(store, provider, memory_limit=5, message_limit=2)

    decision = engine.propose(alice, [bob], conversation_id=session.conversation_id)
    request = provider.requests[0]

    assert [message.message_id for message in request.recent_messages] == ["m2", "m3"]
    assert own_memory.memory_id in {memory.memory_id for memory in request.recent_memories}
    assert request.actor_id == "alice"
    delivery = engine.execute(alice, [bob], decision, conversation_id="chat")
    assert delivery.message.turn_number == 4


def test_dialogue_rejects_unavailable_recipient_and_cross_location_candidate(tmp_path):
    store = SQLiteStore(tmp_path / "dialogue.sqlite3")
    store.initialize()
    alice, bob, outsider = character("alice"), character("bob"), character("outsider")
    provider = FixedProvider(DialogueDecision(
        action="initiate",
        recipient_character_id="outsider",
        content="Hello",
    ))
    engine = DialogueEngine(store, provider)

    with pytest.raises(DialogueError, match="available dialogue candidate"):
        engine.propose(alice, [bob])

    with pytest.raises(DialogueError, match="actor's location"):
        engine.propose(alice, [character("far", "garden")])


def test_no_action_does_not_create_a_message_or_session(tmp_path):
    store = SQLiteStore(tmp_path / "dialogue.sqlite3")
    store.initialize()
    alice, bob = character("alice"), character("bob")
    provider = FixedProvider(DialogueDecision(action="no_action", rationale="No reason to speak."))
    engine = DialogueEngine(store, provider)

    decision = engine.propose(alice, [bob])
    assert engine.execute(alice, [bob], decision) is None
    assert store.list_messages("alice") == []

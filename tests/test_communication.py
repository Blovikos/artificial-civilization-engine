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

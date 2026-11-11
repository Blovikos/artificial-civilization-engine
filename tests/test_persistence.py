from app.domain.models import (
    EventType,
    MemoryEntry,
    MemorySource,
    WorldEvent,
    WorldState,
)
from app.persistence.sqlite_store import SQLiteStore


def test_world_snapshot_survives_store_recreation(tmp_path):
    database = tmp_path / "ace-test.sqlite3"
    store = SQLiteStore(database)
    store.initialize()

    world = WorldState(name="Persistent test world")
    store.save_world(world)

    restored = SQLiteStore(database).load_world(world.world_id)

    assert restored is not None
    assert restored.world_id == world.world_id
    assert restored.name == world.name
    assert restored.simulation_time == world.simulation_time


def test_events_are_append_only_and_scoped_to_world(tmp_path):
    store = SQLiteStore(tmp_path / "events.sqlite3")
    store.initialize()

    event = WorldEvent(
        world_id="world-a",
        event_type=EventType.CHARACTER_CREATED,
        payload={"name": "Mira"},
    )
    store.append_event(event)

    events = store.list_events("world-a")
    assert len(events) == 1
    assert events[0].event_id == event.event_id
    assert store.list_events("world-b") == []


def test_personal_memory_is_separate_and_keeps_source(tmp_path):
    store = SQLiteStore(tmp_path / "memory.sqlite3")
    store.initialize()

    memory = MemoryEntry(
        character_id="character-a",
        source=MemorySource.REPORTED,
        source_character_id="character-b",
        content="The bridge is closed.",
    )
    store.save_memory(memory)

    restored = store.list_memories("character-a")
    assert len(restored) == 1
    assert restored[0].source == MemorySource.REPORTED
    assert restored[0].source_character_id == "character-b"
    assert store.list_memories("character-b") == []

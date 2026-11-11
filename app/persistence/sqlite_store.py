"""Small SQLite persistence adapter for the first ACE prototype."""
import json
import sqlite3
from pathlib import Path
from typing import Any

from app.domain.models import CharacterState, MemoryEntry, WorldEvent, WorldState


class SQLiteStore:
    """Persists authoritative world snapshots and append-only event records."""

    def __init__(self, database_path: str | Path):
        self.database_path = str(database_path)

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path)
        connection.row_factory = sqlite3.Row
        return connection

    def initialize(self) -> None:
        with self._connect() as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS world_snapshots (
                    world_id TEXT PRIMARY KEY,
                    schema_version INTEGER NOT NULL,
                    saved_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    state_json TEXT NOT NULL
                )
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS world_events (
                    event_id TEXT PRIMARY KEY,
                    world_id TEXT NOT NULL,
                    occurred_at TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    event_json TEXT NOT NULL
                )
            """)
            connection.execute("""
                CREATE INDEX IF NOT EXISTS idx_world_events_world_time
                ON world_events(world_id, occurred_at)
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS character_snapshots (
                    character_id TEXT PRIMARY KEY,
                    world_id TEXT NOT NULL,
                    saved_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    state_json TEXT NOT NULL
                )
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS character_memories (
                    memory_id TEXT PRIMARY KEY,
                    character_id TEXT NOT NULL,
                    occurred_at TEXT NOT NULL,
                    memory_json TEXT NOT NULL
                )
            """)
            connection.execute("""
                CREATE INDEX IF NOT EXISTS idx_memories_character_time
                ON character_memories(character_id, occurred_at)
            """)

    def save_world(self, world: WorldState) -> None:
        payload = world.model_dump_json()
        with self._connect() as connection:
            connection.execute("""
                INSERT INTO world_snapshots(world_id, schema_version, state_json)
                VALUES (?, ?, ?)
                ON CONFLICT(world_id) DO UPDATE SET
                    schema_version = excluded.schema_version,
                    saved_at = CURRENT_TIMESTAMP,
                    state_json = excluded.state_json
            """, (world.world_id, world.schema_version, payload))

    def load_world(self, world_id: str) -> WorldState | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT state_json FROM world_snapshots WHERE world_id = ?",
                (world_id,),
            ).fetchone()
        if row is None:
            return None
        return WorldState.model_validate_json(row["state_json"])

    def save_character(self, character: CharacterState) -> None:
        with self._connect() as connection:
            connection.execute("""
                INSERT INTO character_snapshots(character_id, world_id, state_json)
                VALUES (?, ?, ?)
                ON CONFLICT(character_id) DO UPDATE SET
                    world_id = excluded.world_id,
                    saved_at = CURRENT_TIMESTAMP,
                    state_json = excluded.state_json
            """, (
                character.character_id,
                character.world_id,
                character.model_dump_json(),
            ))

    def load_character(self, character_id: str) -> CharacterState | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT state_json FROM character_snapshots WHERE character_id = ?",
                (character_id,),
            ).fetchone()
        if row is None:
            return None
        return CharacterState.model_validate_json(row["state_json"])

    def append_event(self, event: WorldEvent) -> None:
        with self._connect() as connection:
            connection.execute("""
                INSERT INTO world_events(event_id, world_id, occurred_at, event_type, event_json)
                VALUES (?, ?, ?, ?, ?)
            """, (
                event.event_id,
                event.world_id,
                event.occurred_at.isoformat(),
                event.event_type.value,
                event.model_dump_json(),
            ))

    def list_events(self, world_id: str) -> list[WorldEvent]:
        with self._connect() as connection:
            rows = connection.execute("""
                SELECT event_json FROM world_events
                WHERE world_id = ?
                ORDER BY occurred_at, event_id
            """, (world_id,)).fetchall()
        return [WorldEvent.model_validate_json(row["event_json"]) for row in rows]

    def save_memory(self, memory: MemoryEntry) -> None:
        with self._connect() as connection:
            connection.execute("""
                INSERT INTO character_memories(memory_id, character_id, occurred_at, memory_json)
                VALUES (?, ?, ?, ?)
            """, (
                memory.memory_id,
                memory.character_id,
                memory.occurred_at.isoformat(),
                memory.model_dump_json(),
            ))

    def list_memories(self, character_id: str) -> list[MemoryEntry]:
        with self._connect() as connection:
            rows = connection.execute("""
                SELECT memory_json FROM character_memories
                WHERE character_id = ?
                ORDER BY occurred_at, memory_id
            """, (character_id,)).fetchall()
        return [MemoryEntry.model_validate_json(row["memory_json"]) for row in rows]

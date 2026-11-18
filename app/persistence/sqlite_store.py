"""Small SQLite persistence adapter for the first ACE prototype."""
import json
import sqlite3
from pathlib import Path

from app.domain.models import (
    ActionResult,
    CharacterState,
    EventType,
    ConversationSession,
    MemoryEntry,
    MemorySource,
    OwnershipRequest,
    SocialMessage,
    SocialConflict,
    WorldEvent,
    WorldState,
)


class DuplicateActionError(RuntimeError):
    """Raised when an action ID is committed more than once."""


class SQLiteStore:
    """Persists snapshots and append-only records with atomic step commits."""

    def __init__(self, database_path: str | Path):
        self.database_path = str(database_path)

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path)
        connection.row_factory = sqlite3.Row
        return connection

    def initialize(self) -> None:
        with self._connect() as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS production_payroll_attributions (
                    work_record_id TEXT PRIMARY KEY,
                    world_id TEXT NOT NULL,
                    organization_id TEXT NOT NULL,
                    order_id TEXT NOT NULL,
                    contribution_id TEXT NOT NULL UNIQUE,
                    paid_minor INTEGER NOT NULL CHECK(paid_minor>=0)
                )
            """)
            connection.execute("""
                CREATE INDEX IF NOT EXISTS idx_production_payroll_org
                ON production_payroll_attributions(organization_id,order_id)
            """)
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
            connection.execute("""
                CREATE TABLE IF NOT EXISTS social_messages (
                    message_id TEXT PRIMARY KEY,
                    world_id TEXT NOT NULL,
                    sender_character_id TEXT NOT NULL,
                    recipient_character_id TEXT NOT NULL,
                    sent_at TEXT NOT NULL,
                    message_json TEXT NOT NULL
                )
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS social_conflicts (
                    conflict_id TEXT PRIMARY KEY,
                    world_id TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    status TEXT NOT NULL,
                    conflict_json TEXT NOT NULL
                )
            """)
            connection.execute("""
                CREATE INDEX IF NOT EXISTS idx_social_conflicts_world_time
                ON social_conflicts(world_id, created_at)
            """)
            columns = {row["name"] for row in connection.execute("PRAGMA table_info(social_messages)")}
            if "conversation_id" not in columns:
                connection.execute("ALTER TABLE social_messages ADD COLUMN conversation_id TEXT")
            if "turn_number" not in columns:
                connection.execute("ALTER TABLE social_messages ADD COLUMN turn_number INTEGER")
            connection.execute("""
                CREATE TABLE IF NOT EXISTS conversation_sessions (
                    conversation_id TEXT PRIMARY KEY,
                    world_id TEXT NOT NULL,
                    last_activity_at TEXT NOT NULL,
                    session_json TEXT NOT NULL
                )
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS world_scheduler_state (
                    world_id TEXT PRIMARY KEY,
                    next_character_id TEXT
                )
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS social_scheduler_checks (
                    character_id TEXT PRIMARY KEY,
                    last_checked_at TEXT NOT NULL
                )
            """)
            connection.execute("""
                CREATE INDEX IF NOT EXISTS idx_social_messages_participants_time
                ON social_messages(world_id, sender_character_id, recipient_character_id, sent_at)
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS daily_activity_checks (
                    character_id TEXT PRIMARY KEY,
                    last_checked_at TEXT NOT NULL
                )
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS social_mobility_checks (
                    character_id TEXT PRIMARY KEY,
                    last_checked_at TEXT NOT NULL
                )
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS ownership_requests (
                    request_id TEXT PRIMARY KEY,
                    world_id TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    request_json TEXT NOT NULL
                )
            """)
            connection.execute("""
                CREATE INDEX IF NOT EXISTS idx_ownership_requests_world_status
                ON ownership_requests(world_id, status, created_at)
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS ownership_response_scheduler_checks (
                    character_id TEXT PRIMARY KEY,
                    last_checked_at TEXT NOT NULL
                )
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS action_results (
                    action_id TEXT PRIMARY KEY,
                    world_id TEXT NOT NULL,
                    character_id TEXT NOT NULL,
                    completed_at TEXT NOT NULL,
                    result_json TEXT NOT NULL
                )
            """)
            # Additive, versioned opt-in quiet-time ledger. Never migrate old
            # action results or rewrite historical snapshots.
            connection.execute("""
                CREATE TABLE IF NOT EXISTS core_world_intervals_v1 (
                    world_id TEXT NOT NULL,
                    interval_id TEXT NOT NULL,
                    request_fingerprint TEXT NOT NULL,
                    receipt_json TEXT NOT NULL,
                    PRIMARY KEY(world_id, interval_id)
                )
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS core_v3_day_evidence_enrollment_v1 (
                    world_id TEXT PRIMARY KEY,
                    contract_version TEXT NOT NULL,
                    start_utc TEXT NOT NULL
                )
            """)
            # Independent, durable enrollment obligation: deleting the mutable
            # enrollment row must not silently downgrade an already-enrolled
            # RC3 world into an unobserved legacy writer. No day data is made up.
            connection.execute("""
                CREATE TABLE IF NOT EXISTS core_v3_day_evidence_obligation_v1 (
                    world_id TEXT PRIMARY KEY,
                    contract_version TEXT NOT NULL,
                    start_utc TEXT NOT NULL
                )
            """)
            # Additive migration of pre-#206 RC3 databases only: copy explicit
            # EXISTING enrollment claims, never guess from a generic v3 flag
            # or backfill a missing day/body record.
            connection.execute("""
                INSERT OR IGNORE INTO core_v3_day_evidence_obligation_v1
                    (world_id,contract_version,start_utc)
                SELECT world_id,contract_version,start_utc
                FROM core_v3_day_evidence_enrollment_v1
            """)
            # Research v3 only: 0=opening and 1..30=real UTC day-end.
            # Append-only records are written by the SAME action/quiet SQLite
            # writer; historical worlds and snapshot schemas remain untouched.
            connection.execute("""
                CREATE TABLE IF NOT EXISTS core_v3_day_boundaries_v1 (
                    world_id TEXT NOT NULL,
                    day_index INTEGER NOT NULL CHECK(day_index BETWEEN 0 AND 30),
                    boundary_utc TEXT NOT NULL,
                    simulation_tick INTEGER NOT NULL,
                    world_sha256 TEXT NOT NULL,
                    population_sha256 TEXT NOT NULL,
                    previous_sha256 TEXT NOT NULL,
                    boundary_sha256 TEXT NOT NULL,
                    cause_kind TEXT NOT NULL,
                    cause_id TEXT NOT NULL,
                    event_ids_json TEXT NOT NULL,
                    domain_receipt_ids_json TEXT NOT NULL,
                    PRIMARY KEY(world_id,day_index)
                )
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS core_v3_day_bodies_v1 (
                    world_id TEXT NOT NULL,
                    day_index INTEGER NOT NULL CHECK(day_index BETWEEN 0 AND 30),
                    resident_id TEXT NOT NULL,
                    body_json TEXT NOT NULL,
                    body_sha256 TEXT NOT NULL,
                    PRIMARY KEY(world_id,day_index,resident_id)
                )
            """)
            for table in ("core_v3_day_boundaries_v1", "core_v3_day_bodies_v1"):
                for operation in ("UPDATE", "DELETE"):
                    connection.execute(f"""
                        CREATE TRIGGER IF NOT EXISTS
                        immutable_{table}_{operation.lower()}
                        BEFORE {operation} ON {table}
                        BEGIN SELECT RAISE(ABORT, 'v3 evidence is append-only'); END
                    """)
            # Additive event-time receipts: ordinary actions and zero-second
            # head drains retain provenance without altering old snapshots.
            connection.execute("""
                CREATE TABLE IF NOT EXISTS core_action_time_settlements_v1 (
                    action_id TEXT PRIMARY KEY,
                    world_id TEXT NOT NULL,
                    start_utc TEXT NOT NULL,
                    end_utc TEXT NOT NULL,
                    duration_seconds INTEGER NOT NULL CHECK(duration_seconds > 0),
                    domain_receipts_json TEXT NOT NULL
                )
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS core_world_due_drains_v1 (
                    world_id TEXT NOT NULL,
                    head_utc TEXT NOT NULL,
                    receipt_json TEXT NOT NULL,
                    PRIMARY KEY(world_id, head_utc)
                )
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS core_v3_economic_action_identities_v1 (
                    action_id TEXT PRIMARY KEY,
                    request_fingerprint TEXT NOT NULL
                )
            """)
            # Additive v1 ledger, compatible with pre-existing snapshot schemas.
            connection.execute("""
                CREATE TABLE IF NOT EXISTS timed_harvest_requests_v1 (
                    action_id TEXT PRIMARY KEY,
                    request_fingerprint TEXT NOT NULL
                )
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS timed_harvest_actions_v1 (
                    action_id TEXT PRIMARY KEY,
                    world_id TEXT NOT NULL,
                    character_id TEXT NOT NULL,
                    request_fingerprint TEXT NOT NULL,
                    duration_seconds INTEGER NOT NULL CHECK(duration_seconds > 0),
                    receipt_json TEXT NOT NULL
                )
            """)

    @staticmethod
    def _reject_direct_b_write(connection: sqlite3.Connection, world_id: str) -> None:
        # Once a B world is installed, standalone snapshot/event writes cannot
        # bypass the exclusive all-12 lifecycle transaction. Initial world
        # setup is still allowed before explicit installation.
        if connection.execute("""
            SELECT 1 FROM sqlite_master WHERE type='table'
            AND name='core_activity_schema_v1'
        """).fetchone() is not None and connection.execute(
            "SELECT 1 FROM core_activity_schema_v1 WHERE world_id=?",
            (world_id,),
        ).fetchone() is not None:
            raise ValueError("B lifecycle world requires atomic Core transaction.")

    @staticmethod
    def _reject_direct_snapshot_write(connection: sqlite3.Connection, world_id: str) -> None:
        """Public one-row writers cannot bypass either opt-in Core authority."""
        SQLiteStore._reject_direct_b_write(connection, world_id)
        for table in (
            "core_v3_day_evidence_enrollment_v1",
            "core_v3_day_evidence_obligation_v1",
            "core_v3_day_boundaries_v1",
        ):
            if connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                (table,),
            ).fetchone() is not None and connection.execute(
                f"SELECT 1 FROM {table} WHERE world_id=? LIMIT 1", (world_id,),
            ).fetchone() is not None:
                raise ValueError("RC3 enrolled world requires an atomic Core writer.")

    @staticmethod
    def _reject_direct_character_write(
        connection: sqlite3.Connection, character: CharacterState,
    ) -> None:
        SQLiteStore._reject_direct_snapshot_write(connection, character.world_id)
        original = connection.execute(
            "SELECT world_id FROM character_snapshots WHERE character_id=?",
            (character.character_id,),
        ).fetchone()
        if original is not None:
            SQLiteStore._reject_direct_snapshot_write(connection, original["world_id"])

    def save_world(self, world: WorldState) -> None:
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            self._reject_direct_snapshot_write(connection, world.world_id)
            self._upsert_world(connection, world)

    @staticmethod
    def _upsert_world(connection: sqlite3.Connection, world: WorldState) -> None:
        connection.execute("""
            INSERT INTO world_snapshots(world_id, schema_version, state_json)
            VALUES (?, ?, ?)
            ON CONFLICT(world_id) DO UPDATE SET
                schema_version = excluded.schema_version,
                saved_at = CURRENT_TIMESTAMP,
                state_json = excluded.state_json
        """, (world.world_id, world.schema_version, world.model_dump_json()))

    def load_world(self, world_id: str) -> WorldState | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT state_json FROM world_snapshots WHERE world_id = ?",
                (world_id,),
            ).fetchone()
        if row is None:
            return None
        return WorldState.model_validate_json(row["state_json"])

    def load_scheduler_cursor(self, world_id: str) -> str | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT next_character_id FROM world_scheduler_state WHERE world_id = ?",
                (world_id,),
            ).fetchone()
        return None if row is None else row["next_character_id"]

    def save_character(self, character: CharacterState) -> None:
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            self._reject_direct_character_write(connection, character)
            self._upsert_character(connection, character)

    @staticmethod
    def _upsert_character(
        connection: sqlite3.Connection, character: CharacterState
    ) -> None:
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
            connection.execute("BEGIN IMMEDIATE")
            self._reject_direct_snapshot_write(connection, event.world_id)
            self._insert_event(connection, event)

    @staticmethod
    def _insert_event(connection: sqlite3.Connection, event: WorldEvent) -> None:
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
            self._insert_memory(connection, memory)

    @staticmethod
    def _insert_memory(
        connection: sqlite3.Connection, memory: MemoryEntry
    ) -> None:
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

    def get_action_result(self, action_id: str) -> ActionResult | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT result_json FROM action_results WHERE action_id = ?",
                (action_id,),
            ).fetchone()
        if row is None:
            return None
        return ActionResult.model_validate_json(row["result_json"])

    def get_v3_economic_action_identity(self, action_id: str) -> str | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT request_fingerprint FROM core_v3_economic_action_identities_v1 "
                "WHERE action_id=?", (action_id,),
            ).fetchone()
            return row["request_fingerprint"] if row is not None else None

    def get_timed_harvest_attempt_identity(self, action_id: str) -> str | None:
        with self._connect() as connection:
            if connection.execute("""
                SELECT 1 FROM sqlite_master
                WHERE type='table' AND name='timed_harvest_requests_v1'
            """).fetchone() is None:
                # An older database may not have run the additive migration
                # yet; legacy non-harvest replay must remain readable.
                return None
            row = connection.execute("""
                SELECT request_fingerprint FROM timed_harvest_requests_v1
                WHERE action_id=?
            """, (action_id,)).fetchone()
        return row["request_fingerprint"] if row else None

    def assert_timed_harvest_replay(self, action_id: str, identity: str) -> None:
        """Accepted replay is legal only with the original immutable request."""
        with self._connect() as connection:
            row = connection.execute("""
                SELECT request_fingerprint FROM timed_harvest_actions_v1
                WHERE action_id=?
            """, (action_id,)).fetchone()
        if row is None or row["request_fingerprint"] != identity:
            raise ValueError("Timed harvest action ID replay changed identity or parameters.")

    def commit_step(
        self,
        world: WorldState,
        character: CharacterState,
        events: list[WorldEvent],
        memories: list[MemoryEntry],
        action_result: ActionResult,
        additional_characters: list[CharacterState] | None = None,
        scheduler_next_character_id: str | None = None,
        work_session: dict | None = None,
        work_break: dict | None = None,
        owned_food: dict | None = None,
        timed_harvest=None,
        harvest_request_identity: str | None = None,
        harvest_preconditions=None,
        v3_preconditions=None,
        v3_domain_time=None,
        v3_action_identity: str | None = None,
    ) -> WorldEvent | None:
        """Atomically persist one completed step, including optional work and payroll.

        The optional return is a committed material event for the timed-harvest
        gateway; legacy steps preserve their historical None return.
        """
        # An opted-in B world has exactly one Core lifecycle writer. Never
        # let the legacy serial action path advance that world in parallel.
        # Unknown gate values fail closed rather than falling back to v3.
        if "core_resident_activity_lifecycle_v1" in world.properties:
            raise ValueError("B lifecycle world cannot use legacy commit_step.")
        if world.world_id != character.world_id:
            raise ValueError("World and character snapshots must belong together.")
        if action_result.action_id in {""}:
            raise ValueError("Action result must have a non-empty action ID.")
        additional_characters = additional_characters or []
        ids = [character.character_id, *(item.character_id for item in additional_characters)]
        if len(ids) != len(set(ids)):
            raise ValueError("Step character snapshots must have unique IDs.")
        if any(item.world_id != world.world_id for item in additional_characters):
            raise ValueError("All step characters must belong to the committed world.")
        if harvest_request_identity is not None and not harvest_request_identity:
            raise ValueError("Timed harvest request identity must be nonempty.")
        if timed_harvest is not None and (
            harvest_request_identity is None
            or not action_result.accepted
            or timed_harvest.action_id != action_result.action_id
            or timed_harvest.world_id != world.world_id
            or timed_harvest.actor_id != character.character_id
            or set(ids) != set(timed_harvest.expected_characters)
        ):
            raise ValueError("Timed harvest settlement and step identities differ.")
        if harvest_request_identity is not None:
            if (harvest_preconditions is None
                    or set(ids) != set(harvest_preconditions.expected_characters)):
                raise ValueError("Timed harvest requires complete pre-step population snapshots.")
            if (timed_harvest is not None
                    and (timed_harvest.expected_world_json != harvest_preconditions.expected_world_json
                         or timed_harvest.expected_characters != harvest_preconditions.expected_characters)):
                raise ValueError("Timed harvest settlement and CAS snapshots differ.")
            if timed_harvest is None and action_result.accepted:
                raise ValueError("Accepted timed harvest requires authoritative settlement.")
        elif harvest_preconditions is not None:
            raise ValueError("Harvest CAS preconditions require a harvest request identity.")
        if world.properties.get("research_v3_core_idle_v1") is True:
            if (v3_preconditions is None
                    or set(ids) != set(v3_preconditions.expected_characters)):
                raise ValueError("V3 steps need full world/population CAS.")
        elif v3_preconditions is not None:
            raise ValueError("V3 CAS is not allowed in a legacy world.")
        if v3_preconditions is not None and harvest_request_identity is not None:
            if (harvest_preconditions is None
                    or harvest_preconditions.expected_world_json != v3_preconditions.expected_world_json
                    or harvest_preconditions.expected_characters != v3_preconditions.expected_characters):
                raise ValueError("V3 and harvest preconditions differ.")

        with self._connect() as connection:
            # Serialize the DB-side opt-in gate with legacy writes. A forged
            # caller world without the B flag cannot downgrade a B snapshot.
            connection.execute("BEGIN IMMEDIATE")
            self._reject_direct_b_write(connection, world.world_id)
            from app.simulation.v3_day_evidence import assert_rc3_enrollment
            assert_rc3_enrollment(connection, world.world_id)
            if harvest_request_identity is not None:
                # BOTH accepted and rejected harvest attempts reserve one SQLite
                # writer and verify the *entire* persisted pre-step population.
                # A legitimate refusal still spends the ordinary rejection tick.
                # BEGIN IMMEDIATE already held for the entire commit_step.
                saved = connection.execute(
                    "SELECT state_json FROM world_snapshots WHERE world_id=?",
                    (world.world_id,),
                ).fetchone()
                if (saved is None
                        or saved["state_json"] != harvest_preconditions.expected_world_json):
                    raise ValueError("World changed after timed-harvest preflight.")
                saved_characters = connection.execute(
                    "SELECT character_id,state_json FROM character_snapshots WHERE world_id=?",
                    (world.world_id,),
                ).fetchall()
                if ({row["character_id"]: row["state_json"] for row in saved_characters}
                        != harvest_preconditions.expected_characters):
                    raise ValueError("Population changed after timed-harvest preflight.")
                original = WorldState.model_validate_json(saved["state_json"])
                from datetime import timedelta
                duration = (
                    timed_harvest.authorization.duration_seconds
                    if timed_harvest is not None else original.tick_duration_seconds
                )
                if original.properties.get("research_v3_core_idle_v1") is True:
                    # Trust only the persisted opt-in flag, not a caller's
                    # observer preflight. Protect 60s denial and 600q harvest
                    # under the same population/world BEGIN IMMEDIATE CAS.
                    from datetime import datetime, timezone
                    start = original.simulation_time
                    if (original.tick_duration_seconds != 60
                            or start.tzinfo is None
                            or start.utcoffset().total_seconds() != 0
                            or start.microsecond != 0
                            or not datetime(2035,1,1,tzinfo=timezone.utc)
                                    <= start < datetime(2035,1,31,tzinfo=timezone.utc)):
                        raise ValueError("Invalid v3 harvest start or denial tick.")
                    midnight = datetime.combine(
                        (start + timedelta(days=1)).date(),
                        datetime.min.time(), tzinfo=timezone.utc,
                    )
                    if start + timedelta(seconds=duration) > min(
                        midnight, datetime(2035,1,31,tzinfo=timezone.utc)
                    ):
                        raise ValueError("V3 time-bearing harvest crosses next event day/cutoff.")
                if (world.simulation_tick != original.simulation_tick + 1
                        or world.simulation_time != original.simulation_time + timedelta(
                            seconds=duration)
                        or action_result.completed_at != world.simulation_time):
                    raise ValueError("Timed harvest must advance exactly one shared interval.")
            if v3_preconditions is not None and harvest_request_identity is None:
                # Non-harvest actions in the strict fixture require the SAME
                # writer/CAS and day preflight as authoritative extraction.
                # This protects genuine meal, care and work durations too.
                from datetime import datetime, timezone, timedelta
                # BEGIN IMMEDIATE already held for the entire commit_step.
                saved = connection.execute(
                    "SELECT state_json FROM world_snapshots WHERE world_id=?",
                    (world.world_id,),
                ).fetchone()
                if (saved is None
                        or saved["state_json"] != v3_preconditions.expected_world_json):
                    raise ValueError("V3 world changed after action preflight.")
                stored_people = connection.execute(
                    "SELECT character_id,state_json FROM character_snapshots WHERE world_id=?",
                    (world.world_id,),
                ).fetchall()
                if ({row["character_id"]: row["state_json"] for row in stored_people}
                        != v3_preconditions.expected_characters):
                    raise ValueError("V3 population changed after action preflight.")
                original = WorldState.model_validate_json(saved["state_json"])
                start = original.simulation_time
                delta = (world.simulation_time - start).total_seconds()
                if (original.properties.get("research_v3_core_idle_v1") is not True
                        or original.tick_duration_seconds != 60
                        or start.tzinfo is None
                        or start.utcoffset().total_seconds() != 0
                        or start.microsecond != 0
                        or not datetime(2035,1,1,tzinfo=timezone.utc)
                               <= start < datetime(2035,1,31,tzinfo=timezone.utc)
                        or not delta.is_integer() or delta <= 0
                        or world.simulation_tick != original.simulation_tick + 1
                        or action_result.completed_at != world.simulation_time):
                    raise ValueError("Invalid authoritative v3 action clock transition.")
                midnight = datetime.combine(
                    (start + timedelta(days=1)).date(),
                    datetime.min.time(), tzinfo=timezone.utc,
                )
                if world.simulation_time > min(
                    midnight, datetime(2035,1,31,tzinfo=timezone.utc)
                ):
                    raise ValueError("V3 action crosses next UTC day/cutoff.")
            # All opted-in actions (including malformed/rejected harvests)
            # consult the exact same domain due queue under the CAS writer.
            # Do not trust a caller-side preflight or a quiet authorization.
            v3_domain_hook = None
            if v3_preconditions is not None:
                from app.simulation.causal_time import (
                    V3_ECONOMIC_TIME_PROPERTY, WorldIntervalBlocked, _utc_second,
                )
                required_domain = original.properties.get(V3_ECONOMIC_TIME_PROPERTY)
                if required_domain is not None:
                    if (not isinstance(required_domain, str) or not required_domain
                            or v3_domain_time is None
                            or getattr(v3_domain_time, "contract_version", None) != required_domain
                            or getattr(v3_domain_time, "world_id", None) != world.world_id
                            or getattr(getattr(v3_domain_time, "store", None),
                                       "database_path", None) != self.database_path):
                        raise WorldIntervalBlocked("V3 economic action requires the exact same-store clock adapter.")
                    due = v3_domain_time.next_due_at(connection, original)
                    if due is not None and (
                            not _utc_second(due) or due <= original.simulation_time):
                        raise WorldIntervalBlocked("Pending economic event must be drained at head before action.")
                    if due is not None and world.simulation_time > due:
                        raise WorldIntervalBlocked("V3 action crosses the next economic due event.")
                    v3_domain_hook = v3_domain_time
                elif v3_domain_time is not None:
                    raise WorldIntervalBlocked("Unregistered economic clock adapter on a v3 world.")
            if v3_domain_hook is not None:
                if (not isinstance(v3_action_identity, str)
                        or len(v3_action_identity) != 64
                        or any(c not in "0123456789abcdef" for c in v3_action_identity)):
                    raise ValueError("V3 economic action requires immutable proposal fingerprint.")
            elif v3_action_identity is not None:
                raise ValueError("V3 proposal fingerprint requires registered economic clock.")
            existing = connection.execute(
                "SELECT 1 FROM action_results WHERE action_id = ?",
                (action_result.action_id,),
            ).fetchone()
            if existing is not None:
                raise DuplicateActionError(
                    f"Action {action_result.action_id} has already been committed."
                )

            if timed_harvest is not None:
                # The trusted domain sees the committed PRE-action world and body.
                # Material and ownership writes occur inside this very transaction.
                from app.simulation.timed_harvest import proposal_identity
                old_actor = CharacterState.model_validate_json(
                    timed_harvest.expected_characters[character.character_id]
                )
                receipt = timed_harvest.settle(
                    connection, original, old_actor, action_result.completed_at,
                )
                harvest_event_row = connection.execute(
                    "SELECT event_json FROM world_events WHERE event_id=?",
                    (receipt.harvest_event_id,),
                ).fetchone()
                if harvest_event_row is None:
                    raise ValueError("Harvest receipt lacks authoritative material event.")
                material_event = WorldEvent.model_validate_json(
                    harvest_event_row["event_json"]
                )
                if (material_event.world_id != world.world_id
                        or material_event.event_type != EventType.NATURAL_RESOURCE_HARVESTED
                        or material_event.actor_character_id != character.character_id
                        or material_event.correlation_id != action_result.action_id
                        or material_event.occurred_at != action_result.completed_at
                        or material_event.payload.get("source_id") != receipt.source_id
                        or material_event.payload.get("harvest_id") != receipt.harvest_id
                        or material_event.payload.get("organization_id") != receipt.organization_id
                        or material_event.payload.get("quantity") != receipt.quantity
                        or material_event.payload.get("stack_id") != receipt.resulting_stack_id):
                    raise ValueError("Harvest material event has inconsistent provenance.")
                action_result.resulting_event_ids.append(receipt.harvest_event_id)
                connection.execute("""
                    INSERT INTO timed_harvest_actions_v1
                    (action_id,world_id,character_id,request_fingerprint,
                     duration_seconds,receipt_json) VALUES(?,?,?,?,?,?)
                """, (
                    action_result.action_id, world.world_id,
                    character.character_id,
                    proposal_identity(world.world_id, character.character_id,
                                      timed_harvest.request),
                    timed_harvest.authorization.duration_seconds,
                    receipt.model_dump_json(),
                ))

            if harvest_request_identity is not None:
                connection.execute("""
                    INSERT INTO timed_harvest_requests_v1
                    (action_id,request_fingerprint) VALUES(?,?)
                """, (action_result.action_id, harvest_request_identity))

            self._upsert_world(connection, world)
            self._upsert_character(connection, character)
            for additional in additional_characters:
                self._upsert_character(connection, additional)

            if owned_food is not None:
                # One atomic transaction spans all body clocks, world time,
                # provenance-verified food debit, observation and action ledger.
                from app.simulation.household_market import paid_flour_stack_for_owner
                from app.domain.inventory import ResourceStack
                if (not action_result.accepted or
                    owned_food["world_id"]!=world.world_id or
                    owned_food["actor_id"]!=character.character_id or
                    owned_food["location_id"]!=character.body.location_id):
                    raise ValueError("Paid-food transaction identity mismatch.")
                day=owned_food["local_day"]
                if type(day) is not int or day<0:
                    raise ValueError("Invalid paid meal day.")
                connection.execute("""CREATE TABLE IF NOT EXISTS household_food_consumption(
                    world_id TEXT NOT NULL,buyer_character_id TEXT NOT NULL,
                    local_day INTEGER NOT NULL,resource_type TEXT NOT NULL,
                    quantity INTEGER NOT NULL CHECK(quantity=1),
                    PRIMARY KEY(world_id,buyer_character_id,local_day))""")
                if connection.execute("""SELECT 1 FROM household_food_consumption
                    WHERE world_id=? AND buyer_character_id=? AND local_day=?""",
                    (world.world_id,character.character_id,day)).fetchone():
                    raise ValueError("Paid flour already consumed that day.")
                stack=paid_flour_stack_for_owner(connection,world.world_id,
                    character.character_id,character.body.location_id)
                if stack is None or stack.stack_id!=owned_food["stack_id"]:
                    raise ValueError("Paid flour unavailable or changed before commit.")
                if stack.quantity==1:
                    connection.execute("DELETE FROM resource_stacks WHERE stack_id=?",
                        (stack.stack_id,))
                else:
                    updated=stack.model_copy(update={
                        "quantity":stack.quantity-1,
                        "updated_at":owned_food["consumed_at"]})
                    connection.execute("""UPDATE resource_stacks
                        SET quantity=?,stack_json=? WHERE stack_id=?""",
                        (updated.quantity,updated.model_dump_json(),stack.stack_id))
                connection.execute("""INSERT INTO household_food_consumption
                    VALUES(?,?,?,?,?)""",
                    (world.world_id,character.character_id,day,"flour",1))

            # Work accounting, wage transfer, ledger, and the world step share
            # this transaction; a payroll failure rolls the entire action back.
            if work_session is not None:
                from app.simulation.employment import record_work_in_transaction
                work_record = record_work_in_transaction(
                    self, connection,
                    work_session["contract_id"],
                    work_session["worker_character_id"],
                    work_session["duration_seconds"],
                    work_session["occurred_at"],
                    work_session["idempotency_key"],
                    work_session.get("shift_id"),
                )
                if work_session.get("production_order_id") is not None:
                    from app.domain.labor import EmploymentContract
                    from app.domain.organization import OrganizationProductionOrder
                    from app.simulation.organizations import OrganizationEngine, OrganizationError
                    contract_row = connection.execute(
                        "SELECT contract_json FROM employment_contracts WHERE contract_id=?",
                        (work_session["contract_id"],),
                    ).fetchone()
                    contract = EmploymentContract.model_validate_json(contract_row["contract_json"])
                    order_row = connection.execute(
                        "SELECT order_json FROM organization_production_orders WHERE order_id=?",
                        (work_session["production_order_id"],),
                    ).fetchone()
                    if order_row is None:
                        raise OrganizationError("Production order does not exist.")
                    order = OrganizationProductionOrder.model_validate_json(order_row["order_json"])
                    if not contract.employer_organization_id or order.organization_id != contract.employer_organization_id:
                        raise OrganizationError("Production order must belong to the employing organization.")
                    if contract.location_id != connection.execute(
                        "SELECT location_id FROM organization_facilities WHERE facility_id=?",
                        (order.facility_id,),
                    ).fetchone()["location_id"]:
                        raise OrganizationError("Contract workplace must match the production facility.")
                    # The production contribution is tied uniquely to the committed work action.
                    organization_engine = OrganizationEngine.__new__(OrganizationEngine)
                    organization_engine.store = self
                    _, contribution = organization_engine.contribute_labor_in_transaction(
                        connection,
                        order.order_id, work_session["worker_character_id"],
                        work_record.duration_seconds, work_session["occurred_at"],
                        f"work:{work_record.work_record_id}",
                        paid_wage_minor=work_record.wage_paid_minor,
                    )
                    # The already-committed-in-this-transaction wage payment is
                    # attributed to the actual validated production contribution.
                    # Never infer a wage cost for unrelated or unpaid work.
                    connection.execute("""INSERT INTO production_payroll_attributions
                        (work_record_id,world_id,organization_id,order_id,contribution_id,paid_minor)
                        VALUES(?,?,?,?,?,?)""",
                        (work_record.work_record_id,world.world_id,order.organization_id,
                         order.order_id,contribution.contribution_id,work_record.wage_paid_minor))
            if work_break is not None:
                from app.simulation.employment import record_break_in_transaction
                record_break_in_transaction(
                    self, connection,
                    work_break["shift_id"],
                    work_break["worker_character_id"],
                    work_break["duration_seconds"],
                    work_break["started_at"],
                )

            # Carried stacks follow their owner as part of the same committed movement.
            inventory_table = connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'resource_stacks'"
            ).fetchone()
            if inventory_table is not None:
                moved_characters = [character, *additional_characters]
                for moved in moved_characters:
                    stack_rows = connection.execute(
                        """SELECT stack_id, stack_json FROM resource_stacks
                           WHERE world_id = ? AND owner_character_id = ? AND is_carried = 1""",
                        (world.world_id, moved.character_id),
                    ).fetchall()
                    if stack_rows:
                        from app.domain.inventory import ResourceStack
                        for stack_row in stack_rows:
                            stack = ResourceStack.model_validate_json(stack_row["stack_json"])
                            if stack.location_id != moved.body.location_id:
                                stack.location_id = moved.body.location_id
                                stack.updated_at = world.simulation_time
                                connection.execute(
                                    """UPDATE resource_stacks SET location_id = ?, stack_json = ?
                                       WHERE stack_id = ?""",
                                    (stack.location_id, stack.model_dump_json(), stack.stack_id),
                                )
            if v3_domain_hook is not None:
                # End clock was staged above. The action's own validated
                # material/payroll/food writes precede deterministic domain
                # settlement at an exact tie; nothing can cross a due event.
                # Every action interval advances ongoing production progress.
                start_utc = original.simulation_time
                duration_seconds = int((world.simulation_time - start_utc).total_seconds())
                from app.simulation.causal_time import _trusted_economic_settlement
                with _trusted_economic_settlement(
                    connection, world.world_id, world.simulation_time,
                    duration_seconds, f"action:{action_result.action_id}",
                ):
                    receipts = v3_domain_hook.settle_elapsed(
                        connection, original, world.simulation_time,
                        duration_seconds, f"action:{action_result.action_id}",
                    )
                if (not isinstance(receipts, tuple)
                        or any(not isinstance(item, str) or not item for item in receipts)):
                    raise WorldIntervalBlocked("Invalid economic action time receipts.")
                remaining_due = v3_domain_hook.next_due_at(connection, world)
                if remaining_due is not None and remaining_due <= world.simulation_time:
                    raise WorldIntervalBlocked("Action left a due event unprocessed at its head.")
                connection.execute("""
                    INSERT INTO core_action_time_settlements_v1(
                        action_id,world_id,start_utc,end_utc,duration_seconds,domain_receipts_json
                    ) VALUES(?,?,?,?,?,?)
                """, (
                    action_result.action_id, world.world_id,
                    start_utc.isoformat(), world.simulation_time.isoformat(),
                    duration_seconds, json.dumps(receipts),
                ))
                connection.execute("""
                    INSERT INTO core_v3_economic_action_identities_v1(
                        action_id,request_fingerprint
                    ) VALUES(?,?)
                """, (action_result.action_id, v3_action_identity))
            for event in events:
                self._insert_event(connection, event)
            if scheduler_next_character_id is not None:
                connection.execute(
                    """INSERT INTO world_scheduler_state(world_id, next_character_id)
                       VALUES (?, ?) ON CONFLICT(world_id) DO UPDATE SET
                       next_character_id = excluded.next_character_id""",
                    (world.world_id, scheduler_next_character_id),
                )
            for memory in memories:
                if memory.character_id != character.character_id:
                    raise ValueError("Memory belongs to a different character.")
                self._insert_memory(connection, memory)

            connection.execute("""
                INSERT INTO action_results(
                    action_id, world_id, character_id, completed_at, result_json
                )
                VALUES (?, ?, ?, ?, ?)
            """, (
                action_result.action_id,
                world.world_id,
                character.character_id,
                action_result.completed_at.isoformat(),
                action_result.model_dump_json(),
            ))
            if v3_preconditions is not None:
                from app.simulation.v3_day_evidence import record_v3_boundary_transition
                before_people = [
                    CharacterState.model_validate_json(encoded)
                    for encoded in v3_preconditions.expected_characters.values()
                ]
                record_v3_boundary_transition(
                    connection, before_world=original, after_world=world,
                    before_people=before_people,
                    after_people=[character, *additional_characters],
                    cause_kind="action", cause_id=action_result.action_id,
                    event_ids=tuple(dict.fromkeys([
                        *(event.event_id for event in events),
                        *action_result.resulting_event_ids,
                    ])),
                    domain_receipt_ids=receipts if v3_domain_hook is not None else (),
                )
        # Return only AFTER the context manager successfully commits.
        # Do not echo a provisional material event on failure.
        return material_event if timed_harvest is not None else None


    def commit_message(
        self,
        message: SocialMessage,
        sender: CharacterState,
        recipient: CharacterState,
        memory: MemoryEntry,
        event: WorldEvent,
        conversation: ConversationSession | None = None,
        additional_memories: list[MemoryEntry] | None = None,
        additional_events: list[WorldEvent] | None = None,
        conflicts: list[SocialConflict] | None = None,
    ) -> None:
        """Atomically persist a message, participants, memories, events and conflicts."""
        if sender.world_id != recipient.world_id or message.world_id != sender.world_id:
            raise ValueError("Message participants must belong to the same world.")
        if sender.character_id != message.sender_character_id:
            raise ValueError("Message sender does not match character.")
        if message.recipient_character_id != recipient.character_id:
            raise ValueError("Message recipient does not match character.")
        if memory.character_id != recipient.character_id or memory.source_character_id != sender.character_id:
            raise ValueError("Message memory provenance does not match participants.")
        if memory.source != MemorySource.REPORTED:
            raise ValueError("Delivered message must be stored as reported information.")
        if event.world_id != message.world_id or event.correlation_id != message.message_id:
            raise ValueError("Interaction event must refer to the delivered message.")
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            self._reject_direct_character_write(connection, sender)
            self._reject_direct_character_write(connection, recipient)
            connection.execute(
                "INSERT INTO social_messages(message_id, world_id, sender_character_id, recipient_character_id, sent_at, message_json, conversation_id, turn_number) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (message.message_id, message.world_id, message.sender_character_id,
                 message.recipient_character_id, message.sent_at.isoformat(), message.model_dump_json(), message.conversation_id, message.turn_number),
            )
            self._insert_memory(connection, memory)
            for extra_memory in additional_memories or []:
                self._insert_memory(connection, extra_memory)
            self._upsert_character(connection, sender)
            self._upsert_character(connection, recipient)
            self._insert_event(connection, event)
            for extra_event in additional_events or []:
                self._insert_event(connection, extra_event)
            for conflict in conflicts or []:
                if conflict.world_id != message.world_id:
                    raise ValueError("Social conflict must belong to the message world.")
                if set(conflict.participant_ids) != {sender.character_id, recipient.character_id}:
                    raise ValueError("Message conflict participants must match the message participants.")
                connection.execute(
                    """INSERT INTO social_conflicts(conflict_id, world_id, created_at, status, conflict_json)
                    VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(conflict_id) DO UPDATE SET
                    status=excluded.status, conflict_json=excluded.conflict_json""",
                    (
                        conflict.conflict_id, conflict.world_id,
                        conflict.created_at.isoformat(), conflict.status.value,
                        conflict.model_dump_json(),
                    ),
                )
            if conversation is not None:
                connection.execute(
                    """INSERT INTO conversation_sessions(conversation_id, world_id, last_activity_at, session_json)
                    VALUES (?, ?, ?, ?) ON CONFLICT(conversation_id) DO UPDATE SET
                    last_activity_at=excluded.last_activity_at, session_json=excluded.session_json""",
                    (conversation.conversation_id, conversation.world_id,
                     conversation.last_activity_at.isoformat(), conversation.model_dump_json()),
                )

    def load_social_conflict(self, conflict_id: str) -> SocialConflict | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT conflict_json FROM social_conflicts WHERE conflict_id = ?",
                (conflict_id,),
            ).fetchone()
        return None if row is None else SocialConflict.model_validate_json(row["conflict_json"])

    def list_social_conflicts(
        self, world_id: str, status: str | None = None
    ) -> list[SocialConflict]:
        query = "SELECT conflict_json FROM social_conflicts WHERE world_id = ?"
        params: list[str] = [world_id]
        if status is not None:
            query += " AND status = ?"
            params.append(status)
        query += " ORDER BY created_at, conflict_id"
        with self._connect() as connection:
            rows = connection.execute(query, params).fetchall()
        return [SocialConflict.model_validate_json(row["conflict_json"]) for row in rows]

    def commit_social_motivation(
        self, character: CharacterState, memories: list[MemoryEntry], events: list[WorldEvent]
    ) -> None:
        """Atomically persist one character's updated social motivations and history."""
        for memory in memories:
            if memory.character_id != character.character_id:
                raise ValueError("Social motivation memory belongs to another character.")
        for event in events:
            if event.world_id != character.world_id or event.actor_character_id != character.character_id:
                raise ValueError("Social motivation event provenance does not match character.")
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            self._reject_direct_character_write(connection, character)
            self._upsert_character(connection, character)
            for memory in memories:
                self._insert_memory(connection, memory)
            for event in events:
                self._insert_event(connection, event)

    def save_conversation(self, conversation: ConversationSession) -> None:
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO conversation_sessions(conversation_id, world_id, last_activity_at, session_json) VALUES (?, ?, ?, ?)",
                (conversation.conversation_id, conversation.world_id, conversation.last_activity_at.isoformat(), conversation.model_dump_json()),
            )

    def load_conversation(self, conversation_id: str) -> ConversationSession | None:
        with self._connect() as connection:
            row = connection.execute("SELECT session_json FROM conversation_sessions WHERE conversation_id=?", (conversation_id,)).fetchone()
        return None if row is None else ConversationSession.model_validate_json(row["session_json"])

    def list_conversation_messages(self, conversation_id: str) -> list[SocialMessage]:
        with self._connect() as connection:
            rows = connection.execute("SELECT message_json FROM social_messages WHERE conversation_id=? ORDER BY turn_number, sent_at, message_id", (conversation_id,)).fetchall()
        return [SocialMessage.model_validate_json(row["message_json"]) for row in rows]

    def list_active_conversations(self, world_id: str, location_id: str) -> list[ConversationSession]:
        with self._connect() as connection:
            rows = connection.execute(
                """SELECT session_json FROM conversation_sessions
                   WHERE world_id = ? ORDER BY last_activity_at DESC, conversation_id""",
                (world_id,),
            ).fetchall()
        sessions = [ConversationSession.model_validate_json(row["session_json"]) for row in rows]
        return [
            session for session in sessions
            if session.is_active and session.location_id == location_id
        ]

    def claim_social_check(self, character_id: str, checked_at, interval_seconds: int) -> bool:
        """Persist a per-character cooldown claim; return False if checked too recently."""
        from datetime import datetime

        if interval_seconds < 1:
            raise ValueError("Social check interval must be positive.")
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT last_checked_at FROM social_scheduler_checks WHERE character_id = ?",
                (character_id,),
            ).fetchone()
            if row is not None:
                previous = datetime.fromisoformat(row["last_checked_at"])
                elapsed = (checked_at - previous).total_seconds()
                if elapsed < interval_seconds:
                    return False
            connection.execute(
                """INSERT INTO social_scheduler_checks(character_id, last_checked_at)
                   VALUES (?, ?) ON CONFLICT(character_id) DO UPDATE SET
                   last_checked_at = excluded.last_checked_at""",
                (character_id, checked_at.isoformat()),
            )
            return True

    def list_messages(self, character_id: str) -> list[SocialMessage]:
        with self._connect() as connection:
            rows = connection.execute(
                """SELECT message_json FROM social_messages
                   WHERE sender_character_id = ? OR recipient_character_id = ?
                   ORDER BY sent_at, message_id""",
                (character_id, character_id),
            ).fetchall()
        return [SocialMessage.model_validate_json(row["message_json"]) for row in rows]


    def load_ownership_request(self, request_id: str) -> OwnershipRequest | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT request_json FROM ownership_requests WHERE request_id = ?",
                (request_id,),
            ).fetchone()
        return None if row is None else OwnershipRequest.model_validate_json(row["request_json"])

    def list_ownership_requests(
        self, world_id: str, status: str | None = None
    ) -> list[OwnershipRequest]:
        query = "SELECT request_json FROM ownership_requests WHERE world_id = ?"
        params: list[str] = [world_id]
        if status is not None:
            query += " AND status = ?"
            params.append(status)
        query += " ORDER BY created_at, request_id"
        with self._connect() as connection:
            rows = connection.execute(query, params).fetchall()
        return [OwnershipRequest.model_validate_json(row["request_json"]) for row in rows]

    @staticmethod
    def _validate_ownership_commit(world, characters, memories, events) -> None:
        ids = [item.character_id for item in characters]
        if not ids or len(ids) != len(set(ids)):
            raise ValueError("Ownership request participants must have unique character IDs.")
        if any(item.world_id != world.world_id for item in characters):
            raise ValueError("All ownership request participants must belong to the world.")
        if any(memory.character_id not in ids for memory in memories):
            raise ValueError("Ownership request memory must belong to a participating character.")
        if any(event.world_id != world.world_id for event in events):
            raise ValueError("Ownership request events must belong to the world.")

    def commit_ownership_request(
        self, request: OwnershipRequest, world: WorldState,
        characters: list[CharacterState], memories: list[MemoryEntry],
        events: list[WorldEvent],
    ) -> None:
        """Atomically persist a new pending request and both participants' records."""
        if request.world_id != world.world_id:
            raise ValueError("Ownership request and world do not match.")
        if request.status.value != "pending":
            raise ValueError("A newly created ownership request must be pending.")
        self._validate_ownership_commit(world, characters, memories, events)
        if not {request.requester_character_id, request.owner_character_id}.issubset(
            {item.character_id for item in characters}
        ):
            raise ValueError("Both ownership request participants must be included.")
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            self._reject_direct_snapshot_write(connection, world.world_id)
            for participant in characters:
                self._reject_direct_character_write(connection, participant)
            connection.execute(
                "INSERT INTO ownership_requests(request_id, world_id, status, created_at, request_json) VALUES (?, ?, ?, ?, ?)",
                (request.request_id, request.world_id, request.status.value,
                 request.created_at.isoformat(), request.model_dump_json()),
            )
            self._upsert_world(connection, world)
            for character in characters:
                self._upsert_character(connection, character)
            for memory in memories:
                self._insert_memory(connection, memory)
            for event in events:
                self._insert_event(connection, event)

    def commit_ownership_response(
        self, request: OwnershipRequest, world: WorldState,
        characters: list[CharacterState], memories: list[MemoryEntry],
        events: list[WorldEvent],
    ) -> None:
        """Atomically resolve a pending request with its world and personal histories."""
        if request.world_id != world.world_id:
            raise ValueError("Ownership request and world do not match.")
        if request.status.value == "pending" or request.resolved_at is None:
            raise ValueError("Ownership response must resolve the request.")
        self._validate_ownership_commit(world, characters, memories, events)
        if not {request.requester_character_id, request.owner_character_id}.issubset(
            {item.character_id for item in characters}
        ):
            raise ValueError("Both ownership request participants must be included.")
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            self._reject_direct_snapshot_write(connection, world.world_id)
            for participant in characters:
                self._reject_direct_character_write(connection, participant)
            cursor = connection.execute(
                "UPDATE ownership_requests SET status = ?, request_json = ? WHERE request_id = ? AND status = 'pending'",
                (request.status.value, request.model_dump_json(), request.request_id),
            )
            if cursor.rowcount != 1:
                raise ValueError("Ownership request is missing or has already been resolved.")
            self._upsert_world(connection, world)
            for character in characters:
                self._upsert_character(connection, character)
            for memory in memories:
                self._insert_memory(connection, memory)
            for event in events:
                self._insert_event(connection, event)

    def claim_daily_activity_check(self, character_id: str, checked_at, interval_seconds: int) -> bool:
        """Persist a per-inhabitant autonomous activity cooldown."""
        from datetime import datetime

        if interval_seconds < 1:
            raise ValueError("Daily activity check interval must be positive.")
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT last_checked_at FROM daily_activity_checks WHERE character_id = ?",
                (character_id,),
            ).fetchone()
            if row is not None:
                previous = datetime.fromisoformat(row["last_checked_at"])
                if (checked_at - previous).total_seconds() < interval_seconds:
                    return False
            connection.execute(
                """INSERT INTO daily_activity_checks(character_id, last_checked_at)
                   VALUES (?, ?) ON CONFLICT(character_id) DO UPDATE SET
                   last_checked_at = excluded.last_checked_at""",
                (character_id, checked_at.isoformat()),
            )
            return True

    def claim_social_mobility_check(self, character_id: str, checked_at, interval_seconds: int) -> bool:
        """Persist a per-inhabitant social mobility cooldown."""
        from datetime import datetime

        if interval_seconds < 1:
            raise ValueError("Social mobility check interval must be positive.")
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT last_checked_at FROM social_mobility_checks WHERE character_id = ?",
                (character_id,),
            ).fetchone()
            if row is not None:
                previous = datetime.fromisoformat(row["last_checked_at"])
                if (checked_at - previous).total_seconds() < interval_seconds:
                    return False
            connection.execute(
                """INSERT INTO social_mobility_checks(character_id, last_checked_at)
                   VALUES (?, ?) ON CONFLICT(character_id) DO UPDATE SET
                   last_checked_at = excluded.last_checked_at""",
                (character_id, checked_at.isoformat()),
            )
            return True

    def claim_ownership_check(self, character_id: str, checked_at, interval_seconds: int) -> bool:
        """Persist a per-owner response-check cooldown."""
        from datetime import datetime

        if interval_seconds < 1:
            raise ValueError("Ownership response check interval must be positive.")
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT last_checked_at FROM ownership_response_scheduler_checks WHERE character_id = ?",
                (character_id,),
            ).fetchone()
            if row is not None:
                previous = datetime.fromisoformat(row["last_checked_at"])
                if (checked_at - previous).total_seconds() < interval_seconds:
                    return False
            connection.execute(
                """INSERT INTO ownership_response_scheduler_checks(character_id, last_checked_at)
                   VALUES (?, ?) ON CONFLICT(character_id) DO UPDATE SET
                   last_checked_at = excluded.last_checked_at""",
                (character_id, checked_at.isoformat()),
            )
            return True


    def claim_labor_check(self, character_id: str, checked_at, interval_seconds: int) -> bool:
        """Persist a per-inhabitant autonomous labor decision cooldown."""
        from datetime import datetime

        if interval_seconds < 1:
            raise ValueError("Labor check interval must be positive.")
        with self._connect() as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS autonomous_labor_checks (
                    character_id TEXT PRIMARY KEY,
                    last_checked_at TEXT NOT NULL
                )
            """)
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT last_checked_at FROM autonomous_labor_checks WHERE character_id = ?",
                (character_id,),
            ).fetchone()
            if row is not None:
                previous = datetime.fromisoformat(row["last_checked_at"])
                if (checked_at - previous).total_seconds() < interval_seconds:
                    return False
            connection.execute(
                """INSERT INTO autonomous_labor_checks(character_id, last_checked_at)
                   VALUES (?, ?) ON CONFLICT(character_id) DO UPDATE SET
                   last_checked_at = excluded.last_checked_at""",
                (character_id, checked_at.isoformat()),
            )
            return True

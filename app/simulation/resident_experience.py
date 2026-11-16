"""Replay-safe, actor-owned economic experience and evidence-derived intentions.

Only previously committed per-actor outcome journals become memories.
This module cannot alter physical state, money, inventory or employment.
"""
from __future__ import annotations

import json
from datetime import datetime
from uuid import NAMESPACE_URL, uuid5

from app.domain.models import MemoryEntry, MemorySource
from app.persistence.sqlite_store import SQLiteStore


# Completed outcomes only; never treat a proposal as real-world success.
_OUTCOMES = {
    "bought": ("Purchased one local food unit with own funds.", ("food", "purchase", "success")),
    "ate": ("Consumed personally owned food.", ("food", "meal", "success")),
    "rejected": ("A local food purchase was rejected.", ("food", "purchase", "rejected")),
    "invalid_offer": ("An attempted local offer was unavailable.", ("food", "purchase", "unavailable")),
    "no_food": ("Could not consume personally owned food.", ("food", "meal", "unavailable")),
    "saved_for_morning": ("Deferred personally owned food until morning.", ("food", "reserve")),
    "slept": ("Rested for real elapsed time.", ("recovery", "sleep", "success")),
    "harvested": ("Harvested resources from a personally known local source.", ("harvest", "success")),
}
# Intentions are private heuristics from verified experience, never physical facts.
_FOCUS = {
    "food": "Maintain local access to paid food using available personal resources.",
    "recovery": "Balance physical recovery with future voluntary activity.",
    "harvest": "Review accessible local resources before another extraction.",
    "work": "Reconsider paid work using personally completed, verified shifts.",
}


class ResidentExperienceEngine:
    def __init__(self, store: SQLiteStore):
        self.store = store
        with store._connect() as c:
            c.execute("""CREATE TABLE IF NOT EXISTS resident_private_intentions (
                world_id TEXT NOT NULL, character_id TEXT NOT NULL,
                focus TEXT NOT NULL, evidence_memory_id TEXT NOT NULL,
                updated_day INTEGER NOT NULL,
                PRIMARY KEY(world_id, character_id))""")

    def record_day(self, world_id: str, day: int, at: datetime,
                   actor_ids: list[str]) -> int:
        """Materialize at most one memory per committed journal result, atomically.

        Restart/replay uses deterministic IDs and INSERT OR IGNORE. Never record
        uncommitted proposals; never create records for an unknown world actor.
        """
        if not world_id or type(day) is not int or day < 0 or not isinstance(at, datetime):
            raise ValueError("Invalid resident experience checkpoint.")
        if len(actor_ids) != len(set(actor_ids)):
            raise ValueError("Duplicate resident experience participants.")
        inserted = 0
        with self.store._connect() as c:
            c.execute("BEGIN IMMEDIATE")
            for cid in sorted(actor_ids):
                row = c.execute(
                    "SELECT 1 FROM character_snapshots WHERE world_id=? AND character_id=?",
                    (world_id, cid),
                ).fetchone()
                if row is None:
                    raise ValueError("Resident experience requires a real world actor.")
                candidates = []
                streams = [
                    ("household_choice_outcomes", "status", "character_id", "household"),
                    ("daily_recovery_decisions", "decision", "actor_id", "recovery"),
                    ("individual_harvest_decisions", "status", "actor_id", "harvest"),
                ]
                for table, value_col, actor_col, kind in streams:
                    if not c.execute(
                        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                        (table,),
                    ).fetchone():
                        continue
                    results = c.execute(
                        f"SELECT {value_col} AS status FROM {table} "
                        f"WHERE world_id=? AND {actor_col}=? AND local_day=?",
                        (world_id, cid, day),
                    ).fetchall()
                    for outcome in results:
                        status = outcome["status"]
                        if status not in _OUTCOMES:
                            continue
                        # Never confuse a recovery "ate" with a purchase: use
                        # distinct causal source keys even if text is identical.
                        content, tags = _OUTCOMES[status]
                        if kind == "recovery" and status == "ate":
                            content = "Consumed verified locally visible public food."
                            tags = ("recovery", "meal", "success")
                        if kind == "harvest" and status != "harvested":
                            continue
                        if kind == "household" and status not in (
                            "bought", "ate", "rejected", "invalid_offer",
                            "no_food", "saved_for_morning",
                        ):
                            continue
                        if kind == "recovery" and status not in ("slept", "ate"):
                            continue
                        key = f"ace:resident-experience:{world_id}:{cid}:{day}:{kind}:{status}"
                        memory = MemoryEntry(
                            memory_id=str(uuid5(NAMESPACE_URL, key)),
                            character_id=cid, source=MemorySource.EXPERIENCED,
                            content=content, occurred_at=at, recorded_at=at,
                            tags=["ace:economy", f"kind:{kind}", f"outcome:{status}", *tags],
                        )
                        cursor = c.execute(
                            "INSERT OR IGNORE INTO character_memories "
                            "(memory_id,character_id,occurred_at,memory_json) VALUES(?,?,?,?)",
                            (memory.memory_id, cid, at.isoformat(), memory.model_dump_json()),
                        )
                        inserted += cursor.rowcount
                        if cursor.rowcount:
                            focus = next((t for t in ("food", "recovery", "harvest", "work")
                                          if t in tags), None)
                            if focus:
                                candidates.append((focus, memory.memory_id))
                # Work is an authoritative, independently committed action.
                # Only verified paid records, not offers or provider rationales,
                # constitute first-hand evidence. The transaction must exist.
                if c.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='work_records'"
                ).fetchone() and c.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='economic_transactions'"
                ).fetchone():
                    work_rows = c.execute(
                        """SELECT record_json FROM work_records
                           WHERE world_id=?
                             AND json_extract(record_json, '$.worker_character_id')=?
                             AND julianday(json_extract(record_json, '$.occurred_at')) <= julianday(?)
                           ORDER BY json_extract(record_json, '$.occurred_at'),
                                    work_record_id""",
                        (world_id, cid, at.isoformat()),
                    ).fetchall()
                    for row in work_rows:
                        record = json.loads(row["record_json"])
                        transaction_id = record.get("transaction_id")
                        wage = record.get("wage_paid_minor")
                        if (not isinstance(transaction_id, str) or not transaction_id
                                or type(wage) is not int or wage <= 0):
                            continue
                        paid = c.execute(
                            """SELECT 1 FROM economic_transactions
                               WHERE transaction_id=? AND world_id=?""",
                            (transaction_id, world_id),
                        ).fetchone()
                        if paid is None:
                            continue
                        occurred = datetime.fromisoformat(record["occurred_at"])
                        key = ("ace:resident-paid-work:"
                               + json.dumps([world_id, cid, record["work_record_id"]]))
                        memory = MemoryEntry(
                            memory_id=str(uuid5(NAMESPACE_URL, key)),
                            character_id=cid, source=MemorySource.EXPERIENCED,
                            content=f"Completed paid work and received {wage} minor currency units.",
                            occurred_at=occurred, recorded_at=at,
                            tags=["ace:economy", "kind:work", "outcome:paid",
                                  "work", "paid", "success"],
                        )
                        cursor = c.execute(
                            """INSERT OR IGNORE INTO character_memories
                               (memory_id,character_id,occurred_at,memory_json)
                               VALUES(?,?,?,?)""",
                            (memory.memory_id, cid, occurred.isoformat(),
                             memory.model_dump_json()),
                        )
                        inserted += cursor.rowcount
                        if cursor.rowcount:
                            candidates.append(("work", memory.memory_id))
                if candidates:
                    # Personal guidance is carried across days until new
                    # first-hand evidence changes the individual's focus.
                    focus, evidence_id = min(
                        candidates, key=lambda x: (
                            ("food", "recovery", "harvest", "work").index(x[0]), x[1]))
                    c.execute(
                        """INSERT INTO resident_private_intentions
                           (world_id,character_id,focus,evidence_memory_id,updated_day)
                           VALUES (?,?,?,?,?)
                           ON CONFLICT(world_id,character_id) DO UPDATE SET
                           focus=excluded.focus,
                           evidence_memory_id=excluded.evidence_memory_id,
                           updated_day=excluded.updated_day""",
                        (world_id,cid,focus,evidence_id,day),
                    )
        return inserted

    def private_context(self, world_id: str, actor_id: str, *,
                        limit: int = 4) -> dict:
        """Return only the actor's own bounded committed experiences and goal."""
        if type(limit) is not int or not 1 <= limit <= 8:
            raise ValueError("Resident experience retrieval limit must be 1-8.")
        with self.store._connect() as c:
            actor = c.execute(
                "SELECT 1 FROM character_snapshots WHERE world_id=? AND character_id=?",
                (world_id, actor_id),
            ).fetchone()
            if actor is None:
                raise ValueError("A personal intention requires a known world actor.")
            intention = c.execute(
                "SELECT focus FROM resident_private_intentions "
                "WHERE world_id=? AND character_id=?",
                (world_id, actor_id),
            ).fetchone()
            rows = c.execute(
                "SELECT memory_json FROM character_memories WHERE character_id=? "
                "ORDER BY occurred_at DESC,memory_id DESC LIMIT 48",
                (actor_id,),
            ).fetchall()
        memories = [
            item for row in rows
            if (item := MemoryEntry.model_validate_json(row["memory_json"]))
            .source == MemorySource.EXPERIENCED and "ace:economy" in item.tags
        ][:limit]
        # Persisted experiences *inform* an optional future intention. They do
        # not prove intentions were achieved or permit out-of-view actions.
        category = intention["focus"] if intention else None
        return {
            "recent_experiences": [
                {"content": m.content, "occurred_at": m.occurred_at.isoformat(),
                 "tags": [t for t in m.tags if t in (
                     "food", "purchase", "meal", "success", "rejected",
                     "unavailable", "reserve", "recovery", "sleep", "harvest",
                     "work", "paid",
                 )]}
                for m in memories
            ],
            "personal_intention": _FOCUS[category] if category else None,
        }


class FoodAccessExperience:
    """Remember the resident's own hungry, unstocked mornings without a local offer."""

    def __init__(self, store: SQLiteStore):
        self.store = store
        self.observations_recorded = 0
        self.anticipatory_purchases = 0

    @staticmethod
    def _memory_id(world_id: str, actor_id: str, location_id: str, day: int) -> str:
        key = "ace:local-flour-shortage:" + json.dumps([world_id, actor_id, location_id, day])
        return str(uuid5(NAMESPACE_URL, key))

    def record_shortage(
        self, world_id: str, actor_id: str, location_id: str, day: int, at: datetime,
    ) -> None:
        memory = MemoryEntry(
            memory_id=self._memory_id(world_id, actor_id, location_id, day),
            character_id=actor_id, source=MemorySource.OBSERVED,
            content="I was hungry, had no carried paid flour, and saw no local flour offer.",
            occurred_at=at, recorded_at=at, tags=["food", "local-offer-gap"],
        )
        with self.store._connect() as connection:
            cursor = connection.execute(
                """INSERT OR IGNORE INTO character_memories
                   (memory_id, character_id, occurred_at, memory_json)
                   SELECT ?, ?, ?, ? WHERE EXISTS (
                       SELECT 1 FROM character_snapshots WHERE world_id=? AND character_id=?
                   )""",
                (memory.memory_id, actor_id, at.isoformat(), memory.model_dump_json(),
                 world_id, actor_id),
            )
        self.observations_recorded += cursor.rowcount

    def expects_shortage(self, world_id: str, actor_id: str, location_id: str, day: int) -> bool:
        """Two observations in the preceding three days justify a local reserve."""
        if day < 2:
            return False
        memory_ids = [
            self._memory_id(world_id, actor_id, location_id, day - offset)
            for offset in (1, 2, 3)
        ]
        with self.store._connect() as connection:
            count = connection.execute(
                """SELECT COUNT(*) FROM character_memories
                   WHERE character_id=? AND memory_id IN (?, ?, ?)""",
                (actor_id, *memory_ids),
            ).fetchone()[0]
        return count >= 2

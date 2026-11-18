"""Read-only, fail-closed calendar gate for opt-in 30-day offline studies.

Not a second world scheduler. All virtual time must come from committed Core
actions. Evidence is an observer receipt, never an authoritative state write.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.domain.models import CharacterState, WorldState
from app.persistence.sqlite_store import SQLiteStore


STUDY_START_UTC = datetime(2035, 1, 1, tzinfo=timezone.utc)
STUDY_DAYS = 30
DAY_SECONDS = 86400
STUDY_RESIDENTS = tuple(f"resident-{index:03d}" for index in range(12))
RECEIPT_PROTOCOL = "ace-strict-persisted-clock-v2"
RESEARCH_REJECTION_TICK_SECONDS = 60


def _sha256_json(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def _event_prefix_hashes(connection, world_id: str) -> list[str]:
    """Digest each insertion-order prefix without exporting event payloads.

    A checkpoint binds to events that existed at observation time. This is
    history-integrity evidence, not a replayable world/body state log.
    """
    digest = hashlib.sha256(b"ace-strict-clock-events-v2\\n")
    prefixes = [digest.hexdigest()]
    rows = connection.execute(
        """SELECT event_id, occurred_at, event_type, event_json FROM world_events
           WHERE world_id=? ORDER BY rowid""", (world_id,),
    )
    for row in rows:
        record = [row[key] for key in ("event_id", "occurred_at", "event_type", "event_json")]
        digest.update(json.dumps(record, separators=(",", ":")).encode("utf-8"))
        digest.update(b"\\n")
        prefixes.append(digest.hexdigest())
    return prefixes


def _valid_digest(value: object) -> bool:
    return isinstance(value, str) and len(value) == 64 and all(
        character in "0123456789abcdef" for character in value
    )


class StudyClockBlocked(RuntimeError):
    """Study evidence cannot certify the requested virtual-day interval."""

    def __init__(self, code: str, detail: str):
        self.code = code
        super().__init__(f"{code}: {detail}")


@dataclass(frozen=True)
class PersistedClockFrame:
    world_id: str
    persisted_at: str
    simulation_tick: int
    elapsed_seconds: int
    population_ids: list[str]
    body_age_days: dict[str, float]
    body_sha256: str
    world_sha256: str
    events_count: int
    events_sha256: str


class StrictStudyClock:
    """Read consistent persisted snapshots and refuse missing/misaligned days.

    No action proposal, direct time update, needs update or SQLite schema write.
    Optional evidence_path stores *observer-only* checkpoints outside SQLite.
    Existing evidence can be reopened only at its exact last persisted frame.
    """

    def __init__(
        self, store: SQLiteStore, world_id: str, *,
        evidence_path: Path | None = None,
        start: datetime = STUDY_START_UTC,
        days: int = STUDY_DAYS,
    ):
        if not world_id or type(days) is not int or days != STUDY_DAYS:
            raise ValueError("Strict study requires one world and exactly 30 days.")
        if (not isinstance(start, datetime) or start.tzinfo is None
                or start.utcoffset() != timedelta(0)):
            raise ValueError("Strict study start must be explicit UTC.")
        if start != STUDY_START_UTC:
            raise ValueError("Strict study epoch is fixed at 2035-01-01T00:00:00Z.")
        self.store = store
        self.world_id = world_id
        self.start = start
        self.end = start + timedelta(days=days)
        self.evidence_path = Path(evidence_path) if evidence_path is not None else None
        self.checkpoints: list[dict] = []
        self.blocked: dict | None = None
        if self.evidence_path is not None and self.evidence_path.exists():
            try:
                proof = json.loads(self.evidence_path.read_text(encoding="utf-8"))
            except (ValueError, UnicodeError) as exc:
                raise StudyClockBlocked("untrusted_receipt", "Observer receipt is not valid JSON.") from exc
            if not isinstance(proof, dict) or proof.get("protocol") != RECEIPT_PROTOCOL:
                raise StudyClockBlocked(
                    "untrusted_receipt", "Only v2 receipts can be reopened; retain legacy v1 separately.",
                )
            if (proof.get("world_id") != world_id
                    or proof.get("start_utc") != self.start.isoformat()
                    or proof.get("exclusive_end_utc") != self.end.isoformat()
                    or type(proof.get("days")) is not int or proof["days"] != STUDY_DAYS
                    or proof.get("blocked") is not None):
                raise StudyClockBlocked("untrusted_receipt", "Prior evidence belongs to a different or blocked study.")
            checkpoints = proof.get("checkpoints")
            if not isinstance(checkpoints, list) or len(checkpoints) > STUDY_DAYS * 2:
                raise StudyClockBlocked("untrusted_receipt", "Checkpoint count or structure is invalid.")
            for index, entry in enumerate(checkpoints):
                if not isinstance(entry, dict):
                    raise StudyClockBlocked("untrusted_receipt", "Checkpoint must be a record.")
                day, phase = divmod(index, 2)
                elapsed = (day + phase) * DAY_SECONDS
                frame = entry.get("frame")
                if (entry.get("day") != day
                        or entry.get("phase") != ("end" if phase else "start")
                        or not isinstance(frame, dict)
                        or set(frame) != set(PersistedClockFrame.__dataclass_fields__)
                        or frame.get("world_id") != world_id
                        or type(frame.get("elapsed_seconds")) is not int
                        or frame["elapsed_seconds"] != elapsed
                        or frame.get("persisted_at") != (self.start + timedelta(seconds=elapsed)).isoformat()
                        or frame.get("population_ids") != list(STUDY_RESIDENTS)
                        or not isinstance(frame.get("body_age_days"), dict)
                        or set(frame["body_age_days"]) != set(STUDY_RESIDENTS)
                        or type(frame.get("simulation_tick")) is not int
                        or frame["simulation_tick"] < 0
                        or type(frame.get("events_count")) is not int
                        or frame["events_count"] < 0
                        or not all(_valid_digest(frame.get(key)) for key in
                                   ("body_sha256", "world_sha256", "events_sha256"))
                        or not _valid_digest(entry.get("chain_sha256"))):
                    raise StudyClockBlocked("untrusted_receipt", "Observer checkpoint has a gap or invalid frame.")
                if index and (frame["simulation_tick"] < checkpoints[index-1]["frame"]["simulation_tick"]
                              or frame["events_count"] < checkpoints[index-1]["frame"]["events_count"]):
                    raise StudyClockBlocked("untrusted_receipt", "Checkpoint tick/event history regressed.")
            self.checkpoints = checkpoints
            self._verify_history()
            if self.checkpoints:
                last = self.checkpoints[-1]["frame"]
                if asdict(self.read()) != last:
                    raise StudyClockBlocked("receipt_gap", "Persisted state changed after last observer checkpoint.")

    def _receipt_root(self) -> str:
        return _sha256_json([RECEIPT_PROTOCOL, self.world_id, self.start.isoformat(), self.end.isoformat()])

    def _checkpoint_hash(self, previous: str, entry: dict) -> str:
        return _sha256_json({
            "previous": previous, "day": entry["day"], "phase": entry["phase"],
            "frame": entry["frame"],
        })

    def _verify_history(self) -> None:
        """Recheck every receipt link and its historical SQLite event prefix."""
        with self.store._connect() as connection:
            connection.execute("BEGIN")
            prefixes = _event_prefix_hashes(connection, self.world_id)
        previous = self._receipt_root()
        for entry in self.checkpoints:
            frame = entry["frame"]
            count = frame["events_count"]
            if count >= len(prefixes) or prefixes[count] != frame["events_sha256"]:
                raise StudyClockBlocked(
                    "untrusted_receipt", "Persisted authoritative event prefix differs from checkpoint history.",
                )
            current = self._checkpoint_hash(previous, entry)
            if current != entry["chain_sha256"]:
                raise StudyClockBlocked(
                    "untrusted_receipt", "Historical checkpoint frame/hash chain was modified.",
                )
            previous = current

    def _write_receipt(self) -> None:
        if self.evidence_path is None:
            return
        payload = {
            "protocol": RECEIPT_PROTOCOL,
            "world_id": self.world_id,
            "start_utc": self.start.isoformat(),
            "exclusive_end_utc": self.end.isoformat(),
            "days": STUDY_DAYS,
            "checkpoints": self.checkpoints,
            "blocked": self.blocked,
            "certified": self.blocked is None and len(self.checkpoints) == STUDY_DAYS * 2
                         and self.checkpoints[-1]["phase"] == "end",
            "limitations": "Checks persisted boundaries and complete bodies; not an event-sourced proof of every intermediate action.",
        }
        path = self.evidence_path
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name(path.name + ".tmp")
        temporary.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
        temporary.replace(path)

    def _block(self, code: str, detail: str) -> None:
        self.blocked = {"code": code, "detail": detail}
        self._write_receipt()
        raise StudyClockBlocked(code, detail)

    def read(self, expected_world: WorldState | None = None) -> PersistedClockFrame:
        """One SQLite read transaction; no in-memory time is trusted as evidence."""
        with self.store._connect() as connection:
            connection.execute("BEGIN")
            row = connection.execute(
                "SELECT state_json FROM world_snapshots WHERE world_id=?",
                (self.world_id,),
            ).fetchone()
            if row is None:
                raise StudyClockBlocked("world_missing", "Persisted world snapshot is absent.")
            persisted = WorldState.model_validate_json(row["state_json"])
            rows = connection.execute(
                """SELECT character_id, state_json FROM character_snapshots
                   WHERE world_id=? ORDER BY character_id""",
                (self.world_id,),
            ).fetchall()
            if tuple(row["character_id"] for row in rows) != STUDY_RESIDENTS:
                raise StudyClockBlocked("population_mismatch", "Expected exactly the same twelve persisted residents.")
            population = [CharacterState.model_validate_json(row["state_json"]) for row in rows]
            if any(person.world_id != self.world_id
                   or person.character_id != resident_id
                   for person, resident_id in zip(population, STUDY_RESIDENTS)):
                raise StudyClockBlocked("population_mismatch", "Persisted resident world/ID does not match row.")
            event_hashes = _event_prefix_hashes(connection, self.world_id)
        if expected_world is not None and (
            expected_world.world_id != self.world_id
            or expected_world != persisted
        ):
            raise StudyClockBlocked("stale_world", "In-memory world differs from persisted snapshot.")
        instant = persisted.simulation_time
        if instant.utcoffset() != timedelta(0):
            raise StudyClockBlocked("invalid_timezone", "Persisted virtual clock must be UTC.")
        elapsed = (instant - self.start).total_seconds()
        if not elapsed.is_integer():
            raise StudyClockBlocked("fractional_clock", "Virtual time must have integer-second precision.")
        return PersistedClockFrame(
            world_id=self.world_id,
            persisted_at=instant.isoformat(),
            simulation_tick=persisted.simulation_tick,
            elapsed_seconds=int(elapsed),
            population_ids=list(STUDY_RESIDENTS),
            body_age_days={person.character_id: person.body.age_days for person in population},
            body_sha256=hashlib.sha256(
                json.dumps(
                    [person.body.model_dump(mode="json") for person in population],
                    sort_keys=True, separators=(",", ":"),
                ).encode("utf-8")
            ).hexdigest(),
            world_sha256=hashlib.sha256(persisted.model_dump_json().encode("utf-8")).hexdigest(),
            events_count=len(event_hashes) - 1,
            events_sha256=event_hashes[-1],
        )

    def require_rejection_tick_contract(self, world: WorldState) -> None:
        """V3 uses 60s valid denials; refuse a different configured Core tick."""
        try:
            self.read(world)
        except StudyClockBlocked as exc:
            self._block(exc.code, str(exc))
        if world.tick_duration_seconds != RESEARCH_REJECTION_TICK_SECONDS:
            self._block(
                "rejection_tick_mismatch",
                f"Research v3 expects a {RESEARCH_REJECTION_TICK_SECONDS}s committed denial; "
                f"this world uses {world.tick_duration_seconds}s. No clock or body rewrite is permitted.",
            )

    def preflight_seconds(self, day: int, seconds: int, world: WorldState) -> None:
        """Conservative action-window check; does not authorize an action."""
        if type(seconds) is not int or seconds <= 0:
            self._block("invalid_duration", "Preflight duration must be positive integer seconds.")
        if type(day) is not int or not 0 <= day < STUDY_DAYS:
            self._block("invalid_day", "Day index is outside the strict 30-day horizon.")
        try:
            frame = self.read(world)
        except StudyClockBlocked as exc:
            self._block(exc.code, str(exc))
        low, high = day * DAY_SECONDS, (day + 1) * DAY_SECONDS
        if not low <= frame.elapsed_seconds < high:
            self._block("skipped_or_early_day", "Action starts outside the requested virtual day.")
        if frame.elapsed_seconds + seconds > STUDY_DAYS * DAY_SECONDS:
            self._block("horizon_overflow", "Proposed action exceeds the exclusive 30-day cutoff.")
        if frame.elapsed_seconds + seconds > high:
            self._block("cross_day_action", "Proposed interval crosses the next virtual-day boundary.")

    def require_fully_charged_day(
        self, day: int, already_elapsed_seconds: int, world: WorldState,
    ) -> None:
        """Reject legacy daily needs catch-up over seconds absent from the clock.

        A strict study must not bill 12 residents for an imaginary remainder.
        Reaching the boundary is necessary, not sufficient proof of every
        intermediate action/body debit; the Core step remains authoritative.
        """
        if type(already_elapsed_seconds) is not int or already_elapsed_seconds != DAY_SECONDS:
            self._block(
                "unearned_physiology",
                f"Day {day} has {already_elapsed_seconds} s of already elapsed time, "
                "not 86400 committed seconds; daily needs catch-up is forbidden.",
            )
        frame = self.read(world)
        if frame.elapsed_seconds != (day + 1) * DAY_SECONDS:
            self._block("needs_clock_mismatch", "Full-day needs require the persisted day-end boundary.")

    def checkpoint(self, day: int, phase: str, world: WorldState) -> PersistedClockFrame:
        if type(day) is not int or not 0 <= day < STUDY_DAYS or phase not in ("start", "end"):
            self._block("invalid_checkpoint", "Expected a day 0..29 start or end.")
        try:
            frame = self.read(world)
        except StudyClockBlocked as exc:
            self._block(exc.code, str(exc))
        expected = (day + (phase == "end")) * DAY_SECONDS
        if frame.elapsed_seconds != expected:
            reason = ("late_or_overflow" if frame.elapsed_seconds > expected
                      else "missing_authoritative_time")
            self._block(reason, f"{phase} day {day} expected {expected} s; persisted {frame.elapsed_seconds} s.")
        expected_index = 2 * day + (phase == "end")
        if expected_index > len(self.checkpoints):
            self._block("checkpoint_gap", "Missing preceding day-boundary evidence.")
        previous = (self.checkpoints[expected_index - 1]["chain_sha256"]
                    if expected_index else self._receipt_root())
        entry = {"day": day, "phase": phase, "frame": asdict(frame)}
        entry["chain_sha256"] = self._checkpoint_hash(previous, entry)
        if expected_index < len(self.checkpoints):
            if self.checkpoints[expected_index] != entry:
                self._block("checkpoint_reentry_conflict", "Checkpoint replay has different persisted state.")
            return frame
        self.checkpoints.append(entry)
        self._write_receipt()
        return frame

    def certify(self, world: WorldState) -> dict:
        if len(self.checkpoints) != STUDY_DAYS * 2 or self.blocked is not None:
            self._block("incomplete_horizon", "Thirty complete persisted day windows are required.")
        try:
            self._verify_history()
        except StudyClockBlocked as exc:
            self._block(exc.code, str(exc))
        if self.evidence_path is not None:
            try:
                saved = json.loads(self.evidence_path.read_text(encoding="utf-8"))
            except (OSError, ValueError, UnicodeError) as exc:
                self._block("untrusted_receipt", f"Observer evidence missing or unreadable: {exc}")
            if not isinstance(saved, dict) or saved.get("checkpoints") != self.checkpoints:
                self._block("untrusted_receipt", "Observer evidence differs from checked history.")
        frame = self.read(world)
        if frame.elapsed_seconds != STUDY_DAYS * DAY_SECONDS:
            self._block("wrong_horizon", "Persisted clock is not at the exclusive end instant.")
        if asdict(frame) != self.checkpoints[-1]["frame"]:
            self._block("checkpoint_reentry_conflict", "Persisted end state differs from final boundary evidence.")
        return {
            "status": "strict_boundary_evidence_complete",
            "start_utc": self.start.isoformat(), "exclusive_end_utc": self.end.isoformat(),
            "persisted_elapsed_seconds": frame.elapsed_seconds,
            "resident_count": len(frame.population_ids),
            "checkpoints": len(self.checkpoints),
            "scope": "read-only persisted boundary audit; not event sourcing",
        }

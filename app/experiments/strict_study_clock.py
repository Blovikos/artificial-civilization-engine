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
        if start.tzinfo is None or start.utcoffset() != timedelta(0):
            raise ValueError("Strict study start must be explicit UTC.")
        self.store = store
        self.world_id = world_id
        self.start = start
        self.end = start + timedelta(days=days)
        self.evidence_path = Path(evidence_path) if evidence_path is not None else None
        self.checkpoints: list[dict] = []
        self.blocked: dict | None = None
        if self.evidence_path is not None and self.evidence_path.exists():
            proof = json.loads(self.evidence_path.read_text(encoding="utf-8"))
            if (proof.get("world_id") != world_id
                    or proof.get("start_utc") != self.start.isoformat()
                    or proof.get("exclusive_end_utc") != self.end.isoformat()
                    or proof.get("blocked") is not None):
                raise StudyClockBlocked("untrusted_receipt", "Prior evidence belongs to a different or blocked study.")
            checkpoints = proof.get("checkpoints")
            if not isinstance(checkpoints, list) or len(checkpoints) > STUDY_DAYS * 2:
                raise StudyClockBlocked("untrusted_receipt", "Checkpoint count or structure is invalid.")
            for index, entry in enumerate(checkpoints):
                if not isinstance(entry, dict):
                    raise StudyClockBlocked("untrusted_receipt", "Checkpoint must be a record.")
                day, phase = divmod(index, 2)
                frame = entry.get("frame")
                if (entry.get("day") != day
                        or entry.get("phase") != ("end" if phase else "start")
                        or not isinstance(frame, dict)
                        or frame.get("world_id") != world_id
                        or frame.get("elapsed_seconds") != (day + phase) * DAY_SECONDS
                        or frame.get("population_ids") != list(STUDY_RESIDENTS)
                        or set(frame.get("body_age_days", {})) != set(STUDY_RESIDENTS)
                        or not isinstance(frame.get("simulation_tick"), int)):
                    raise StudyClockBlocked("untrusted_receipt", "Observer checkpoint has a gap or invalid population.")
            self.checkpoints = checkpoints
            if self.checkpoints:
                last = self.checkpoints[-1]["frame"]
                if asdict(self.read()) != last:
                    raise StudyClockBlocked("receipt_gap", "Persisted state changed after last observer checkpoint.")

    def _write_receipt(self) -> None:
        if self.evidence_path is None:
            return
        payload = {
            "protocol": "ace-strict-persisted-clock-v1",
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
        entry = {"day": day, "phase": phase, "frame": asdict(frame)}
        if expected_index < len(self.checkpoints):
            if self.checkpoints[expected_index] != entry:
                self._block("checkpoint_reentry_conflict", "Checkpoint replay has different persisted state.")
            return frame
        if expected_index != len(self.checkpoints):
            self._block("checkpoint_gap", "Missing preceding day-boundary evidence.")
        self.checkpoints.append(entry)
        self._write_receipt()
        return frame

    def certify(self, world: WorldState) -> dict:
        if len(self.checkpoints) != STUDY_DAYS * 2 or self.blocked is not None:
            self._block("incomplete_horizon", "Thirty complete persisted day windows are required.")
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

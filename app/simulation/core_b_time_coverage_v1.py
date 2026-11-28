"""Read-only, fail-closed coverage witness for signed production B (#217).

This does NOT advance time, repair historical legacy hunger snapshots, or
translate an observer event into physical evidence. Biology owns the laws.
The certificate is limited to a contiguous signed livelihood-B segment.
"""
from __future__ import annotations

from contextlib import nullcontext
import sqlite3

from app.simulation.core_b_audit_snapshot_v1 import validate_borrowed_audit_snapshot_v1

from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json

from app.domain.models import CharacterState, WorldState
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.causal_time import V3_RESIDENTS, V3_END_UTC, _body_hash, _utc_second
from app.simulation.physical_time_v1 import PHYSICAL_TIME_CONTRACT_V1, PhysicalTimeCarryV1
from app.simulation.b_livelihood_horizon_v1 import (
    B_HORIZON_PROPERTY_V1, authoritative_b_horizon_end_v1,
)


B_TIME_COVERAGE_CONTRACT_V1 = "core.b_physical_time_coverage.v1"
_REQUIRED = frozenset({
    "world_snapshots", "character_snapshots", "core_activity_schema_v1",
    "core_activity_livelihood_enrollments_v1", "core_activity_boundaries_v1",
    "core_activity_physical_receipts_v1", "core_activity_physical_carry_v1",
    "core_activity_day_snapshots_v1", "core_activity_events_v1",
})


class BTimeCoverageBlocked(ValueError):
    """Available persisted evidence cannot support a per-body time claim."""


def _require(condition: bool, reason: str) -> None:
    if not condition:
        raise BTimeCoverageBlocked(reason)


def _utc(raw: object) -> datetime:
    try:
        value = datetime.fromisoformat(raw) if isinstance(raw, str) else None
    except ValueError as exc:
        raise BTimeCoverageBlocked("Invalid receipt UTC") from exc
    _require(_utc_second(value), "Invalid or non-UTC receipt instant")
    return value


def _sha(raw: str) -> str:
    return sha256(raw.encode("utf-8")).hexdigest()


def _json(raw: str) -> dict:
    try:
        obj = json.loads(raw)
    except (ValueError, TypeError) as exc:
        raise BTimeCoverageBlocked("Invalid persisted receipt JSON") from exc
    _require(isinstance(obj, dict), "Receipt must be an object")
    return obj


def certify_b_physical_time_v1(
    store: SQLiteStore, world_id: str, *, required_days: int | None = None,
    connection: sqlite3.Connection | None = None,
) -> dict:
    """Verify 12 uninterrupted individual physical intervals in ONE read txn.

    Starts at an explicitly signed livelihood enrollment, not a nominal
    experiment day count. A previous paid-B segment must be certified under
    its own contract; mixed pre-enrollment history fails closed. This returns
    an observation, NEVER a new authority to debit bodies or advance clocks.
    """
    _require(isinstance(world_id, str) and bool(world_id), "World ID required")
    _require(required_days is None or (
        type(required_days) is int and 0 <= required_days <= 90
    ), "Unsupported required-days horizon (B D30/D90 only)")
    # Integration may pass an already active, read-only snapshot transaction.
    # Do not begin, commit or close a connection owned by the caller.
    with (store._connect() if connection is None else nullcontext(connection)) as c:
        if connection is None:
            c.execute("BEGIN")  # standalone coherent SQLite snapshot
        else:
            validate_borrowed_audit_snapshot_v1(store, c, BTimeCoverageBlocked)
        tables = {r["name"] for r in c.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )}
        _require(_REQUIRED <= tables, "Missing authoritative B evidence schema")
        wrow = c.execute(
            "SELECT state_json FROM world_snapshots WHERE world_id=?", (world_id,),
        ).fetchone()
        _require(wrow is not None, "Persisted world absent")
        world = WorldState.model_validate_json(wrow["state_json"])
        _require(world.world_id == world_id and _utc_second(world.simulation_time),
                 "Untrusted persisted world clock")
        _require(world.properties.get("core_resident_activity_lifecycle_v1") == 1
                 and type(world.properties.get("core_resident_activity_lifecycle_v1")) is int
                 and world.properties.get("core_resident_livelihood_dispatcher_v1") == 1
                 and type(world.properties.get("core_resident_livelihood_dispatcher_v1")) is int
                 and world.properties.get("core_activity_physical_contract_v1")
                 == PHYSICAL_TIME_CONTRACT_V1,
                 "Not signed production livelihood-B; legacy/RC3 excluded")
        try:
            signed_end_utc = authoritative_b_horizon_end_v1(c, world)
        except ValueError as exc:
            raise BTimeCoverageBlocked("Unsigned or downgraded B90 horizon") from exc
        _require(world.simulation_time <= signed_end_utc,
                 "B clock outside persisted signed horizon")
        for table in ("core_v3_day_evidence_enrollment_v1",
                      "core_v3_day_evidence_obligation_v1"):
            if table in tables:
                _require(c.execute(
                    f"SELECT 1 FROM {table} WHERE world_id=? LIMIT 1",
                    (world_id,),
                ).fetchone() is None, "Mixed RC3/B authoritative writers")
        _require(world.properties.get("research_v3_core_idle_v1") is None,
                 "Mixed serial v3/B world clock")
        schema = c.execute(
            "SELECT version FROM core_activity_schema_v1 WHERE world_id=?",
            (world_id,),
        ).fetchone()
        _require(schema is not None and schema["version"] == 1,
                 "Unknown or absent lifecycle schema")
        enrollment = c.execute(
            "SELECT * FROM core_activity_livelihood_enrollments_v1 WHERE world_id=?",
            (world_id,),
        ).fetchone()
        _require(enrollment is not None and enrollment["version"] == 1
                 and enrollment["origin"] in ("fresh", "signed_paid_b")
                 and enrollment["to_resource"] ==
                 world.properties.get("core_activity_resource_contract_v1"),
                 "Absent or inconsistent signed livelihood enrollment")
        start = _utc(enrollment["at_utc"])
        _require(start <= world.simulation_time, "Enrollment after persisted head")

        people_rows = c.execute(
            "SELECT character_id,state_json FROM character_snapshots "
            "WHERE world_id=? ORDER BY character_id", (world_id,),
        ).fetchall()
        _require(len(people_rows) == 12 and
                 {r["character_id"] for r in people_rows} == V3_RESIDENTS,
                 "Incomplete persisted twelve-body population")
        population = [CharacterState.model_validate_json(r["state_json"])
                      for r in people_rows]
        _require(all(p.world_id == world_id and
                     p.character_id == r["character_id"]
                     for p, r in zip(population, people_rows)),
                 "Foreign/mismatched resident identity")
        carries = c.execute(
            "SELECT actor_id,contract_version,carry_json,body_snapshot_sha256 "
            "FROM core_activity_physical_carry_v1 WHERE world_id=?", (world_id,),
        ).fetchall()
        _require(len(carries) == 12 and
                 {r["actor_id"] for r in carries} == V3_RESIDENTS,
                 "Incomplete signed physical carries")
        by_actor = {p.character_id: p for p in population}
        for row in carries:
            _require(row["contract_version"] == PHYSICAL_TIME_CONTRACT_V1,
                     "Unknown Biology carry contract")
            try:
                PhysicalTimeCarryV1.model_validate_json(row["carry_json"])
            except ValueError as exc:
                raise BTimeCoverageBlocked("Invalid persisted Biology carry") from exc
            _require(row["body_snapshot_sha256"] ==
                     _sha(by_actor[row["actor_id"]].model_dump_json()),
                     "Persisted body/carry CAS mismatch")

        boundary_rows = c.execute(
            "SELECT boundary_id,fingerprint,receipt_json FROM core_activity_boundaries_v1 "
            "WHERE world_id=?", (world_id,),
        ).fetchall()
        boundaries = [(_json(r["receipt_json"]), r) for r in boundary_rows]
        boundaries.sort(key=lambda pair: pair[0].get("start_utc", ""))
        physical_rows = c.execute(
            "SELECT boundary_id,actor_id,receipt_json FROM "
            "core_activity_physical_receipts_v1 WHERE world_id=?",
            (world_id,),
        ).fetchall()
        _require(len(physical_rows) == len(boundaries) * 12,
                 "Missing, extra or orphan resident physical receipts")
        receipt_lookup = {}
        for r in physical_rows:
            key = (r["boundary_id"], r["actor_id"])
            _require(key not in receipt_lookup, "Duplicate physical actor/interval")
            receipt_lookup[key] = _json(r["receipt_json"])

        cursor, tick = start, None
        seconds = {actor_id: 0 for actor_id in sorted(V3_RESIDENTS)}
        day_boundaries: dict[str, str] = {}
        for b, row in boundaries:
            bid = row["boundary_id"]
            beginning, ending = _utc(b.get("start_utc")), _utc(b.get("end_utc"))
            elapsed = int((ending - beginning).total_seconds())
            _require(b.get("version") == 1 and b.get("world_id") == world_id
                     and b.get("boundary_id") == bid
                     and b.get("fingerprint") == row["fingerprint"]
                     and beginning == cursor and ending > beginning
                     and b.get("elapsed_seconds") == elapsed
                     and ending <= signed_end_utc,
                     "Gap, overlap, future, or modified B boundary")
            tomorrow = datetime.combine(
                beginning.date() + timedelta(days=1),
                datetime.min.time(), tzinfo=timezone.utc,
            )
            _require(ending <= tomorrow, "Interval silently crossed a day checkpoint")
            old_tick, new_tick = b.get("old_tick"), b.get("new_tick")
            _require(type(old_tick) is int and type(new_tick) is int
                     and new_tick == old_tick + 1
                     and (tick is None or old_tick == tick),
                     "Nonconsecutive authoritative B tick")
            event = c.execute(
                "SELECT at_utc,kind,cause_id,event_json FROM core_activity_events_v1 "
                "WHERE world_id=? AND event_id=?", (world_id, b.get("event_id")),
            ).fetchone()
            _require(event is not None and event["at_utc"] == ending.isoformat()
                     and event["kind"] == "activity.boundary"
                     and event["cause_id"] == bid, "Missing causal Core event")
            event_body = _json(event["event_json"])
            details = event_body.get("details")
            _require(event_body.get("world_id") == world_id
                     and event_body.get("event_id") == b.get("event_id")
                     and event_body.get("cause_id") == bid
                     and event_body.get("kind") == "activity.boundary"
                     and event_body.get("at_utc") == ending.isoformat()
                     and isinstance(details, dict)
                     and details.get("start") == beginning.isoformat()
                     and details.get("end") == ending.isoformat()
                     and details.get("elapsed_seconds") == elapsed,
                     "Core event JSON disagrees with committed interval")
            ids = set()
            for actor_id in sorted(V3_RESIDENTS):
                receipt = receipt_lookup.get((bid, actor_id))
                _require(receipt is not None, "Missing per-body physical interval")
                rid = "biology:interval:" + _sha(
                    world_id + ":" + bid + ":" + actor_id
                )
                _require(receipt.get("world_id") == world_id
                         and receipt.get("actor_id") == actor_id
                         and receipt.get("boundary_id") == bid
                         and receipt.get("receipt_id") == rid
                         and receipt.get("contract_version") == PHYSICAL_TIME_CONTRACT_V1
                         and _utc(receipt.get("from_utc")) == beginning
                         and _utc(receipt.get("to_utc")) == ending
                         and receipt.get("elapsed_seconds") == elapsed,
                         "Missing, mismatched or forged physical range")
                for field in ("body_before_sha256", "body_after_sha256"):
                    value = receipt.get(field)
                    _require(isinstance(value, str) and len(value) == 64
                             and all(d in "0123456789abcdef" for d in value),
                             "Invalid physical body digest")
                carry = receipt.get("carry_after")
                _require(isinstance(carry, dict) and
                         carry.get("contract_version") == PHYSICAL_TIME_CONTRACT_V1,
                         "Missing Biology carry version in physical receipt")
                try:
                    PhysicalTimeCarryV1.model_validate(carry)
                except ValueError as exc:
                    raise BTimeCoverageBlocked("Invalid physical receipt carry") from exc
                ids.add(rid)
                seconds[actor_id] += elapsed
            _require(set(b.get("physical_receipt_ids", ())) == ids
                     and len(b.get("physical_receipt_ids", ())) == 12,
                     "Boundary not bound to twelve signed Biology receipts")
            if ending == tomorrow:
                day_boundaries[ending.isoformat()] = b.get("after_body_sha256")
            cursor, tick = ending, new_tick

        _require(cursor == world.simulation_time
                 and (tick is None or tick == world.simulation_tick),
                 "Authoritative head does not match complete receipt chain")
        saved_days = c.execute(
            "SELECT day_end_utc,actor_id,state_json "
            "FROM core_activity_day_snapshots_v1 WHERE world_id=?",
            (world_id,),
        ).fetchall()
        _require(len(saved_days) == len(day_boundaries) * 12,
                 "Missing, duplicate or invented day-end bodies")
        per_day = {}
        for row in saved_days:
            per_day.setdefault(row["day_end_utc"], []).append(row)
        _require(set(per_day) == set(day_boundaries),
                 "Unproven day-end timestamp")
        for at, rows in per_day.items():
            _require(len(rows) == 12 and
                     {r["actor_id"] for r in rows} == V3_RESIDENTS,
                     "Incomplete day-end resident checkpoint")
            persisted = [CharacterState.model_validate_json(r["state_json"])
                         for r in sorted(rows, key=lambda r: r["actor_id"])]
            _require(all(p.world_id == world_id and
                         p.character_id == r["actor_id"]
                         for p, r in zip(persisted, sorted(rows, key=lambda r: r["actor_id"]))),
                     "Foreign day-end resident")
            _require(_body_hash(persisted) == day_boundaries[at],
                     "Day-end body checkpoint disagrees with atomic boundary")
        elapsed = int((cursor - start).total_seconds())
        _require(set(seconds.values()) == {elapsed},
                 "Inconsistent resident charged-time totals")
        if required_days is not None:
            _require(elapsed >= required_days * 86400,
                     "Persisted individual UTC coverage shorter than required days")
        return {
            "contract_version": B_TIME_COVERAGE_CONTRACT_V1,
            "world_id": world_id,
            "source_writer": "signed_livelihood_b_v1",
            "horizon_contract": (world.properties.get(B_HORIZON_PROPERTY_V1)
                                 or "signed_b_30_v1"),
            "exclusive_horizon_utc": signed_end_utc.isoformat(),
            "verified_day_end_resident_records": len(saved_days),
            "biology_contract": PHYSICAL_TIME_CONTRACT_V1,
            "from_utc": start.isoformat(), "head_utc": cursor.isoformat(),
            "virtual_days_elapsed": elapsed // 86400,
            "charged_seconds_per_resident": seconds,
            "physical_person_seconds": sum(seconds.values()),
            "boundary_count": len(boundaries),
            "complete_day_end_checkpoints": sorted(day_boundaries),
            "measurement_status": "engineering_only_not_historical_survival",
        }

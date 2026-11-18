"""Authoritative append-only UTC boundary bodies for opted-in Research v3.

Only a Core-held SQLite writer may append these rows.  This is *not* a clock,
observer checkpoint, resident memory, physiological engine or event sourcing.
Existing runs without earlier boundaries must fail closed, never be backfilled.
"""
from __future__ import annotations

from datetime import timedelta
from hashlib import sha256
import json
import sqlite3

from app.domain.models import CharacterState, WorldState
from app.simulation.causal_time import (
    V3_END_UTC, V3_OPT_IN_PROPERTY, V3_RESIDENTS, V3_START_UTC, _utc_second,
    WorldIntervalBlocked,
)

CONTRACT = "ace.v3_resident_day_evidence.v1"
SECONDS_PER_DAY = 86400
DAYS = 30


def _canonical(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _digest(value: object) -> str:
    return sha256(_canonical(value).encode("utf-8")).hexdigest()


def _root(world_id: str) -> str:
    return _digest([CONTRACT, world_id, V3_START_UTC.isoformat()])


def assert_rc3_enrollment(
    connection: sqlite3.Connection, world_id: str, *, required: bool = False,
) -> bool:
    """Read-only, same-connection writer identity check.

    The durable obligation is distinct from the mutable enrollment marker,
    so loss of the latter cannot silently turn an RC3 writer into legacy v3.
    A genuine never-enrolled v3 world may still use its historical path.
    """
    enrollment = connection.execute(
        "SELECT contract_version,start_utc FROM core_v3_day_evidence_enrollment_v1 WHERE world_id=?",
        (world_id,),
    ).fetchone()
    obligation = connection.execute(
        "SELECT contract_version,start_utc FROM core_v3_day_evidence_obligation_v1 WHERE world_id=?",
        (world_id,),
    ).fetchone()
    if enrollment is None or obligation is None:
        # Genuine persisted day evidence is an additional independent proof
        # even for databases created before the obligation migration.
        past = connection.execute(
            "SELECT 1 FROM core_v3_day_boundaries_v1 WHERE world_id=? LIMIT 1",
            (world_id,),
        ).fetchone()
        if enrollment is not None or obligation is not None or past is not None:
            raise WorldIntervalBlocked("RC3 enrollment marker/evidence history obligation missing.")
        if required:
            raise WorldIntervalBlocked("Required RC3 enrollment marker is missing.")
        return False
    if (enrollment["contract_version"] != CONTRACT
            or obligation["contract_version"] != CONTRACT
            or enrollment["start_utc"] != V3_START_UTC.isoformat()
            or obligation["start_utc"] != V3_START_UTC.isoformat()):
        raise WorldIntervalBlocked("Invalid RC3 enrollment evidence marker versions.")
    b_table = connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='core_activity_schema_v1'"
    ).fetchone()
    if b_table is not None and connection.execute(
        "SELECT 1 FROM core_activity_schema_v1 WHERE world_id=?", (world_id,),
    ).fetchone() is not None:
        raise WorldIntervalBlocked("B lifecycle writer excludes RC3 day evidence.")
    return True


def _population(people: list[CharacterState], world_id: str) -> list[CharacterState]:
    ordered = sorted(people, key=lambda person: person.character_id)
    if (len(people) != 12
            or {p.character_id for p in people} != V3_RESIDENTS
            or any(p.world_id != world_id for p in people)):
        raise WorldIntervalBlocked("Day evidence needs exactly 12 residents from this world.")
    return ordered


def _payload(row: sqlite3.Row) -> dict:
    return {
        "contract": CONTRACT,
        "world_id": row["world_id"],
        "day_index": row["day_index"],
        "boundary_utc": row["boundary_utc"],
        "simulation_tick": row["simulation_tick"],
        "world_sha256": row["world_sha256"],
        "population_sha256": row["population_sha256"],
        "previous_sha256": row["previous_sha256"],
        "cause_kind": row["cause_kind"],
        "cause_id": row["cause_id"],
        "event_ids": json.loads(row["event_ids_json"]),
        "domain_receipt_ids": json.loads(row["domain_receipt_ids_json"]),
    }


def _append_boundary(
    connection: sqlite3.Connection, world: WorldState,
    people: list[CharacterState], day_index: int, previous_sha256: str,
    cause_kind: str, cause_id: str, event_ids: tuple[str, ...],
    domain_receipt_ids: tuple[str, ...],
) -> None:
    ordered = _population(people, world.world_id)
    expected = V3_START_UTC + timedelta(days=day_index)
    if (day_index not in range(DAYS + 1) or world.simulation_time != expected
            or not _utc_second(world.simulation_time) or not cause_id):
        raise WorldIntervalBlocked("Boundary evidence requires the exact authoritative UTC head.")
    bodies = [(p.character_id, p.body.model_dump(mode="json")) for p in ordered]
    row = {
        "contract": CONTRACT, "world_id": world.world_id, "day_index": day_index,
        "boundary_utc": expected.isoformat(), "simulation_tick": world.simulation_tick,
        "world_sha256": _digest(world.model_dump(mode="json")),
        "population_sha256": _digest(bodies), "previous_sha256": previous_sha256,
        "cause_kind": cause_kind, "cause_id": cause_id,
        "event_ids": list(event_ids), "domain_receipt_ids": list(domain_receipt_ids),
    }
    boundary_sha256 = _digest(row)
    connection.execute(
        """INSERT INTO core_v3_day_boundaries_v1
           (world_id,day_index,boundary_utc,simulation_tick,world_sha256,
            population_sha256,previous_sha256,boundary_sha256,cause_kind,cause_id,
            event_ids_json,domain_receipt_ids_json)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
        (world.world_id, day_index, row["boundary_utc"], world.simulation_tick,
         row["world_sha256"], row["population_sha256"], previous_sha256,
         boundary_sha256, cause_kind, cause_id, _canonical(row["event_ids"]),
         _canonical(row["domain_receipt_ids"])),
    )
    for resident_id, body in bodies:
        connection.execute(
            """INSERT INTO core_v3_day_bodies_v1
               (world_id,day_index,resident_id,body_json,body_sha256)
               VALUES (?,?,?,?,?)""",
            (world.world_id, day_index, resident_id, _canonical(body), _digest(body)),
        )


def enroll_v3_day_evidence(store, world_id: str) -> None:
    """Enroll a fresh dispatcher world without writing clock, bodies or events.

    Generic v3 engine tests and historical non-dispatcher worlds are not
    silently upgraded to an RC3 history obligation. Reopen is idempotent.
    """
    with store._connect() as connection:
        connection.execute("BEGIN IMMEDIATE")
        row = connection.execute(
            "SELECT state_json FROM world_snapshots WHERE world_id=?", (world_id,),
        ).fetchone()
        if row is None:
            raise WorldIntervalBlocked("Cannot enroll an absent study world.")
        world = WorldState.model_validate_json(row["state_json"])
        if world.properties.get(V3_OPT_IN_PROPERTY) is not True:
            raise WorldIntervalBlocked("Only Core-authoritative v3 worlds may enroll.")
        # B and serial RC3 have distinct exclusive authoritative writers.
        b_marker = connection.execute("""
            SELECT 1 FROM sqlite_master WHERE type='table'
            AND name='core_activity_schema_v1'
        """).fetchone()
        if ("core_resident_activity_lifecycle_v1" in world.properties
                or (b_marker is not None and connection.execute(
                    "SELECT 1 FROM core_activity_schema_v1 WHERE world_id=?",
                    (world_id,),
                ).fetchone() is not None)):
            raise WorldIntervalBlocked("B lifecycle writer excludes RC3 day evidence.")
        current = connection.execute(
            """SELECT contract_version FROM core_v3_day_evidence_enrollment_v1
               WHERE world_id=?""", (world_id,),
        ).fetchone()
        obligation = connection.execute(
            "SELECT contract_version,start_utc FROM core_v3_day_evidence_obligation_v1 WHERE world_id=?",
            (world_id,),
        ).fetchone()
        if current is not None:
            assert_rc3_enrollment(connection, world_id, required=True)
            return
        if obligation is not None or connection.execute(
            "SELECT 1 FROM core_v3_day_boundaries_v1 WHERE world_id=? LIMIT 1",
            (world_id,),
        ).fetchone() is not None:
            raise WorldIntervalBlocked("Missing RC3 enrollment marker with durable evidence obligation.")
        if world.simulation_time != V3_START_UTC or world.simulation_tick != 0:
            raise WorldIntervalBlocked("Cannot enroll an elapsed world without historical day bodies.")
        people = connection.execute(
            "SELECT character_id FROM character_snapshots WHERE world_id=?", (world_id,),
        ).fetchall()
        if len(people) != 12 or {p["character_id"] for p in people} != V3_RESIDENTS:
            raise WorldIntervalBlocked("Only the complete opening population can be enrolled.")
        plan = connection.execute(
            "SELECT 1 FROM v3_economic_slot_plan WHERE world_id=? LIMIT 1", (world_id,),
        ).fetchone()
        if plan is None:
            raise WorldIntervalBlocked("Enrollment requires the immutable dispatcher plan.")
        connection.execute(
            """INSERT INTO core_v3_day_evidence_enrollment_v1
               (world_id,contract_version,start_utc) VALUES(?,?,?)""",
            (world_id, CONTRACT, V3_START_UTC.isoformat()),
        )
        connection.execute(
            """INSERT INTO core_v3_day_evidence_obligation_v1
               (world_id,contract_version,start_utc) VALUES(?,?,?)""",
            (world_id, CONTRACT, V3_START_UTC.isoformat()),
        )


def record_v3_boundary_transition(
    connection: sqlite3.Connection, *, before_world: WorldState,
    after_world: WorldState, before_people: list[CharacterState],
    after_people: list[CharacterState], cause_kind: str, cause_id: str,
    event_ids: tuple[str, ...] = (), domain_receipt_ids: tuple[str, ...] = (),
) -> None:
    """Append exact boundary rows *inside* a validated action/interval transaction.

    The caller owns full 12-person CAS and all body/time/domain settlement.
    This helper never modifies world, body, financial or event state.
    """
    if not assert_rc3_enrollment(connection, before_world.world_id):
        return
    if (before_world.properties.get(V3_OPT_IN_PROPERTY) is not True
            or "core_resident_activity_lifecycle_v1" in before_world.properties):
        raise WorldIntervalBlocked("Invalid enrolled v3 evidence writer contract.")
    if (not connection.in_transaction or before_world.world_id != after_world.world_id
            or after_world.properties.get(V3_OPT_IN_PROPERTY) is not True
            or not _utc_second(before_world.simulation_time)
            or not _utc_second(after_world.simulation_time)
            or not V3_START_UTC <= before_world.simulation_time < V3_END_UTC
            or not before_world.simulation_time < after_world.simulation_time <= V3_END_UTC
            or after_world.simulation_tick != before_world.simulation_tick + 1
            or cause_kind not in ("action", "quiet") or not cause_id
            or any(not isinstance(x, str) or not x for x in
                   (*event_ids, *domain_receipt_ids))):
        raise WorldIntervalBlocked("Invalid authoritative transition for v3 day evidence.")
    _population(before_people, before_world.world_id)
    _population(after_people, before_world.world_id)
    previous_day = int((before_world.simulation_time - V3_START_UTC).total_seconds()
                       // SECONDS_PER_DAY)
    end_delta = int((after_world.simulation_time - V3_START_UTC).total_seconds())
    new_day, day_remainder = divmod(end_delta, SECONDS_PER_DAY)
    if new_day > previous_day + 1:
        raise WorldIntervalBlocked("Day evidence cannot skip an uncommitted UTC boundary.")
    last = connection.execute(
        """SELECT day_index,boundary_sha256 FROM core_v3_day_boundaries_v1
           WHERE world_id=? ORDER BY day_index DESC LIMIT 1""",
        (before_world.world_id,),
    ).fetchone()
    if before_world.simulation_time == V3_START_UTC:
        if last is not None:
            raise WorldIntervalBlocked("Opening evidence already exists at a different transition.")
        _append_boundary(
            connection, before_world, before_people, 0,
            _root(before_world.world_id), cause_kind, cause_id, (), (),
        )
        last = connection.execute(
            """SELECT day_index,boundary_sha256 FROM core_v3_day_boundaries_v1
               WHERE world_id=? ORDER BY day_index DESC LIMIT 1""",
            (before_world.world_id,),
        ).fetchone()
    if last is None or last["day_index"] != previous_day:
        raise WorldIntervalBlocked("Missing historical v3 day boundary; no retrospective backfill.")
    covered = connection.execute(
        """SELECT COUNT(*) FROM core_v3_day_bodies_v1
           WHERE world_id=? AND day_index=?""",
        (before_world.world_id, previous_day),
    ).fetchone()[0]
    if covered != 12:
        raise WorldIntervalBlocked("Incomplete prior 12-person boundary evidence.")
    if day_remainder == 0 and new_day > previous_day:
        _append_boundary(
            connection, after_world, after_people, new_day, last["boundary_sha256"],
            cause_kind, cause_id, event_ids, domain_receipt_ids,
        )


def export_v3_day_evidence(store, world_id: str, *, require_complete: bool = True) -> dict:
    """Read-only verification/export. Refuse gaps, altered rows or invented history.

    Returns ONLY body fields and Core/event/receipt identifiers, no cognition,
    memory, private plans, provider prompts or non-body character properties.
    No mutations, 'catch-up' physiology, or observer receipt creation occur.
    """
    with store._connect() as connection:
        connection.execute("BEGIN")
        snapshot = connection.execute(
            "SELECT state_json FROM world_snapshots WHERE world_id=?", (world_id,),
        ).fetchone()
        if snapshot is None:
            raise WorldIntervalBlocked("Evidence world missing.")
        world = WorldState.model_validate_json(snapshot["state_json"])
        assert_rc3_enrollment(connection, world_id, required=True)
        if (world.properties.get(V3_OPT_IN_PROPERTY) is not True
                or "core_resident_activity_lifecycle_v1" in world.properties):
            raise WorldIntervalBlocked("World is not enrolled in the exclusive RC3 evidence writer.")
        if (not _utc_second(world.simulation_time)
                or not V3_START_UTC <= world.simulation_time <= V3_END_UTC):
            raise WorldIntervalBlocked("Evidence clock is not in the real UTC horizon.")
        boundaries = connection.execute(
            """SELECT * FROM core_v3_day_boundaries_v1
               WHERE world_id=? ORDER BY day_index""", (world_id,),
        ).fetchall()
        evidence = []
        previous = _root(world_id)
        for index, row in enumerate(boundaries):
            if (row["day_index"] != index or index > DAYS
                    or row["boundary_utc"] !=
                    (V3_START_UTC + timedelta(days=index)).isoformat()
                    or row["previous_sha256"] != previous
                    or _digest(_payload(row)) != row["boundary_sha256"]):
                raise WorldIntervalBlocked("Boundary sequence, UTC, or hash-chain mismatch.")
            bodies = connection.execute(
                """SELECT resident_id,body_json,body_sha256 FROM core_v3_day_bodies_v1
                   WHERE world_id=? AND day_index=? ORDER BY resident_id""",
                (world_id, index),
            ).fetchall()
            if (len(bodies) != 12
                    or {r["resident_id"] for r in bodies} != V3_RESIDENTS):
                raise WorldIntervalBlocked("Not twelve distinct resident bodies at boundary.")
            parsed = []
            for item in bodies:
                body = json.loads(item["body_json"])
                if _canonical(body) != item["body_json"] or _digest(body) != item["body_sha256"]:
                    raise WorldIntervalBlocked("Stored day-end body payload/hash mismatch.")
                if (not all(field in body for field in
                            ("age_days", "hunger", "energy", "health", "thirst"))
                        or not isinstance(body.get("physical_condition"), dict)
                        or "acute_fatigue" not in body["physical_condition"]):
                    raise WorldIntervalBlocked("Canonical v3 day evidence lacks Biology fields.")
                parsed.append({
                    "resident_id": item["resident_id"], "body": body,
                    "body_sha256": item["body_sha256"],
                })
            if _digest([(r["resident_id"], r["body"]) for r in parsed]) != row["population_sha256"]:
                raise WorldIntervalBlocked("Stored boundary population commitment mismatch.")
            if index and row["simulation_tick"] <= boundaries[index - 1]["simulation_tick"]:
                raise WorldIntervalBlocked("Boundary tick must increase with real elapsed days.")
            event_ids = json.loads(row["event_ids_json"])
            for event_id in event_ids:
                if connection.execute(
                    "SELECT 1 FROM world_events WHERE world_id=? AND event_id=?",
                    (world_id, event_id),
                ).fetchone() is None:
                    raise WorldIntervalBlocked("Boundary references an absent world event.")
            source_table = ("action_results" if row["cause_kind"] == "action"
                            else "core_world_intervals_v1")
            source_column = "action_id" if row["cause_kind"] == "action" else "interval_id"
            if (row["cause_kind"] not in ("action", "quiet")
                    or connection.execute(
                        f"SELECT 1 FROM {source_table} WHERE world_id=? AND {source_column}=?",
                        (world_id, row["cause_id"]),
                    ).fetchone() is None):
                raise WorldIntervalBlocked("Boundary has no committed causal action/interval.")
            evidence.append({
                "day_index": index, "boundary_utc": row["boundary_utc"],
                "simulation_tick": row["simulation_tick"],
                "world_sha256": row["world_sha256"],
                "population_sha256": row["population_sha256"],
                "previous_sha256": previous, "boundary_sha256": row["boundary_sha256"],
                "cause_kind": row["cause_kind"], "cause_id": row["cause_id"],
                "event_ids": event_ids,
                "domain_receipt_ids": json.loads(row["domain_receipt_ids_json"]),
                "residents": parsed,
            })
            previous = row["boundary_sha256"]
        if not evidence:
            raise WorldIntervalBlocked("No committed opening 12-person evidence.")
        elapsed = int((world.simulation_time - V3_START_UTC).total_seconds())
        if evidence[-1]["day_index"] != elapsed // SECONDS_PER_DAY:
            raise WorldIntervalBlocked("Committed UTC clock advanced without boundary evidence.")
        if require_complete:
            if (world.simulation_time != V3_END_UTC or len(evidence) != DAYS + 1
                    or sum(len(day["residents"]) for day in evidence) != 12 * (DAYS + 1)):
                raise WorldIntervalBlocked("RC3 requires opening 12 plus all 360 real day-end bodies.")
            if evidence[-1]["world_sha256"] != _digest(world.model_dump(mode="json")):
                raise WorldIntervalBlocked("Terminal world differs from committed last boundary.")
            current = connection.execute(
                """SELECT character_id,state_json FROM character_snapshots
                   WHERE world_id=? ORDER BY character_id""", (world_id,),
            ).fetchall()
            if (len(current) != 12
                    or {r["character_id"] for r in current} != V3_RESIDENTS
                    or _digest([(r["character_id"],
                                 CharacterState.model_validate_json(r["state_json"]).body.model_dump(mode="json"))
                                for r in current]) != evidence[-1]["population_sha256"]):
                raise WorldIntervalBlocked("Terminal bodies differ from last committed day-end.")
        return {
            "contract": CONTRACT, "world_id": world_id,
            "start_utc": V3_START_UTC.isoformat(),
            "exclusive_end_utc": V3_END_UTC.isoformat(),
            "persisted_head_utc": world.simulation_time.isoformat(),
            "opening_resident_samples": 12,
            "day_end_resident_samples": (len(evidence) - 1) * 12,
            "complete": bool(require_complete),
            "final_chain_sha256": previous,
            "boundaries": evidence,
        }

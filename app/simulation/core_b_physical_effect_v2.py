"""Core #231: opt-in, SQLite-atomic Biology physical effect evidence.

Full body/carry states are retained because a needs-only digest cannot attest
development, adaptation, or harvest exertion. This module never advances time,
chooses actions, settles money/stock, or changes Biology law.
"""
from __future__ import annotations

from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json

from app.domain.models import BodyState, CharacterState, WorldState
from app.simulation.causal_time import V3_RESIDENTS, V3_START_UTC, _body_hash
from app.simulation.needs import NeedsEngine, NeedsRates
from app.simulation.biology import BiologicalEngine
from app.simulation.physical_adaptation import PhysicalAdaptationRates
from app.simulation.physical_time_v1 import (
    PHYSICAL_TIME_CONTRACT_V1, PhysicalTimeCarryV1, PhysicalTimeEngineV1,
)
from app.simulation.resident_activity_biology_v1 import BiologyPhysicalTimeAdapterV1

EFFECT_CONTRACT_V2 = "biology.physical_effect_receipt.v2"
ENROLL_TABLE = "core_activity_physical_effect_enrollments_v2"
RECEIPT_TABLE = "core_activity_physical_effect_receipts_v2"
BOUNDARY_TABLE = "core_activity_physical_effect_boundaries_v2"


class PhysicalEffectBlocked(ValueError):
    """Missing or forged authoritative physical-effect evidence."""


def _require(ok, message):
    if not ok:
        raise PhysicalEffectBlocked(message)


def _json(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)


def _hash(value):
    return sha256(value.encode("utf-8")).hexdigest()


def canonical_profile_v2(physical=None):
    """Only the existing unchanged Biology rates are signable as canonical v2."""
    engine = PhysicalTimeEngineV1() if physical is None else physical.engine
    _require(physical is None or type(physical) is BiologyPhysicalTimeAdapterV1,
             "Noncanonical physical adapter")
    _require(type(engine) is PhysicalTimeEngineV1
             and type(engine.biology) is BiologicalEngine
             and type(engine.needs) is NeedsEngine
             and engine.biology.needs_engine is engine.needs
             and type(engine.needs.rates) is NeedsRates
             and type(engine.adaptation) is PhysicalAdaptationRates,
             "Unapproved effective Biology engine/profile")
    rates = {"needs": asdict(engine.needs.rates),
             "adaptation": asdict(engine.adaptation)}
    _require(rates == {"needs": asdict(NeedsRates()),
                       "adaptation": asdict(PhysicalAdaptationRates())},
             "Alternate-rate Biology adapter cannot sign v2")
    return {"contract_version": PHYSICAL_TIME_CONTRACT_V1,
            "needs_rates": rates["needs"], "adaptation_rates": rates["adaptation"],
            "profile_id": "biology.physical_time.v1.canonical_defaults"}


def install_effect_schema_v2(c):
    c.execute("""CREATE TABLE IF NOT EXISTS core_activity_physical_effect_enrollments_v2(
        world_id TEXT PRIMARY KEY, contract_version TEXT NOT NULL,
        opening_utc TEXT NOT NULL, profile_json TEXT NOT NULL,
        profile_sha256 TEXT NOT NULL, opening_json TEXT NOT NULL)""")
    c.execute("""CREATE TABLE IF NOT EXISTS core_activity_physical_effect_boundaries_v2(
        world_id TEXT NOT NULL, boundary_id TEXT NOT NULL,
        world_before_json TEXT NOT NULL, world_after_json TEXT NOT NULL,
        PRIMARY KEY(world_id,boundary_id))""")
    c.execute("""CREATE TABLE IF NOT EXISTS core_activity_physical_effect_receipts_v2(
        world_id TEXT NOT NULL, boundary_id TEXT NOT NULL, actor_id TEXT NOT NULL,
        receipt_json TEXT NOT NULL, PRIMARY KEY(world_id,boundary_id,actor_id))""")


def _carry_rows(c, world_id):
    rows = c.execute("""SELECT actor_id,contract_version,carry_json
        FROM core_activity_physical_carry_v1 WHERE world_id=?""",
        (world_id,)).fetchall()
    _require(len(rows) == 12 and {r["actor_id"] for r in rows} == V3_RESIDENTS,
             "Missing signed 12-person physical carries")
    _require(all(r["contract_version"] == PHYSICAL_TIME_CONTRACT_V1 for r in rows),
             "Unknown Biology carry version")
    return {r["actor_id"]: r["carry_json"] for r in rows}


def enroll_effect_in_writer_v2(c, world, people, physical):
    """Called inside the existing BEGIN IMMEDIATE after full 12-body CAS."""
    _require(c.in_transaction and world.simulation_time == V3_START_UTC
             and world.simulation_tick == 0
             and len(people) == 12
             and {p.character_id for p in people} == V3_RESIDENTS,
             "v2 enrollment only at the complete unelapsed B opening")
    profile = canonical_profile_v2(physical)
    install_effect_schema_v2(c)
    _require(c.execute("SELECT 1 FROM core_activity_physical_effect_enrollments_v2 "
                       "WHERE world_id=?", (world.world_id,)).fetchone() is None,
             "Physical-effect enrollment cannot be overwritten")
    for table in ("core_activity_actions_v1", "core_activity_boundaries_v1",
                  "core_activity_physical_receipts_v1"):
        _require(c.execute(f"SELECT 1 FROM {table} WHERE world_id=? LIMIT 1",
                           (world.world_id,)).fetchone() is None,
                 "Cannot backfill physical effects after an action/interval")
    physical.validate_carries(c, world, people)
    carries = _carry_rows(c, world.world_id)
    opening = {
        "world_json": world.model_dump_json(),
        "actors": {
            p.character_id: {"character_json": p.model_dump_json(),
                             "carry_json": carries[p.character_id]}
            for p in sorted(people, key=lambda x: x.character_id)
        },
    }
    c.execute("INSERT INTO core_activity_physical_effect_enrollments_v2 "
              "VALUES(?,?,?,?,?,?)",
              (world.world_id, EFFECT_CONTRACT_V2, world.simulation_time.isoformat(),
               _json(profile), _hash(_json(profile)), _json(opening)))
    return {"contract_version": EFFECT_CONTRACT_V2, "world_id": world.world_id,
            "profile_sha256": _hash(_json(profile)),
            "opening_bodies_sha256": _body_hash(people)}


def enroll_b_physical_effect_v2(core, world, people):
    """Explicit B30 opt-in; B90 enrollment calls the in-writer form directly."""
    from app.simulation.resident_activity_lifecycle import ActivityBlocked
    from app.simulation.resident_livelihood_binding_v1 import (
        BiologyLivelihoodCompletionV1, BiologyLivelihoodResourcesV1,
    )
    from app.simulation.resident_activity_economy_v1 import EconomyDueV1
    _require(not core.fixture_mode
             and type(core.resources) is BiologyLivelihoodResourcesV1
             and type(core.completion) is BiologyLivelihoodCompletionV1
             and type(core.due) is EconomyDueV1
             and world.properties.get("core_resident_livelihood_dispatcher_v1") == 1,
             "v2 requires the exact signed production B adapters")
    _require(world.simulation_time == V3_START_UTC and world.simulation_tick == 0,
             "Cannot enroll v2 after B opening")
    core._gate(world)
    with core.store._connect() as c:
        c.execute("BEGIN IMMEDIATE")
        core._assert_no_rc3(c, world.world_id)
        core._cas(c, world, people)
        result = enroll_effect_in_writer_v2(c, world, people, core.physical)
        core._fault("after_effect_enrollment_sql")
    return result


def effect_opening_v2(c, world, physical):
    """Detect opt-in (or missing mandatory B90 evidence) before advancing bodies."""
    from app.simulation.b_livelihood_horizon_v1 import (
        B_HORIZON_90_V1, B_HORIZON_PROPERTY_V1,
    )
    exists = c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                       (ENROLL_TABLE,)).fetchone() is not None
    row = (c.execute("SELECT * FROM core_activity_physical_effect_enrollments_v2 "
                     "WHERE world_id=?", (world.world_id,)).fetchone()
           if exists else None)
    if row is None:
        _require(world.properties.get(B_HORIZON_PROPERTY_V1) != B_HORIZON_90_V1,
                 "Signed B90 must have opening physical-effect v2 anchor")
        return None
    profile = canonical_profile_v2(physical)
    _require(row["contract_version"] == EFFECT_CONTRACT_V2
             and row["opening_utc"] == V3_START_UTC.isoformat()
             and row["profile_json"] == _json(profile)
             and row["profile_sha256"] == _hash(_json(profile)),
             "Effective Biology rates/profile changed after signed enrollment")
    return dict(row)


def capture_before_effect_v2(c, world, people, physical):
    enrollment = effect_opening_v2(c, world, physical)
    if enrollment is None:
        return None
    carries = _carry_rows(c, world.world_id)
    previous = c.execute("""SELECT boundary_id,world_after_json
        FROM core_activity_physical_effect_boundaries_v2
        WHERE world_id=? ORDER BY rowid DESC LIMIT 1""",
        (world.world_id,)).fetchone()
    if previous is None:
        initial = json.loads(enrollment["opening_json"])
        expected = initial["actors"]
        _require(world.model_dump_json() == initial["world_json"]
                 and set(expected) == V3_RESIDENTS,
                 "v2 opening world or population anchor changed")
        for p in people:
            _require(p.model_dump_json() == expected[p.character_id]["character_json"]
                     and carries[p.character_id] == expected[p.character_id]["carry_json"],
                     "v2 opening body/carry differs from enrolled anchor")
    else:
        _require(world.model_dump_json() == previous["world_after_json"],
                 "v2 boundary world does not continue predecessor")
        rows = c.execute("""SELECT actor_id,receipt_json
            FROM core_activity_physical_effect_receipts_v2
            WHERE world_id=? AND boundary_id=?""",
            (world.world_id, previous["boundary_id"])).fetchall()
        _require(len(rows) == 12 and {r["actor_id"] for r in rows} == V3_RESIDENTS,
                 "v2 predecessor effects incomplete")
        expected = {r["actor_id"]: json.loads(r["receipt_json"]) for r in rows}
        for p in people:
            e = expected[p.character_id]
            _require(p.body.model_dump_json() == e["body_after_completion_json"]
                     and carries[p.character_id] == e["carry_after_json"],
                     "v2 body/carry discontinuity before boundary")
    return {"world_json": world.model_dump_json(),
            "bodies": {p.character_id: p.body.model_dump_json() for p in people},
            "carries": carries,
            "profile_sha256": enrollment["profile_sha256"]}


def capture_passive_effect_v2(c, world, people, capture):
    if capture is None:
        return None
    return {"bodies": {p.character_id: p.body.model_dump_json() for p in people},
            "carries": _carry_rows(c, world.world_id)}


def persist_boundary_effect_v2(c, world_before, world_after, people, capture,
                               passive, boundary_id, end, seconds):
    """Persist 12 immutable state transitions after all endpoint settlements.

    The existing boundary event, v1 physical receipts, terminal action rows,
    domain/economic debits and these records commit or roll back together.
    """
    if capture is None:
        return
    _require(passive is not None and c.in_transaction and seconds > 0,
             "Missing passive effect phase")
    by_id = {p.character_id: p for p in people}
    _require(set(by_id) == V3_RESIDENTS, "v2 missing final bodies")
    final_carries = _carry_rows(c, world_before.world_id)
    c.execute("INSERT INTO core_activity_physical_effect_boundaries_v2 VALUES(?,?,?,?)",
              (world_before.world_id, boundary_id, capture["world_json"],
               world_after.model_dump_json()))
    for actor_id in sorted(V3_RESIDENTS):
        terminal_rows = c.execute("""SELECT action_id,kind,started_at,ends_at,status,
              terminal_receipt FROM core_activity_actions_v1
              WHERE world_id=? AND actor_id=? AND terminal_id = (? || action_id)
              ORDER BY action_id""",
              (world_before.world_id, actor_id,
               "boundary:" + boundary_id + ":")).fetchall()
        terminals = []
        for row in terminal_rows:
            terminal = json.loads(row["terminal_receipt"])
            _require(terminal["operation_id"] ==
                     "boundary:" + boundary_id + ":" + row["action_id"],
                     "Foreign terminal at physical boundary")
            terminals.append({"action_id": row["action_id"], "kind": row["kind"],
                              "started_at": row["started_at"], "ends_at": row["ends_at"],
                              "status": row["status"], "terminal": terminal})
        v1row = c.execute("""SELECT receipt_json FROM core_activity_physical_receipts_v1
            WHERE world_id=? AND boundary_id=? AND actor_id=?""",
            (world_before.world_id, boundary_id, actor_id)).fetchone()
        _require(v1row is not None, "v2 missing underlying Biology v1 passive receipt")
        receipt = {
            "contract_version": EFFECT_CONTRACT_V2,
            "world_id": world_before.world_id, "boundary_id": boundary_id,
            "actor_id": actor_id, "from_utc": world_before.simulation_time.isoformat(),
            "to_utc": end.isoformat(), "elapsed_seconds": seconds,
            "profile_sha256": capture["profile_sha256"],
            "body_before_json": capture["bodies"][actor_id],
            "body_after_passive_json": passive["bodies"][actor_id],
            "body_after_completion_json": by_id[actor_id].body.model_dump_json(),
            "carry_before_json": capture["carries"][actor_id],
            "carry_after_json": final_carries[actor_id],
            "carry_after_passive_json": passive["carries"][actor_id],
            "v1_receipt_id": json.loads(v1row["receipt_json"])["receipt_id"],
            "terminals": terminals,
        }
        for label, key in (("before", "body_before_json"),
                           ("passive", "body_after_passive_json"),
                           ("completion", "body_after_completion_json")):
            body = BodyState.model_validate_json(receipt[key])
            receipt["needs_" + label] = {
                name: getattr(body, name)
                for name in ("hunger", "thirst", "energy", "age_days")
            }
            receipt["body_" + label + "_sha256"] = _hash(receipt[key])
        c.execute("INSERT INTO core_activity_physical_effect_receipts_v2 "
                  "VALUES(?,?,?,?)",
                  (world_before.world_id, boundary_id, actor_id, _json(receipt)))

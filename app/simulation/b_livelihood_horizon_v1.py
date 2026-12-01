"""#231: versioned B-only UTC D90 admission; RC3 and ordinary B30 unchanged.

One authoritative SQLite writer, no compensating clock, no observer writes.
The enrollment is allowed only before the first B boundary/action at UTC t0.
"""
from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256

from app.simulation.causal_time import V3_END_UTC, V3_START_UTC, _body_hash

B_HORIZON_PROPERTY_V1 = "core_b_horizon_contract_v1"
B_HORIZON_90_V1 = "livelihood_b_horizon_90_v1"
B_HORIZON_90_END_UTC = datetime(2035, 4, 1, tzinfo=timezone.utc)
B_HORIZON_90_SECONDS = 7_776_000
B_HORIZON_TABLE_V1 = "core_activity_b_horizon_enrollments_v1"


def proposed_b_horizon_end_v1(world):
    """Only syntactic preflight; durable authorization is checked under SQLite."""
    tag = world.properties.get(B_HORIZON_PROPERTY_V1)
    if tag is None:
        return V3_END_UTC
    if (type(tag) is not str or tag != B_HORIZON_90_V1
            or type(world.properties.get("core_resident_livelihood_dispatcher_v1")) is not int
            or world.properties["core_resident_livelihood_dispatcher_v1"] != 1):
        raise ValueError("Unsupported or non-livelihood B horizon")
    return B_HORIZON_90_END_UTC


def authoritative_b_horizon_end_v1(connection, world):
    """Fail closed on missing, forged or downgraded durable B90 enrollment."""
    ceiling = proposed_b_horizon_end_v1(world)
    exists = connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
        (B_HORIZON_TABLE_V1,),
    ).fetchone() is not None
    row = (connection.execute(
        "SELECT * FROM core_activity_b_horizon_enrollments_v1 WHERE world_id=?",
        (world.world_id,),
    ).fetchone() if exists else None)
    if ceiling == V3_END_UTC:
        if row is not None:
            raise ValueError("Persisted B90 enrollment cannot be downgraded")
        return ceiling
    if (row is None or row["contract_version"] != B_HORIZON_90_V1
            or row["start_utc"] != V3_START_UTC.isoformat()
            or row["exclusive_end_utc"] != B_HORIZON_90_END_UTC.isoformat()
            or row["old_world_sha256"] is None
            or row["new_world_sha256"] is None
            or row["opening_bodies_sha256"] is None
            or any(len(row[k]) != 64 for k in (
                "old_world_sha256", "new_world_sha256", "opening_bodies_sha256"))
            or not V3_START_UTC <= world.simulation_time <= B_HORIZON_90_END_UTC):
        raise ValueError("Missing or incompatible immutable B90 horizon enrollment")
    if world.simulation_time == V3_START_UTC and world.simulation_tick == 0:
        # The opening body digest is a commitment, not decorative metadata.
        # Validate it before the first interval even if both snapshot and
        # matching Biology carry rows were externally changed.
        from app.domain.models import CharacterState
        if sha256(world.model_dump_json().encode()).hexdigest() != row["new_world_sha256"]:
            raise ValueError("B90 opening world changed after enrollment")
        body_rows = connection.execute(
            "SELECT character_id,state_json FROM character_snapshots "
            "WHERE world_id=? ORDER BY character_id", (world.world_id,),
        ).fetchall()
        if len(body_rows) != 12:
            raise ValueError("Incomplete B90 signed opening census")
        residents = [CharacterState.model_validate_json(r["state_json"])
                     for r in body_rows]
        if any(p.character_id != r["character_id"] or
               p.world_id != world.world_id
               for p, r in zip(residents, body_rows)):
            raise ValueError("Mismatched B90 signed opening body")
        if _body_hash(residents) != row["opening_bodies_sha256"]:
            raise ValueError("B90 opening bodies differ from signed enrollment")
    return ceiling


def enroll_b_horizon_90_v1(core, world, people):
    """Core-authoritative additive migration, only from signed *opening* B.

    No body, clock, cash, resource or historical record is rewritten. Failure
    rolls back marker and world property together. Repeat enrollment is read-only.
    """
    from app.simulation.resident_activity_lifecycle import ActivityBlocked
    from app.simulation.resident_livelihood_binding_v1 import (
        BiologyLivelihoodCompletionV1, BiologyLivelihoodResourcesV1,
    )
    from app.simulation.resident_activity_biology_v1 import BiologyPhysicalTimeAdapterV1
    from app.simulation.resident_activity_economy_v1 import EconomyDueV1

    if (core.fixture_mode
            or type(core.completion) is not BiologyLivelihoodCompletionV1
            or type(core.resources) is not BiologyLivelihoodResourcesV1
            or type(core.physical) is not BiologyPhysicalTimeAdapterV1
            or type(core.due) is not EconomyDueV1
            or world.properties.get("core_resident_livelihood_dispatcher_v1") != 1):
        raise ActivityBlocked("B90 requires the exact signed production livelihood gateway")
    if (world.simulation_time != V3_START_UTC or world.simulation_tick != 0):
        raise ActivityBlocked("B90 can be enrolled only at unelapsed UTC Jan 1 opening")
    core._gate(world)
    with core.store._connect() as c:
        c.execute("BEGIN IMMEDIATE")
        core._cas(c, world, people)
        present = world.properties.get(B_HORIZON_PROPERTY_V1)
        if present == B_HORIZON_90_V1:
            from app.simulation.core_b_physical_effect_v2 import effect_opening_v2
            if effect_opening_v2(c, world, core.physical) is None:
                raise ActivityBlocked("B90 repeat lost signed v2 opening anchor")
            row = c.execute(
                "SELECT * FROM core_activity_b_horizon_enrollments_v1 WHERE world_id=?",
                (world.world_id,),
            ).fetchone()
            return {
                "contract_version": B_HORIZON_90_V1,
                "world_id": world.world_id,
                "from_utc": row["start_utc"],
                "exclusive_end_utc": row["exclusive_end_utc"],
                "opening_bodies_sha256": row["opening_bodies_sha256"],
                "old_world_sha256": row["old_world_sha256"],
                "new_world_sha256": row["new_world_sha256"],
            }
        if present is not None:
            raise ActivityBlocked("Cannot overwrite an unknown horizon")
        for table in (
            "core_activity_actions_v1", "core_activity_boundaries_v1",
            "core_activity_physical_receipts_v1",
            "core_activity_day_snapshots_v1",
            "core_activity_livelihood_decisions_v1",
        ):
            row = c.execute(
                f"SELECT 1 FROM {table} WHERE world_id=? LIMIT 1",
                (world.world_id,),
            ).fetchone()
            if row is not None:
                raise ActivityBlocked("B90 cannot rewrite elapsed or decided B history")
        old_hash = sha256(world.model_dump_json().encode()).hexdigest()
        upgraded = world.model_copy(deep=True)
        upgraded.properties[B_HORIZON_PROPERTY_V1] = B_HORIZON_90_V1
        new_hash = sha256(upgraded.model_dump_json().encode()).hexdigest()
        body_hash = _body_hash(sorted(people, key=lambda p: p.character_id))
        c.execute("""CREATE TABLE IF NOT EXISTS core_activity_b_horizon_enrollments_v1(
            world_id TEXT PRIMARY KEY,
            contract_version TEXT NOT NULL,
            start_utc TEXT NOT NULL,
            exclusive_end_utc TEXT NOT NULL,
            old_world_sha256 TEXT NOT NULL,
            new_world_sha256 TEXT NOT NULL,
            opening_bodies_sha256 TEXT NOT NULL)""")
        c.execute("""INSERT INTO core_activity_b_horizon_enrollments_v1
            VALUES(?,?,?,?,?,?,?)""", (
            world.world_id, B_HORIZON_90_V1, V3_START_UTC.isoformat(),
            B_HORIZON_90_END_UTC.isoformat(), old_hash, new_hash, body_hash,
        ))
        from app.simulation.core_b_physical_effect_v2 import enroll_effect_in_writer_v2
        enroll_effect_in_writer_v2(c, upgraded, people, core.physical)
        core.store._upsert_world(c, upgraded)
        core._fault("after_b90_enrollment_sql")
    world.properties = upgraded.properties
    return {
        "contract_version": B_HORIZON_90_V1,
        "world_id": world.world_id,
        "from_utc": V3_START_UTC.isoformat(),
        "exclusive_end_utc": B_HORIZON_90_END_UTC.isoformat(),
        "opening_bodies_sha256": body_hash,
        "old_world_sha256": old_hash,
        "new_world_sha256": new_hash,
    }

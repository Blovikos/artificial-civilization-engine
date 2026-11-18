"""Issue #204 independent adversarial controls: RC3/B fail-closed corrupted markers.

This test file intentionally does not change Core, Biology, Economist or existing QA.
The SQL mutations simulate persisted-marker corruption; they are NOT a resident API
and do not claim that a normal provider can modify the database.
"""
from hashlib import sha256

import pytest

from app.experiments.v3_dispatch import StudyDispatcher
from app.simulation.causal_time import V3_START_UTC, WorldIntervalBlocked
from app.simulation.resident_activity_lifecycle import ActivityBlocked
from app.simulation.v3_day_evidence import CONTRACT, export_v3_day_evidence
from test_resident_activity_lifecycle import boundary, enabled, start
from test_six_firm_transactional_time import _six_firms


def _sql_fingerprint(store):
    """Include ALL persisted SQL, not just the visible clock or a single body."""
    with store._connect() as c:
        return sha256("\n".join(c.iterdump()).encode("utf-8")).hexdigest()


def _forged_rc3_marker(store, world_id):
    with store._connect() as c:
        c.execute(
            """INSERT INTO core_v3_day_evidence_enrollment_v1
               (world_id, contract_version, start_utc) VALUES (?, ?, ?)""",
            (world_id, CONTRACT, V3_START_UTC.isoformat()),
        )


def test_b_start_rejects_new_foreign_rc3_enrollment_marker_without_writes(tmp_path):
    """A previously installed B schema must not quietly coexist with RC3."""
    store, world, people, b = enabled(tmp_path)
    _forged_rc3_marker(store, world.world_id)
    sql_before = _sql_fingerprint(store)
    world_before = world.model_dump_json()
    bodies_before = [p.model_dump_json() for p in people]

    with pytest.raises(ActivityBlocked, match="RC3|enroll|exclusive|writer"):
        b.start(start(world, people[0].character_id), world, people)

    assert _sql_fingerprint(store) == sql_before
    assert world.model_dump_json() == world_before
    assert [p.model_dump_json() for p in people] == bodies_before


def test_b_boundary_rejects_new_foreign_rc3_enrollment_marker_all_twelve(tmp_path):
    """Mixed SQL marker must block B's clock/physical/carry/economic writer."""
    store, world, people, b = enabled(tmp_path)
    _forged_rc3_marker(store, world.world_id)
    sql_before = _sql_fingerprint(store)
    world_before = world.model_dump_json()
    bodies_before = [p.model_dump_json() for p in people]

    with pytest.raises(ActivityBlocked, match="RC3|enroll|exclusive|writer"):
        b.advance_to_next_boundary(boundary(world, name="mixed-rc3-b"), world, people)

    assert _sql_fingerprint(store) == sql_before
    assert world.model_dump_json() == world_before
    assert [p.model_dump_json() for p in people] == bodies_before


def test_rc3_writer_rejects_missing_enrollment_before_first_transition(tmp_path):
    """Deleted enrollment must not silently disable evidence during live dispatch."""
    fixture = _six_firms(tmp_path / "missing-marker", h=6, fee=0)
    dispatcher = fixture.dispatcher()
    with fixture.store._connect() as c:
        row = c.execute(
            "DELETE FROM core_v3_day_evidence_enrollment_v1 WHERE world_id=?",
            (fixture.world.world_id,),
        )
        assert row.rowcount == 1
    sql_before = _sql_fingerprint(fixture.store)
    world_before = fixture.store.load_world(fixture.world.world_id)

    with pytest.raises(WorldIntervalBlocked, match="enroll|evidence|history|marker"):
        dispatcher.step()

    assert fixture.store.load_world(fixture.world.world_id) == world_before
    assert _sql_fingerprint(fixture.store) == sql_before


def test_rc3_export_refuses_mixed_b_marker_even_if_history_is_genuine(tmp_path):
    """Read-only certification must reject a database already claiming both writers."""
    fixture = _six_firms(tmp_path / "mixed-export", h=6, fee=0)
    dispatcher = fixture.dispatcher()
    dispatcher.step()  # Genuine opening boundary produced by Core, not fabricated.
    assert export_v3_day_evidence(
        fixture.store, fixture.world.world_id, require_complete=False,
    )["opening_resident_samples"] == 12

    with fixture.store._connect() as c:
        c.execute(
            """CREATE TABLE core_activity_schema_v1(
               world_id TEXT PRIMARY KEY, version INTEGER NOT NULL CHECK(version=1))"""
        )
        c.execute(
            "INSERT INTO core_activity_schema_v1 VALUES (?, 1)",
            (fixture.world.world_id,),
        )
    sql_before = _sql_fingerprint(fixture.store)

    with pytest.raises(WorldIntervalBlocked, match="B lifecycle|mixed|writer"):
        export_v3_day_evidence(
            fixture.store, fixture.world.world_id, require_complete=False,
        )

    assert _sql_fingerprint(fixture.store) == sql_before


def test_rc3_enrolled_world_rejects_direct_clock_snapshot_writer(tmp_path):
    """The non-Core save_world API must not advance an enrolled RC3 clock."""
    from datetime import timedelta

    fixture = _six_firms(tmp_path / "direct-world", h=6, fee=0)
    fixture.dispatcher()  # Enrollment is persisted before a first actual interval.
    sql_before = _sql_fingerprint(fixture.store)
    world = fixture.store.load_world(fixture.world.world_id)
    world.simulation_time += timedelta(minutes=1)
    world.simulation_tick += 1

    with pytest.raises(ValueError, match="RC3|enroll|Core|atomic|writer"):
        fixture.store.save_world(world)

    assert _sql_fingerprint(fixture.store) == sql_before


def test_rc3_enrolled_world_rejects_direct_one_body_snapshot_writer(tmp_path):
    """A second persistence writer must not bypass RC3's whole-12 CAS."""
    fixture = _six_firms(tmp_path / "direct-body", h=6, fee=0)
    fixture.dispatcher()
    sql_before = _sql_fingerprint(fixture.store)
    person = fixture.store.load_character("resident-000")
    assert person is not None
    person.body.energy = max(0.0, person.body.energy - 0.1)

    with pytest.raises(ValueError, match="RC3|enroll|Core|atomic|writer"):
        fixture.store.save_character(person)

    assert _sql_fingerprint(fixture.store) == sql_before

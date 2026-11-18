"""Core #206: independent proofs for exclusive RC3/B SQLite writers.

No scientific RC3 cohort, Biology or Economist policy change is involved.
"""
from hashlib import sha256
import sqlite3

import pytest

from app.persistence.sqlite_store import SQLiteStore
from app.simulation.causal_time import V3_START_UTC, WorldIntervalBlocked
from app.simulation.resident_activity_lifecycle import ActivityBlocked
from app.simulation.v3_day_evidence import (
    CONTRACT, assert_rc3_enrollment, enroll_v3_day_evidence,
)
from test_resident_activity_lifecycle import enabled, start
from test_six_firm_transactional_time import _six_firms
from test_strict_study_clock import _case


def _sql_hash(store):
    with store._connect() as c:
        return sha256("\n".join(c.iterdump()).encode()).hexdigest()


def test_missing_rc3_row_is_rejected_after_restart_before_any_due_or_body_write(tmp_path):
    fixture = _six_firms(tmp_path / "missing-restart", h=6, fee=0)
    dispatcher = fixture.dispatcher()
    world_id = fixture.world.world_id
    with fixture.store._connect() as c:
        assert c.execute(
            "SELECT 1 FROM core_v3_day_evidence_obligation_v1 WHERE world_id=?",
            (world_id,),
        ).fetchone()
        assert c.execute(
            "DELETE FROM core_v3_day_evidence_enrollment_v1 WHERE world_id=?",
            (world_id,),
        ).rowcount == 1
    snapshot = fixture.store.load_world(world_id)
    before = _sql_hash(fixture.store)
    with pytest.raises(WorldIntervalBlocked, match="enrollment marker"):
        dispatcher.step()
    assert _sql_hash(fixture.store) == before
    assert fixture.store.load_world(world_id) == snapshot

    restarted = SQLiteStore(fixture.store.database_path)
    restarted.initialize()  # Never recreate a missing enrollment from an obligation.
    assert _sql_hash(restarted) == before
    with restarted._connect() as c:
        with pytest.raises(WorldIntervalBlocked, match="enrollment marker"):
            assert_rc3_enrollment(c, world_id, required=True)


def test_pre206_explicit_enrollment_migrates_without_forging_day_history(tmp_path):
    fixture = _six_firms(tmp_path / "pre206-migration", h=6, fee=0)
    fixture.dispatcher()
    world_id = fixture.world.world_id
    before_world = fixture.store.load_world(world_id)
    with fixture.store._connect() as c:
        c.execute(
            "DELETE FROM core_v3_day_evidence_obligation_v1 WHERE world_id=?",
            (world_id,),
        )
    reopened = SQLiteStore(fixture.store.database_path)
    reopened.initialize()  # Explicit prior enrollment is the sole migration source.
    with reopened._connect() as c:
        assert c.execute(
            "SELECT COUNT(*) FROM core_v3_day_evidence_obligation_v1 WHERE world_id=?",
            (world_id,),
        ).fetchone()[0] == 1
        assert c.execute(
            "SELECT COUNT(*) FROM core_v3_day_boundaries_v1 WHERE world_id=?",
            (world_id,),
        ).fetchone()[0] == 0
        assert c.execute(
            "SELECT COUNT(*) FROM core_v3_day_bodies_v1 WHERE world_id=?",
            (world_id,),
        ).fetchone()[0] == 0
        assert assert_rc3_enrollment(c, world_id, required=True)
    assert reopened.load_world(world_id) == before_world


def test_failure_between_enrollment_and_durable_claim_rolls_back_both(tmp_path):
    fixture = _six_firms(tmp_path / "enrollment-fault", h=6, fee=0)
    # The real dispatcher installs the immutable slot plan before enrolling.
    from app.experiments.v3_economic_slots import EconomicSlots
    from app.simulation.engine import SimulationEngine
    EconomicSlots(fixture, SimulationEngine(fixture.store))
    world_id = fixture.world.world_id
    with fixture.store._connect() as c:
        c.execute("""CREATE TRIGGER deny_rc3_obligation BEFORE INSERT
            ON core_v3_day_evidence_obligation_v1
            BEGIN SELECT RAISE(ABORT, 'injected Core enrollment failure'); END""")
    before = _sql_hash(fixture.store)
    with pytest.raises(sqlite3.IntegrityError, match="injected Core enrollment"):
        enroll_v3_day_evidence(fixture.store, world_id)
    assert _sql_hash(fixture.store) == before
    with fixture.store._connect() as c:
        for table in ("core_v3_day_evidence_enrollment_v1",
                      "core_v3_day_evidence_obligation_v1"):
            assert c.execute(
                f"SELECT COUNT(*) FROM {table} WHERE world_id=?", (world_id,),
            ).fetchone()[0] == 0


def test_b_cached_start_replay_rejects_late_rc3_corruption(tmp_path):
    store, world, people, lifecycle = enabled(tmp_path)
    request = start(world, people[0].character_id)
    lifecycle.start(request, world, people)
    with store._connect() as c:
        c.execute(
            """INSERT INTO core_v3_day_evidence_enrollment_v1
               (world_id,contract_version,start_utc) VALUES(?,?,?)""",
            (world.world_id, CONTRACT, V3_START_UTC.isoformat()),
        )
    before = _sql_hash(store)
    with pytest.raises(ActivityBlocked, match="RC3 enrolled"):
        lifecycle.start(request, world, people)
    assert _sql_hash(store) == before


def test_foreign_world_rc3_marker_does_not_block_valid_b_admission(tmp_path):
    store, world, people, lifecycle = enabled(tmp_path)
    with store._connect() as c:
        c.execute(
            """INSERT INTO core_v3_day_evidence_enrollment_v1
               (world_id,contract_version,start_utc) VALUES(?,?,?)""",
            ("other-unrelated-world", CONTRACT, V3_START_UTC.isoformat()),
        )
    receipt = lifecycle.start(start(world, people[0].character_id), world, people)
    assert receipt["status"] == "active"


def test_public_event_and_cross_world_reassignment_cannot_mutate_enrolled_rc3(tmp_path):
    fixture = _six_firms(tmp_path / "direct-bypass", h=6, fee=0)
    dispatcher = fixture.dispatcher()
    dispatcher.step()
    world_id = fixture.world.world_id
    events = fixture.store.list_events(world_id)
    assert events
    original = fixture.store.load_character("resident-000")
    assert original is not None
    foreign = original.model_copy(deep=True)
    foreign.world_id = "other-unrelated-world"
    before = _sql_hash(fixture.store)
    with pytest.raises(ValueError, match="RC3 enrolled"):
        fixture.store.append_event(events[0])
    with pytest.raises(ValueError, match="RC3 enrolled"):
        fixture.store.save_character(foreign)
    assert _sql_hash(fixture.store) == before
    assert fixture.store.load_character("resident-000") == original


def test_never_enrolled_legacy_v3_preserves_public_bootstrap_writers(tmp_path):
    store, world, people, _ = _case(tmp_path)
    with store._connect() as c:
        assert assert_rc3_enrollment(c, world.world_id) is False
    store.save_world(world)
    store.save_character(people[0])
    with store._connect() as c:
        assert assert_rc3_enrollment(c, world.world_id) is False

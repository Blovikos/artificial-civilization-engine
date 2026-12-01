"""#247: real Core v1/v2 verification on borrowed, caller-owned SQLite snapshots.

No stubs, scientific runs, or modifications to the authoritative writer.
"""
import sqlite3
from datetime import timedelta

import pytest

from app.experiments.b_livelihood_days_v1 import open_b_livelihood_world_v1
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.core_b_physical_effect_v2 import (
    PhysicalEffectBlocked, enroll_b_physical_effect_v2,
)
from app.simulation.core_b_physical_effect_verify_v2 import certify_b_physical_effect_v2
from app.simulation.core_b_time_coverage_v1 import (
    BTimeCoverageBlocked, certify_b_physical_time_v1,
)
from app.simulation.resident_activity_lifecycle import ActivityBoundaryV1


CERTIFIERS = (
    (certify_b_physical_time_v1, BTimeCoverageBlocked),
    (certify_b_physical_effect_v2, PhysicalEffectBlocked),
)


@pytest.fixture
def signed_world(tmp_path):
    store, world, people, core = open_b_livelihood_world_v1(
        tmp_path / "signed-audit.sqlite", days=30, seed=77,
    )
    enroll_b_physical_effect_v2(core, world, people)
    core.advance_to_next_boundary(
        ActivityBoundaryV1(
            world.world_id, "audit:first-day",
            world.simulation_time, world.simulation_tick,
            world.simulation_time + timedelta(days=1),
        ),
        world, people,
    )
    # Control: real persisted v1 and v2 evidence is independently certifiable.
    assert certify_b_physical_time_v1(store, world.world_id, required_days=1)[
        "verified_day_end_resident_records"] == 12
    assert certify_b_physical_effect_v2(store, world.world_id)[
        "verified_day_end_resident_records"] == 12
    return store, world.world_id


def _pair(store, world_id, connection):
    return tuple(certify(
        store, world_id, connection=connection,
    ) for certify, _ in CERTIFIERS)


def _must_reject_both(store, world_id, connection):
    for certify, blocked in CERTIFIERS:
        with pytest.raises(blocked, match="Borrowed audit snapshot"):
            certify(store, world_id, connection=connection)


def test_real_v1_v2_share_one_read_only_borrowed_transaction_and_restart(signed_world):
    store, world_id = signed_world
    with store._connect() as c:
        c.execute("PRAGMA query_only=ON")
        c.execute("BEGIN")
        before = _pair(store, world_id, c)
        assert c.in_transaction
        assert c.execute("PRAGMA query_only").fetchone()[0] == 1
        assert before[0]["head_utc"] == before[1]["head_utc"]
        assert before[0]["charged_seconds_per_resident"] == before[1][
            "charged_seconds_per_resident"]
        assert before[0]["verified_day_end_resident_records"] == 12
        assert before[1]["verified_day_end_resident_records"] == 12
        with pytest.raises(sqlite3.OperationalError):
            c.execute("DELETE FROM world_snapshots WHERE world_id=?", (world_id,))
        # Failed write attempt does not finish caller's read snapshot.
        assert c.in_transaction
        assert _pair(store, world_id, c) == before
    reopened = SQLiteStore(store.database_path)
    assert certify_b_physical_time_v1(reopened, world_id) == before[0]
    assert certify_b_physical_effect_v2(reopened, world_id) == before[1]


def test_borrowed_query_only_without_begin_is_not_a_pinned_snapshot(signed_world):
    store, world_id = signed_world
    with store._connect() as c:
        c.execute("PRAGMA query_only=ON")
        assert not c.in_transaction
        _must_reject_both(store, world_id, c)
        assert not c.in_transaction  # verifier did not silently BEGIN


def test_borrowed_transaction_with_query_only_off_is_rejected(signed_world):
    store, world_id = signed_world
    with store._connect() as c:
        c.execute("BEGIN")
        assert c.in_transaction
        assert c.execute("PRAGMA query_only").fetchone()[0] == 0
        _must_reject_both(store, world_id, c)
        assert c.in_transaction  # verifier did not rollback/commit


def test_borrowed_foreign_file_with_identical_signed_world_is_rejected(
    signed_world, tmp_path,
):
    store, world_id = signed_world
    foreign_path = tmp_path / "copied-but-foreign.sqlite"
    with store._connect() as source, sqlite3.connect(foreign_path) as destination:
        source.backup(destination)
    with SQLiteStore(foreign_path)._connect() as foreign:
        foreign.execute("PRAGMA query_only=ON")
        foreign.execute("BEGIN")
        # The foreign DB has the SAME world_id, tables and apparently valid
        # receipt chain; its file identity alone must prevent attestation.
        assert foreign.execute(
            "SELECT 1 FROM world_snapshots WHERE world_id=?", (world_id,)
        ).fetchone() is not None
        _must_reject_both(store, world_id, foreign)
        assert foreign.in_transaction


@pytest.mark.parametrize("dsn,uri", [
    (":memory:", False),
    ("file:foreign-audit?mode=memory&cache=shared", True),
])
def test_borrowed_memory_database_never_matches_file_store(signed_world, dsn, uri):
    store, world_id = signed_world
    with sqlite3.connect(dsn, uri=uri) as c:
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA query_only=ON")
        c.execute("BEGIN")
        _must_reject_both(store, world_id, c)
        assert c.in_transaction


def test_uncommitted_borrowed_writes_cannot_masquerade_as_read_only(
    signed_world,
):
    store, world_id = signed_world
    with store._connect() as writer:
        writer.execute("CREATE TABLE audit_probe (id INTEGER PRIMARY KEY, value INTEGER)")
        writer.execute("INSERT INTO audit_probe VALUES (1, 7)")
    with store._connect() as c:
        c.execute("BEGIN")
        c.execute("UPDATE audit_probe SET value=8 WHERE id=1")
        assert c.total_changes == 1 and c.in_transaction
        c.execute("PRAGMA query_only=ON")  # SQLite permits this AFTER DML.
        assert c.execute("PRAGMA query_only").fetchone()[0] == 1
        _must_reject_both(store, world_id, c)
        assert c.in_transaction
        assert c.execute("SELECT value FROM audit_probe").fetchone()[0] == 8
        c.execute("PRAGMA query_only=OFF")
        c.rollback()  # caller alone owns rollback
        assert c.execute("SELECT value FROM audit_probe").fetchone()[0] == 7


def test_verifier_exception_keeps_borrowed_transaction_usable(signed_world):
    store, world_id = signed_world
    with store._connect() as c:
        c.execute("PRAGMA query_only=ON")
        c.execute("BEGIN")
        original = _pair(store, world_id, c)
        for certify, blocked in CERTIFIERS:
            with pytest.raises(blocked):
                certify(store, "nonexistent-world", connection=c)
            assert c.in_transaction
            assert c.execute("PRAGMA query_only").fetchone()[0] == 1
            assert c.execute(
                "SELECT 1 FROM world_snapshots WHERE world_id=?", (world_id,)
            ).fetchone() is not None
        assert _pair(store, world_id, c) == original


def test_failed_external_writer_rollback_does_not_change_shared_proof(signed_world):
    store, world_id = signed_world
    with store._connect() as c:
        c.execute("PRAGMA query_only=ON")
        c.execute("BEGIN")
        expected = _pair(store, world_id, c)
    with pytest.raises(RuntimeError, match="injected abort"):
        with store._connect() as writer:
            writer.execute(
                "UPDATE core_activity_physical_carry_v1 "
                "SET body_snapshot_sha256='forged' WHERE world_id=?", (world_id,),
            )
            raise RuntimeError("injected abort")
    with store._connect() as c:
        c.execute("PRAGMA query_only=ON")
        c.execute("BEGIN")
        assert _pair(store, world_id, c) == expected
        assert _pair(store, world_id, c) == expected


def test_borrowed_uncommitted_schema_replacement_before_query_only_fails_closed(
    signed_world,
):
    """CREATE TABLE AS SELECT/ALTER do not increment SQLite total_changes.

    A caller may replace a proof table inside an uncommitted transaction,
    then switch query_only on. Both real certifiers must reject this borrowed
    connection even if the copied rows still form valid signed proof.
    """
    store, world_id = signed_world
    with store._connect() as c:
        c.execute("BEGIN")
        c.execute(
            "ALTER TABLE world_snapshots RENAME TO audit_original_world_snapshots"
        )
        c.execute(
            "CREATE TABLE world_snapshots AS "
            "SELECT * FROM audit_original_world_snapshots"
        )
        assert c.total_changes == 0
        c.execute("PRAGMA query_only=ON")
        assert c.in_transaction
        assert c.execute("PRAGMA query_only").fetchone()[0] == 1
        assert c.execute("SELECT 1 FROM world_snapshots WHERE world_id=?",
                         (world_id,)).fetchone() is not None
        _must_reject_both(store, world_id, c)
        assert c.in_transaction
        c.execute("PRAGMA query_only=OFF")
        c.rollback()  # caller alone owns rollback

    # The same signed world remains certified after caller-owned rollback.
    assert certify_b_physical_time_v1(store, world_id)["boundary_count"] > 0
    assert certify_b_physical_effect_v2(store, world_id)[
        "verified_day_end_resident_records"] == 12

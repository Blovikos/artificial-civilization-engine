"""QA #228 independent RED repro: uncommitted DDL bypasses borrowed DB preflight.

Threat actor: a caller owning the SQLite connection handed to a purported
read-only Core verifier. The actor cannot claim an already-dirtied connection
is a trusted observer snapshot merely by turning query_only on afterward.
An intact signed world with a DDL-only extra column makes this a guard-contract test: the verifier
must reject *prior uncommitted DDL*, not rely on broken world evidence.
NO production or specification changes.
"""
from datetime import timedelta
import sqlite3

import pytest

from app.experiments.b_livelihood_days_v1 import open_b_livelihood_world_v1
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.core_b_audit_snapshot_v1 import validate_borrowed_audit_snapshot_v1
from app.simulation.core_b_physical_effect_v2 import PhysicalEffectBlocked
from app.simulation.core_b_physical_effect_verify_v2 import (
    certify_b_physical_effect_v2,
)
from app.simulation.core_b_time_coverage_v1 import (
    BTimeCoverageBlocked, certify_b_physical_time_v1,
)
from app.simulation.resident_activity_lifecycle import ActivityBoundaryV1


@pytest.fixture(scope="module")
def genuine_signed_day(tmp_path_factory):
    path = tmp_path_factory.mktemp("qa228_ddl") / "signed.sqlite"
    store, world, people, core = open_b_livelihood_world_v1(
        path, days=90, seed=77, fatigued=False,
    )
    core.advance_to_next_boundary(
        ActivityBoundaryV1(
            world.world_id, "qa228:one-real-day",
            world.simulation_time, world.simulation_tick,
            world.simulation_time + timedelta(days=1),
        ), world, people,
    )
    assert certify_b_physical_time_v1(
        store, world.world_id,
    )["verified_day_end_resident_records"] == 12
    assert certify_b_physical_effect_v2(
        store, world.world_id,
    )["verified_day_end_resident_records"] == 12
    return path, world.world_id


@pytest.mark.parametrize("certifier,blocked", [
    (certify_b_physical_time_v1, BTimeCoverageBlocked),
    (certify_b_physical_effect_v2, PhysicalEffectBlocked),
])
def test_borrowed_uncommitted_ddl_schema_swap_must_reject_even_if_rows_intact(
    genuine_signed_day, certifier, blocked,
):
    path, world_id = genuine_signed_day
    store = SQLiteStore(path)
    with store._connect() as connection:
        connection.execute("BEGIN")
        # ADD COLUMN changes the real schema without total_changes, but
        # unlike ALTER TABLE RENAME it does NOT create a temporary SQLite
        # schema entry.  The original guard's database_list check still sees
        # only main, so a downstream proof denial cannot mask this preflight.
        connection.execute(
            "ALTER TABLE world_snapshots ADD COLUMN qa228_uncommitted_marker TEXT"
        )
        assert connection.total_changes == 0, (
            "SQLite DDL counterexample no longer reproduces"
        )
        connection.execute("PRAGMA query_only=ON")
        assert connection.in_transaction
        assert connection.execute("PRAGMA query_only").fetchone()[0] == 1
        assert connection.execute(
            "SELECT COUNT(*) FROM world_snapshots"
        ).fetchone()[0] == 1
        assert [row[1] for row in connection.execute("PRAGMA database_list")] == [
            "main"
        ], "Attack must bypass the old auxiliary-temp-schema gate"

        # REQUIRED GUARD CONTRACT: the BORROWED CONNECTION preflight must
        # reject *before* any downstream v1/v2 body or ledger checks.
        # A verifier that rejects later may still leave a broken preflight.
        # The exact same signed rows are intact in this uncommitted CTAS.
        with pytest.raises(blocked, match="Borrowed audit snapshot"):
            validate_borrowed_audit_snapshot_v1(store, connection, blocked)

        # End-to-end also must fail closed through the public Core verifier.
        with pytest.raises(blocked):
            certifier(store, world_id, connection=connection)

        # The borrowed transaction remains the CALLER's responsibility.
        assert connection.in_transaction
        connection.rollback()

    assert certify_b_physical_time_v1(
        store, world_id,
    )["verified_day_end_resident_records"] == 12
    assert certify_b_physical_effect_v2(
        store, world_id,
    )["verified_day_end_resident_records"] == 12

"""Lead #237: one SQLite snapshot for Core v1/v2 + Economy truth.
These are integration-transaction tests with deliberately stubbed certificates;
they do NOT claim to independently validate physical/economic source evidence.
"""
import sqlite3

import pytest

from app.persistence.sqlite_store import SQLiteStore
from app.experiments import b_economic_truth_report_v1 as report
from app.simulation import core_b_time_coverage_v1 as utc_core
from app.simulation import core_b_physical_effect_verify_v2 as effects_core


def test_public_audit_uses_one_read_only_transaction_for_all_three_checks(
    tmp_path, monkeypatch,
):
    store = SQLiteStore(tmp_path / "pinned-snapshot.sqlite")
    with store._connect() as c:
        c.execute("CREATE TABLE snapshot_probe (value INTEGER NOT NULL)")
        c.execute("INSERT INTO snapshot_probe VALUES (7)")
    seen = []

    def check_connection(connection):
        assert isinstance(connection, sqlite3.Connection)
        assert connection.in_transaction
        assert connection.execute("PRAGMA query_only").fetchone()[0] == 1
        assert connection.execute("SELECT value FROM snapshot_probe").fetchone()[0] == 7
        seen.append(connection)
        with pytest.raises(sqlite3.OperationalError):
            connection.execute("UPDATE snapshot_probe SET value=8")

    def v1(_store, world_id, *, required_days, connection):
        assert _store is store and world_id == "b-world" and required_days == 30
        check_connection(connection)
        return {"source": "v1"}

    def v2(_store, world_id, *, required_days, connection):
        assert _store is store and world_id == "b-world" and required_days == 30
        check_connection(connection)
        return {"source": "v2"}

    def assemble(c, world_id, coverage, effects, sha, scenario):
        check_connection(c)
        assert world_id == "b-world"
        assert coverage == {"source": "v1"} and effects == {"source": "v2"}
        assert sha == "a" * 40 and scenario["days"] == 30
        return {"contract": "integration-test-snapshot-only"}

    monkeypatch.setattr(utc_core, "certify_b_physical_time_v1", v1)
    monkeypatch.setattr(effects_core, "certify_b_physical_effect_v2", v2)
    monkeypatch.setattr(report, "_assemble", assemble)
    assert report.certify_b_economic_report_v1(
        store, "b-world", source_sha="a" * 40, scenario={"days": 30}
    ) == {"contract": "integration-test-snapshot-only"}
    assert len(seen) == 3 and seen[0] is seen[1] is seen[2]
    with store._connect() as c:
        assert c.execute("SELECT value FROM snapshot_probe").fetchone()[0] == 7


def test_core_certificate_failure_blocks_economic_assembly(tmp_path, monkeypatch):
    store = SQLiteStore(tmp_path / "failure.sqlite")
    seen = []

    def rejected(_store, world_id, *, required_days, connection):
        assert connection.in_transaction
        seen.append("v1")
        raise ValueError("Untrusted per-body physical interval")

    def unexpected(*args, **kwargs):
        seen.append("invalid")
        raise AssertionError("Must fail closed before v2 or economy")

    monkeypatch.setattr(utc_core, "certify_b_physical_time_v1", rejected)
    monkeypatch.setattr(effects_core, "certify_b_physical_effect_v2", unexpected)
    monkeypatch.setattr(report, "_assemble", unexpected)
    with pytest.raises(report.BEconomicReportUnverified, match="Pinned Core"):
        report.certify_b_economic_report_v1(
            store, "b-world", source_sha="a" * 40, scenario={"days": 90}
        )
    assert seen == ["v1"]

"""Core #241: live-journal RC3 lookup equivalence and authoritative state parity."""
from collections import Counter
from dataclasses import replace
from datetime import timedelta
import json
import sqlite3
from uuid import NAMESPACE_URL, uuid5

import pytest

from app.experiments import v3_dispatch
from app.experiments.v3_dispatch import next_slot
from app.experiments.v3_economic_slots import EconomicSlots
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.causal_time import V3_START_UTC, WorldIntervalBlocked
from app.simulation.v3_day_evidence import export_v3_day_evidence
from test_six_firm_transactional_time import _six_firms
from test_v3_day_evidence import _run_until


def _reference_next_slot(connection, world_id):
    """Unmodified pre-#241 algorithm: independent historical equivalence oracle."""
    care_table = connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='daily_recovery_decisions'"
    ).fetchone()
    for window in v3_dispatch.appointments():
        if window.phase == "care":
            completed = set()
            if care_table:
                completed = {r["actor_id"] for r in connection.execute(
                    "SELECT actor_id FROM daily_recovery_decisions WHERE world_id=? AND local_day=?",
                    (world_id, window.day),
                )}
            for index in range(12):
                actor = f"resident-{index:03d}"
                if actor not in completed:
                    key = str(uuid5(NAMESPACE_URL, f"ace:recovery:{world_id}:{actor}:{window.day}"))
                    if connection.execute("SELECT 1 FROM action_results WHERE action_id=?", (key,)).fetchone():
                        continue
                    return window, actor
        else:
            entry = EconomicSlots.next_pending(connection, world_id, window.phase, window.day)
            if entry is None:
                exists = connection.execute(
                    "SELECT 1 FROM v3_economic_slot_plan WHERE world_id=? AND phase=? LIMIT 1",
                    (world_id, window.phase),
                ).fetchone()
                if not exists:
                    raise WorldIntervalBlocked("Missing immutable economic slot plan.")
                continue
            return window, f"econ:{entry['ordinal']}"
    return None, None


PHASES = ("harvest", "prework_market", "work", "postwork_market")


def _journal(path=":memory:"):
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    connection.executescript("""
        CREATE TABLE daily_recovery_decisions (
            world_id TEXT, local_day INTEGER, actor_id TEXT
        );
        CREATE TABLE action_results (action_id TEXT PRIMARY KEY);
        CREATE TABLE v3_economic_slot_plan (
            world_id TEXT, phase TEXT, ordinal INTEGER,
            PRIMARY KEY(world_id,phase,ordinal)
        );
        CREATE TABLE v3_economic_slot_results (
            world_id TEXT, local_day INTEGER, phase TEXT, ordinal INTEGER,
            PRIMARY KEY(world_id,local_day,phase,ordinal)
        );
    """)
    connection.executemany(
        "INSERT INTO v3_economic_slot_plan VALUES(?,?,?)",
        (("world-a", phase, ordinal) for phase in PHASES for ordinal in range(2)),
    )
    connection.commit()
    return connection


def _care(connection, day):
    connection.executemany(
        "INSERT INTO daily_recovery_decisions VALUES(?,?,?)",
        (("world-a", day, f"resident-{index:03d}") for index in range(12)),
    )


def _economy(connection, day):
    connection.executemany(
        "INSERT INTO v3_economic_slot_results VALUES(?,?,?,?)",
        (("world-a", day, phase, ordinal) for phase in PHASES for ordinal in range(2)),
    )


def _same(connection):
    before = connection.total_changes
    actual = next_slot(connection, "world-a")
    assert actual == _reference_next_slot(connection, "world-a")
    assert connection.total_changes == before  # Read-only, including in a writer.
    return actual


@pytest.mark.parametrize("finished_days", [0, 1, 7, 15, 29, 30])
def test_bulk_lookup_matches_reference_at_every_calendar_prefix(finished_days):
    c = _journal()
    for day in range(finished_days):
        _care(c, day)
        _economy(c, day)
    first = _same(c)
    if finished_days == 30:
        assert first == (None, None)
    else:
        assert (first[0].day, first[0].phase, first[1]) == (
            finished_days, "care", "resident-000",
        )
        _care(c, finished_days)
        second = _same(c)
        assert (second[0].day, second[0].phase, second[1]) == (
            finished_days, "harvest", "econ:0",
        )
        c.execute(
            "INSERT INTO v3_economic_slot_results VALUES(?,?,?,?)",
            ("world-a", finished_days, "harvest", 0),
        )
        third = _same(c)
        assert (third[0].day, third[0].phase, third[1]) == (
            finished_days, "harvest", "econ:1",
        )
    c.close()


def test_persisted_early_hole_reappears_after_reopen_not_masked_by_cursor(tmp_path):
    path = tmp_path / "journal.sqlite3"
    c = _journal(path)
    for day in range(16):
        _care(c, day)
        _economy(c, day)
    c.commit()
    assert _same(c)[0].day == 16
    # An earlier durable result is missing despite later completed days.
    c.execute(
        """DELETE FROM v3_economic_slot_results
           WHERE world_id=? AND local_day=? AND phase=? AND ordinal=?""",
        ("world-a", 7, "prework_market", 1),
    )
    c.commit()
    c.close()
    reopened = sqlite3.connect(path)
    reopened.row_factory = sqlite3.Row
    appointment, token = _same(reopened)
    assert (appointment.day, appointment.phase, token) == (
        7, "prework_market", "econ:1",
    )
    reopened.close()


def test_action_result_fallback_and_uncommitted_decision_rollback():
    c = _journal()
    action_id = str(uuid5(NAMESPACE_URL, "ace:recovery:world-a:resident-000:0"))
    c.execute("INSERT INTO action_results VALUES(?)", (action_id,))
    c.commit()
    assert _same(c)[1] == "resident-001"
    c.execute("BEGIN IMMEDIATE")
    c.execute(
        "INSERT INTO daily_recovery_decisions VALUES(?,?,?)",
        ("world-a", 0, "resident-001"),
    )
    assert _same(c)[1] == "resident-002"  # Writer sees its own pending receipt.
    c.execute("ROLLBACK")
    assert _same(c)[1] == "resident-001"  # Not cached across a fault.
    # Idempotent replay of a previously committed action ID does not add a vote.
    c.execute("INSERT OR IGNORE INTO action_results VALUES(?)", (action_id,))
    assert _same(c)[1] == "resident-001"
    c.close()


def test_missing_immutable_phase_plan_remains_fail_closed():
    c = _journal()
    _care(c, 0)
    c.execute("DELETE FROM v3_economic_slot_plan WHERE phase='harvest'")
    with pytest.raises(WorldIntervalBlocked, match="Missing immutable economic slot plan"):
        next_slot(c, "world-a")
    with pytest.raises(WorldIntervalBlocked, match="Missing immutable economic slot plan"):
        _reference_next_slot(c, "world-a")
    c.close()


def _authoritative_signature(store, world_id):
    world = store.load_world(world_id).model_dump(mode="json")
    bodies = tuple(
        store.load_character(f"resident-{index:03d}").body.model_dump(mode="json")
        for index in range(12)
    )
    with store._connect() as c:
        balances = tuple(
            (row["account_id"], row["balance_minor"])
            for row in c.execute(
                "SELECT account_id,balance_minor FROM economic_accounts "
                "WHERE world_id=? ORDER BY account_id", (world_id,),
            )
        )
        stock = Counter()
        for row in c.execute(
            "SELECT quantity,stack_json FROM organization_resources WHERE world_id=?",
            (world_id,),
        ):
            data = json.loads(row["stack_json"])
            stock[data["resource_type"]] += row["quantity"]
        counts = tuple(
            c.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            for table in (
                "world_events", "action_results", "economic_ledger_entries",
                "core_world_intervals_v1", "v3_economic_slot_results",
                "core_v3_day_bodies_v1",
            )
        )
    evidence = export_v3_day_evidence(store, world_id, require_complete=False)
    proof = (
        evidence["opening_resident_samples"], evidence["day_end_resident_samples"],
        tuple((day["day_index"], tuple(
            (p["resident_id"], p["body"]) for p in day["residents"]
        )) for day in evidence["boundaries"]),
    )
    return world, bodies, balances, tuple(sorted(stock.items())), counts, proof


def test_real_one_day_reference_and_batched_path_have_identical_world_and_body(
    tmp_path, monkeypatch,
):
    """Clone the same initial SQLite bytes; compare committed state, not mocks."""
    f = _six_firms(tmp_path / "paired-fixture", h=6, fee=0, regeneration=6)
    optimized = f.dispatcher()
    clone_path = tmp_path / "reference.sqlite3"
    with f.store._connect() as src, sqlite3.connect(clone_path) as dst:
        src.backup(dst)
    legacy_store = SQLiteStore(clone_path)
    legacy_fixture = replace(f, store=legacy_store, world=legacy_store.load_world(f.world.world_id))
    legacy = legacy_fixture.dispatcher()
    with monkeypatch.context() as patch:
        patch.setattr(v3_dispatch, "next_slot", _reference_next_slot)
        _run_until(legacy, V3_START_UTC + timedelta(days=1))
    _run_until(optimized, V3_START_UTC + timedelta(days=1))
    assert _authoritative_signature(f.store, f.world.world_id) == (
        _authoritative_signature(legacy_store, f.world.world_id)
    )

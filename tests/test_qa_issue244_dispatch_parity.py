"""Independent QA #244: old/new RC3 dispatcher differential and negative controls.

This file deliberately implements the main@299ceb5f reference separately from
Core PR #243's own parity tests. It does not modify any production mechanism.
"""
from dataclasses import replace
from datetime import timedelta
from types import MethodType
from uuid import NAMESPACE_URL, uuid5, uuid4 as original_uuid4, UUID
from itertools import count
import random
import sqlite3
import sys

import pytest

from app.experiments import v3_dispatch
from app.experiments.v3_economic_slots import EconomicSlots
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.causal_time import (
    CoreWorldIntervalRequestV1, V3_START_UTC, V3_END_UTC,
    WorldIntervalBlocked,
)
from app.simulation.v3_day_evidence import (
    assert_rc3_enrollment, export_v3_day_evidence,
)
from test_six_firm_transactional_time import _six_firms
from test_v3_day_evidence import _run_until


PHASES = ("harvest", "prework_market", "work", "postwork_market")
ORDINALS = (0, 2, 5)


def _pre241_next_slot(connection, world_id):
    """Exact selection semantics from main@299ceb5f before #243."""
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
                    if connection.execute(
                        "SELECT 1 FROM action_results WHERE action_id=?", (key,)
                    ).fetchone():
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


def _journal():
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    c.executescript("""
        CREATE TABLE daily_recovery_decisions(world_id TEXT,local_day INTEGER,actor_id TEXT);
        CREATE TABLE action_results(action_id TEXT PRIMARY KEY);
        CREATE TABLE v3_economic_slot_plan(
            world_id TEXT,phase TEXT,ordinal INTEGER,
            PRIMARY KEY(world_id,phase,ordinal));
        CREATE TABLE v3_economic_slot_results(
            world_id TEXT,local_day INTEGER,phase TEXT,ordinal INTEGER,
            PRIMARY KEY(world_id,local_day,phase,ordinal));
    """)
    c.executemany(
        "INSERT INTO v3_economic_slot_plan VALUES(?,?,?)",
        ((world, phase, ordinal)
         for world in ("qa-world", "foreign-world")
         for phase in PHASES for ordinal in ORDINALS),
    )
    c.commit()
    return c


def _compare_selectors(c):
    observed = v3_dispatch.next_slot(c, "qa-world")
    expected = _pre241_next_slot(c, "qa-world")
    assert observed == expected, (observed, expected)
    return observed


@pytest.mark.parametrize("seed", (7, 77, 2026))
def test_randomized_holes_out_of_order_ordinals_foreign_receipts_and_replay(seed):
    """Differential: earliest unresolved, never a completed/latest cursor."""
    rng = random.Random(seed)
    c = _journal()
    for _ in range(18):
        c.execute("DELETE FROM daily_recovery_decisions")
        c.execute("DELETE FROM v3_economic_slot_results")
        c.execute("DELETE FROM action_results")
        finished = rng.randrange(31)
        c.executemany(
            "INSERT INTO daily_recovery_decisions VALUES(?,?,?)",
            (("qa-world", day, f"resident-{i:03d}")
             for day in range(finished) for i in range(12)),
        )
        c.executemany(
            "INSERT INTO v3_economic_slot_results VALUES(?,?,?,?)",
            (("qa-world", day, phase, ordinal)
             for day in range(finished) for phase in PHASES for ordinal in ORDINALS),
        )
        # An earlier committed hole overrides later completed days.
        if finished > 0:
            damaged = rng.randrange(finished)
            if rng.randrange(2):
                c.execute(
                    "DELETE FROM daily_recovery_decisions "
                    "WHERE world_id=? AND local_day=? AND actor_id=?",
                    ("qa-world", damaged, f"resident-{rng.randrange(12):03d}"),
                )
            else:
                c.execute(
                    "DELETE FROM v3_economic_slot_results WHERE world_id=? "
                    "AND local_day=? AND phase=? AND ordinal=?",
                    ("qa-world", damaged, rng.choice(PHASES), rng.choice(ORDINALS)),
                )
        # Other worlds' receipts must not complete this world's slot.
        c.execute(
            "INSERT INTO daily_recovery_decisions VALUES(?,?,?)",
            ("foreign-world", finished, "resident-000"),
        )
        c.execute(
            "INSERT INTO v3_economic_slot_results VALUES(?,?,?,?)",
            ("foreign-world", finished, "harvest", 0),
        )
        # Idempotent fallback for exactly the owning world's action ID.
        if rng.randrange(2) and finished < 30:
            key = str(uuid5(NAMESPACE_URL, f"ace:recovery:qa-world:resident-000:{finished}"))
            c.execute("INSERT INTO action_results VALUES(?)", (key,))
        _compare_selectors(c)
        c.commit()

    # A missing plan is a hard failure, not a completed economic window.
    c.execute("DELETE FROM v3_economic_slot_plan WHERE world_id='qa-world' AND phase='harvest'")
    c.execute("DELETE FROM daily_recovery_decisions WHERE world_id='qa-world'")
    c.executemany(
        "INSERT INTO daily_recovery_decisions VALUES(?,?,?)",
        (("qa-world", 0, f"resident-{i:03d}") for i in range(12)),
    )
    with pytest.raises(WorldIntervalBlocked, match="Missing immutable economic slot plan"):
        v3_dispatch.next_slot(c, "qa-world")
    with pytest.raises(WorldIntervalBlocked, match="Missing immutable economic slot plan"):
        _pre241_next_slot(c, "qa-world")
    c.close()


def test_writer_uncommitted_then_rollback_is_invisible_to_other_connection(tmp_path):
    """Same-transaction view may see receipt; other connection cannot."""
    path = tmp_path / "journal.sqlite3"
    seed = _journal()
    with sqlite3.connect(path) as out:
        seed.backup(out)
    seed.close()
    writer = sqlite3.connect(path, timeout=1)
    reader = sqlite3.connect(path, timeout=1)
    writer.row_factory = reader.row_factory = sqlite3.Row
    assert _compare_selectors(reader)[1] == "resident-000"
    writer.execute("BEGIN IMMEDIATE")
    writer.execute(
        "INSERT INTO daily_recovery_decisions VALUES(?,?,?)",
        ("qa-world", 0, "resident-000"),
    )
    assert _compare_selectors(writer)[1] == "resident-001"
    assert _compare_selectors(reader)[1] == "resident-000"
    writer.rollback()
    assert _compare_selectors(reader)[1] == "resident-000"
    writer.execute(
        "INSERT INTO daily_recovery_decisions VALUES(?,?,?)",
        ("qa-world", 0, "resident-000"),
    )
    writer.commit()
    assert _compare_selectors(reader)[1] == "resident-001"
    writer.close()
    reader.close()
    reopened = sqlite3.connect(path)
    reopened.row_factory = sqlite3.Row
    assert _compare_selectors(reopened)[1] == "resident-001"
    reopened.close()


def _pre241_step(self):
    """Unmodified main@299ceb5f step behavior, including 12 independent reads."""
    world = self.store.load_world(self.world_id)
    people = [self.store.load_character(f"resident-{index:03d}") for index in range(12)]
    if world is None or any(p is None for p in people):
        raise WorldIntervalBlocked("Incomplete persisted study population.")
    if not V3_START_UTC <= world.simulation_time < V3_END_UTC:
        raise WorldIntervalBlocked("Study head outside dispatch horizon.")
    with self.store._connect() as connection:
        assert_rc3_enrollment(connection, self.world_id, required=True)
    self.core.drain_due_at_head(world, people)
    with self.store._connect() as connection:
        first, actor = v3_dispatch.next_slot(connection, self.world_id)
    if first is not None and world.simulation_time >= first.opens:
        if first.phase != "care":
            return self.economic.run(world, first, actor)
        if world.simulation_time >= first.closes and first.phase == "care":
            with self.store._connect() as connection:
                connection.execute("BEGIN IMMEDIATE")
                assert_rc3_enrollment(connection, self.world_id, required=True)
                persisted = connection.execute(
                    "SELECT state_json FROM world_snapshots WHERE world_id=?", (self.world_id,)
                ).fetchone()
                if persisted["state_json"] != world.model_dump_json() or v3_dispatch.next_slot(
                    connection, self.world_id
                ) != (first, actor):
                    raise WorldIntervalBlocked("Stale care appointment during recovery.")
                connection.execute(
                    """INSERT INTO daily_recovery_decisions
                       (world_id,actor_id,local_day,decision,action_id) VALUES (?,?,?,?,NULL)""",
                    (self.world_id, actor, first.day, "missed_due_to_real_clock"),
                )
            return first
        if first.phase == "care":
            return self.care.run_day(world, first.day, [actor])
    boundary = first.opens if first is not None else V3_END_UTC
    cap = min(3600, int((boundary - world.simulation_time).total_seconds()))
    request = CoreWorldIntervalRequestV1(
        world_id=self.world_id, interval_id=f"{v3_dispatch.CALENDAR_VERSION}:{world.simulation_tick}",
        start_utc=world.simulation_time, expected_tick=world.simulation_tick,
        max_seconds=cap,
    )
    return self.core.commit(request, world, people)


# Full table-level parity, excluding only volatile wall-clock SQLite saved_at.
# Important: compare event IDs, event payload, sequence, receipts, cash,
# per-stack resources and 12-body evidence, NOT only aggregate counts.
DOMAIN_TABLES = (
    "world_snapshots", "character_snapshots", "world_events", "action_results",
    "economic_accounts", "economic_ledger_entries", "organization_resources",
    "enterprise_purchases", "enterprise_offers", "household_food_consumption",
    "v3_economic_slot_plan", "v3_economic_slot_intents", "v3_economic_slot_results",
    "daily_recovery_decisions", "core_world_intervals_v1",
    "core_v3_day_boundaries_v1", "core_v3_day_bodies_v1",
    "renewable_harvests", "production_payroll_attributions",
    "harvest_service_payments_v1", "core_v3_economic_action_identities_v1",
)


def _domain_fingerprint(store):
    result = {}
    with store._connect() as c:
        existing = {r["name"] for r in c.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )}
        for table in DOMAIN_TABLES:
            if table not in existing:
                result[table] = None
                continue
            cols = [r["name"] for r in c.execute(f"PRAGMA table_info({table})")
                    if r["name"] != "saved_at"]
            fields = ",".join('"' + column + '"' for column in cols)
            rows = [tuple(r) for r in c.execute(f"SELECT {fields} FROM {table}")]
            result[table] = sorted(rows, key=repr)
    return result


def _control_generated_event_ids(monkeypatch):
    """Reset UUID4 factory per cloned world: IDs, order and reference chains
    must now match exactly rather than failing due to independent OS entropy.
    Only the QA test environment changes, never production.
    """
    serial = count(1)
    def _uuid4():
        return UUID(int=next(serial), version=4)
    for mod in tuple(sys.modules.values()):
        if (getattr(mod, "__name__", "").startswith("app.")
                and getattr(mod, "uuid4", None) is original_uuid4):
            monkeypatch.setattr(mod, "uuid4", _uuid4)


def test_independent_old_oldest_first_vs_new_full_30day_byte_parity(tmp_path, monkeypatch):
    """Exactly one bounded 30-day clone pair; no live LLM, no 80-world study."""
    f = _six_firms(tmp_path / "source", h=6, fee=0, regeneration=0)
    current = f.dispatcher()
    legacy_path = tmp_path / "legacy.sqlite3"
    with f.store._connect() as src, sqlite3.connect(legacy_path) as dst:
        src.backup(dst)
    legacy_store = SQLiteStore(legacy_path)
    old_f = replace(f, store=legacy_store, world=legacy_store.load_world(f.world.world_id))
    old = old_f.dispatcher()
    old.step = MethodType(_pre241_step, old)
    with monkeypatch.context() as patch:
        _control_generated_event_ids(patch)
        patch.setattr(v3_dispatch, "next_slot", _pre241_next_slot)
        _run_until(old, V3_END_UTC)
    with monkeypatch.context() as patch:
        _control_generated_event_ids(patch)
        _run_until(current, V3_END_UTC)

    a = _domain_fingerprint(legacy_store)
    b = _domain_fingerprint(f.store)
    assert a.keys() == b.keys()
    for table in DOMAIN_TABLES:
        assert a[table] == b[table], f"30-day old/new mismatch in {table}"
    old_evidence = export_v3_day_evidence(legacy_store, f.world.world_id)
    new_evidence = export_v3_day_evidence(f.store, f.world.world_id)
    assert old_evidence == new_evidence
    assert new_evidence["day_end_resident_samples"] == 360
    assert len(new_evidence["boundaries"]) == 31
    assert f.store.load_world(f.world.world_id).simulation_time == V3_END_UTC


def test_batch_read_stale_twelfth_body_cannot_commit_clock_or_ledger(tmp_path, monkeypatch):
    """Privileged SQL writer racing between grouped read and 12-body Core CAS."""
    f = _six_firms(tmp_path / "race", h=6, fee=0, regeneration=0)
    dispatcher = f.dispatcher()
    before_world = f.store.load_world(f.world.world_id)
    before = _domain_fingerprint(f.store)
    original_commit = dispatcher.core.commit
    raced = []

    def race(request, world, people):
        mutated = people[11].model_copy(deep=True)
        mutated.body.hunger = min(1.0, mutated.body.hunger + 0.019)
        with f.store._connect() as c:
            c.execute("BEGIN IMMEDIATE")
            c.execute(
                "UPDATE character_snapshots SET state_json=? WHERE character_id=?",
                (mutated.model_dump_json(), mutated.character_id),
            )
        raced.append(mutated)
        return original_commit(request, world, people)

    monkeypatch.setattr(dispatcher.core, "commit", race)
    with pytest.raises(WorldIntervalBlocked, match="Stale|incomplete|foreign"):
        dispatcher.step()
    assert len(raced) == 1
    after = _domain_fingerprint(f.store)
    assert f.store.load_world(f.world.world_id) == before_world
    for table in DOMAIN_TABLES:
        if table != "character_snapshots":
            assert after[table] == before[table], table
    assert after["character_snapshots"] != before["character_snapshots"]

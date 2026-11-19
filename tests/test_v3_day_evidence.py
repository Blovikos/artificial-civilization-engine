"""Core #158: real dispatcher UTC body evidence; no scientific cohort execution."""
from dataclasses import replace
from datetime import timedelta
import json
import sqlite3

import pytest

from app.experiments.v3_dispatch import StudyDispatcher
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.causal_time import (
    CoreWorldIntervalRequestV1, V3_END_UTC, V3_START_UTC, WorldIntervalBlocked,
)
from app.simulation.engine import SimulationEngine
from app.simulation.v3_day_evidence import CONTRACT, export_v3_day_evidence
from test_six_firm_transactional_time import _six_firms, _denial, _exercise


def _run_until(dispatcher, when, limit=4700):
    for _ in range(limit):
        world = dispatcher.store.load_world(dispatcher.world_id)
        if world.simulation_time == when:
            return world
        if world.simulation_time > when:
            raise AssertionError("Dispatcher skipped the actual requested UTC head.")
        dispatcher.step()
    raise AssertionError("Dispatcher did not reach the committed UTC boundary.")


def _bodies(store, world_id):
    return {
        f"resident-{i:03d}":
            store.load_character(f"resident-{i:03d}").body.model_dump(mode="json")
        for i in range(12)
    }


def _rows(store, world_id):
    with store._connect() as c:
        return (
            c.execute("SELECT COUNT(*) FROM core_v3_day_boundaries_v1 WHERE world_id=?",
                      (world_id,)).fetchone()[0],
            c.execute("SELECT COUNT(*) FROM core_v3_day_bodies_v1 WHERE world_id=?",
                      (world_id,)).fetchone()[0],
        )


def test_real_dispatcher_captures_opening_and_one_midnight_then_reopens(tmp_path):
    f = _six_firms(tmp_path / "day-one", h=6, fee=0)
    opening = _bodies(f.store, f.world.world_id)
    d = f.dispatcher()
    assert _rows(f.store, f.world.world_id) == (0, 0)
    first = d.step()
    assert first.duration_seconds == 3600
    evidence = export_v3_day_evidence(f.store, f.world.world_id,
                                      require_complete=False)
    assert evidence["contract"] == CONTRACT
    assert evidence["opening_resident_samples"] == 12
    assert evidence["day_end_resident_samples"] == 0
    assert {x["resident_id"]: x["body"] for x in evidence["boundaries"][0]["residents"]} == opening
    _run_until(d, V3_START_UTC + timedelta(days=1))
    proof = export_v3_day_evidence(f.store, f.world.world_id,
                                   require_complete=False)
    assert _rows(f.store, f.world.world_id) == (2, 24)
    assert proof["day_end_resident_samples"] == 12
    day = proof["boundaries"][1]
    assert day["boundary_utc"] == (V3_START_UTC + timedelta(days=1)).isoformat()
    assert day["cause_kind"] in ("action", "quiet")
    assert {x["resident_id"]: x["body"] for x in day["residents"]} == _bodies(
        f.store, f.world.world_id,
    )
    assert "cognition" not in json.dumps(proof)
    assert "memory_ids" not in json.dumps(proof)
    with pytest.raises(WorldIntervalBlocked, match="360"):
        export_v3_day_evidence(f.store, f.world.world_id)

    reopened = SQLiteStore(f.store.database_path)
    restart = replace(f, store=reopened, world=reopened.load_world(f.world.world_id))
    again = restart.dispatcher()
    assert export_v3_day_evidence(reopened, f.world.world_id,
                                  require_complete=False) == proof
    before = _rows(reopened, f.world.world_id)
    again.step()
    assert _rows(reopened, f.world.world_id) == before


def test_last_minute_action_exact_midnight_and_crossing_rejected(tmp_path):
    f = _six_firms(tmp_path / "last-minute", h=6, fee=0)
    d = f.dispatcher()
    _run_until(d, V3_START_UTC + timedelta(hours=23))
    engine = SimulationEngine(f.store, v3_domain_time=d.core.domain_time)
    for minute in range(59):
        world = f.store.load_world(f.world.world_id)
        people = [f.store.load_character(f"resident-{i:03d}") for i in range(12)]
        result = engine.step(world, people[0], _denial(f, f"day1-denial-{minute}"),
                             world_characters=people)
        assert result.result.accepted is False
    world = f.store.load_world(f.world.world_id)
    people = [f.store.load_character(f"resident-{i:03d}") for i in range(12)]
    assert world.simulation_time == V3_START_UTC + timedelta(hours=23, minutes=59)
    before = (world.model_dump_json(), _bodies(f.store, f.world.world_id),
              _rows(f.store, f.world.world_id))
    with pytest.raises((ValueError, WorldIntervalBlocked)):
        engine.step(world, people[0], _exercise(f, "cross-midnight", 120),
                    world_characters=people)
    assert f.store.load_world(f.world.world_id).model_dump_json() == before[0]
    assert _bodies(f.store, f.world.world_id) == before[1]
    assert _rows(f.store, f.world.world_id) == before[2]

    result = engine.step(world, people[0], _denial(f, "exact-midnight"),
                         world_characters=people)
    assert result.result.accepted is False
    assert f.store.load_world(f.world.world_id).simulation_time == (
        V3_START_UTC + timedelta(days=1)
    )
    assert _rows(f.store, f.world.world_id) == (2, 24)
    prior = _rows(f.store, f.world.world_id)
    persisted = f.store.load_world(f.world.world_id)
    saved_people = [f.store.load_character(f"resident-{i:03d}") for i in range(12)]
    replay = engine.step(persisted, saved_people[0], _denial(f, "exact-midnight"),
                         world_characters=saved_people)
    assert replay.result == result.result and replay.events == []
    assert _rows(f.store, f.world.world_id) == prior


def test_failed_sql_after_boundary_insert_rolls_back_twelve_clock_and_receipts(
    tmp_path, monkeypatch,
):
    from app.simulation import v3_day_evidence
    f = _six_firms(tmp_path / "fault-at-midnight", h=6, fee=0)
    d = f.dispatcher()
    original = v3_day_evidence._append_boundary
    hits = []

    def faulty(*args, **kwargs):
        day = args[3]
        original(*args, **kwargs)
        if day == 1:
            hits.append(day)
            raise sqlite3.OperationalError("fault after 12 day-end SQL rows")

    monkeypatch.setattr(v3_day_evidence, "_append_boundary", faulty)
    for _ in range(200):
        old_world = f.store.load_world(f.world.world_id)
        old_bodies = _bodies(f.store, f.world.world_id)
        old_rows = _rows(f.store, f.world.world_id)
        with f.store._connect() as c:
            old_events = c.execute(
                "SELECT COUNT(*) FROM world_events WHERE world_id=?",
                (f.world.world_id,),
            ).fetchone()[0]
        try:
            d.step()
        except sqlite3.OperationalError as exc:
            assert "after 12 day-end" in str(exc)
            break
    else:
        raise AssertionError("Failed to reach fault-injected midnight.")
    assert hits == [1]
    assert f.store.load_world(f.world.world_id) == old_world
    assert _bodies(f.store, f.world.world_id) == old_bodies
    assert _rows(f.store, f.world.world_id) == old_rows
    with f.store._connect() as c:
        assert c.execute("SELECT COUNT(*) FROM world_events WHERE world_id=?",
                         (f.world.world_id,)).fetchone()[0] == old_events
    monkeypatch.setattr(v3_day_evidence, "_append_boundary", original)
    _run_until(d, V3_START_UTC + timedelta(days=1), limit=4)
    assert _rows(f.store, f.world.world_id) == (2, 24)


def test_append_only_incomplete_history_rejected_without_backfill(tmp_path):
    f = _six_firms(tmp_path / "tamper", h=6, fee=0)
    d = f.dispatcher()
    _run_until(d, V3_START_UTC + timedelta(days=1))
    with f.store._connect() as c:
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            c.execute("""UPDATE core_v3_day_bodies_v1 SET body_json='{}'
                         WHERE world_id=? AND day_index=1""", (f.world.world_id,))
        # Deliberately simulate a privileged database operator deleting the
        # guard and one row. Core must fail rather than silently regenerate it.
        c.execute("DROP TRIGGER immutable_core_v3_day_bodies_v1_delete")
        c.execute("""DELETE FROM core_v3_day_bodies_v1
                     WHERE world_id=? AND day_index=1 AND resident_id='resident-011'""",
                  (f.world.world_id,))
    with pytest.raises(WorldIntervalBlocked, match="twelve"):
        export_v3_day_evidence(f.store, f.world.world_id, require_complete=False)
    before = f.store.load_world(f.world.world_id)
    with pytest.raises(WorldIntervalBlocked, match="Incomplete prior"):
        d.step()
    assert f.store.load_world(f.world.world_id) == before


def test_one_bounded_offline_dispatcher_world_has_360_real_body_samples(tmp_path):
    """One deterministic E2E fixture, NOT the 80-world RC3 research series."""
    # Temporary issue #241 diagnostic only; remove before final candidate.
    import cProfile
    import io
    import pstats
    import time
    import warnings
    from collections import Counter, defaultdict
    from app.experiments import v3_dispatch

    phases = defaultdict(float)
    counts = Counter()
    sql_counts = Counter()
    start = time.perf_counter()
    f = _six_firms(tmp_path / "full-30", h=6, fee=0, regeneration=0)
    phases["fixture"] = time.perf_counter() - start
    start = time.perf_counter()
    dispatcher = f.dispatcher()
    phases["dispatcher_init"] = time.perf_counter() - start

    original_connect = f.store._connect
    original_load_world = f.store.load_world
    original_load_character = f.store.load_character
    original_next_slot = v3_dispatch.next_slot
    original_step = dispatcher.step

    def timed(label, fn):
        def run(*args, **kwargs):
            counts[label] += 1
            t = time.perf_counter()
            try:
                return fn(*args, **kwargs)
            finally:
                phases[label] += time.perf_counter() - t
        return run

    def connect():
        counts["connect"] += 1
        t = time.perf_counter()
        c = original_connect()
        phases["connect"] += time.perf_counter() - t
        def trace(statement):
            counts["sql"] += 1
            words = statement.strip().split(None, 2)
            sql_counts[words[0].upper() if words else "EMPTY"] += 1
        c.set_trace_callback(trace)
        return c

    f.store._connect = connect
    f.store.load_world = timed("load_world", original_load_world)
    f.store.load_character = timed("load_character", original_load_character)
    v3_dispatch.next_slot = timed("next_slot", original_next_slot)
    dispatcher.step = timed("step", original_step)
    cpu_start = time.process_time()
    t0 = time.perf_counter()
    profile = cProfile.Profile()
    try:
        profile.enable()
        _run_until(dispatcher, V3_END_UTC)
    finally:
        profile.disable()
        v3_dispatch.next_slot = original_next_slot
        f.store._connect = original_connect
        f.store.load_world = original_load_world
        f.store.load_character = original_load_character
        dispatcher.step = original_step
    phases["run_wall"] = time.perf_counter() - t0
    phases["run_cpu"] = time.process_time() - cpu_start
    start = time.perf_counter()
    evidence = export_v3_day_evidence(f.store, f.world.world_id)
    phases["export"] = time.perf_counter() - start
    summary = io.StringIO()
    pstats.Stats(profile, stream=summary).sort_stats("cumulative").print_stats(18)
    warnings.warn("ACE241_PROFILE phases=" + str(dict(phases))
                  + " counts=" + str(dict(counts))
                  + " sql_ops=" + str(dict(sql_counts))
                  + "\\n" + summary.getvalue(), UserWarning)
    assert evidence["complete"] is True
    assert evidence["opening_resident_samples"] == 12
    assert evidence["day_end_resident_samples"] == 360
    assert len(evidence["boundaries"]) == 31
    assert _rows(f.store, f.world.world_id) == (31, 372)
    assert [e["day_index"] for e in evidence["boundaries"]] == list(range(31))
    assert all(len(e["residents"]) == 12 for e in evidence["boundaries"])
    assert evidence["boundaries"][-1]["boundary_utc"] == V3_END_UTC.isoformat()
    assert evidence["persisted_head_utc"] == V3_END_UTC.isoformat()
    assert evidence["boundaries"][-1]["cause_kind"] == "quiet"
    assert f.store.load_world(f.world.world_id).simulation_time == V3_END_UTC
    assert f.store.load_world(f.world.world_id).simulation_tick > 0
    reopened = SQLiteStore(f.store.database_path)
    assert export_v3_day_evidence(reopened, f.world.world_id) == evidence
    with pytest.raises(WorldIntervalBlocked):
        StudyDispatcher(replace(f, store=reopened)).step()

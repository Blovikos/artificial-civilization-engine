"""#217: independent proof that ALL persisted B bodies received true UTC intervals.

This intentionally refuses to re-label old demand-notice daily hunger as time.
"""
from datetime import timedelta
import json

import pytest

from app.persistence.sqlite_store import SQLiteStore
from app.simulation.core_b_time_coverage_v1 import (
    BTimeCoverageBlocked, B_TIME_COVERAGE_CONTRACT_V1,
    certify_b_physical_time_v1,
)
from app.simulation.resident_activity_lifecycle import ActivityBoundaryV1
from app.simulation.resident_livelihood_dispatcher_v1 import (
    ExplicitOfflineLivelihoodFixtureV1,
)
from test_resident_livelihood_dispatcher_v1 import upgraded


def progress(core, world, people, seconds):
    target = world.simulation_time + timedelta(seconds=seconds)
    while world.simulation_time < target:
        core.advance_to_next_boundary(ActivityBoundaryV1(
            world.world_id, "coverage:" + str(world.simulation_tick),
            world.simulation_time, world.simulation_tick, target,
        ), world, people)


def test_all_twelve_idle_bodies_real_two_days_and_read_only_restart(tmp_path):
    data, core, dispatcher = upgraded(tmp_path)
    store, world, people = data[:3]
    start = world.simulation_time
    ages = {p.character_id: p.body.age_days for p in people}
    # A genuinely paid 100-s shift clears the opening production order;
    # everyone (including eleven never offered work) ages for that interval.
    started = dispatcher.invite(world, people, people[1].character_id,
        ExplicitOfflineLivelihoodFixtureV1(preference=("work",)))
    assert started["status"] == "active"
    progress(core, world, people, 100)
    # Then 48h with no resident actions or scripted grants.
    progress(core, world, people, 2 * 86400)
    result = certify_b_physical_time_v1(store, world.world_id, required_days=2)
    assert result["contract_version"] == B_TIME_COVERAGE_CONTRACT_V1
    assert result["virtual_days_elapsed"] == 2
    assert result["from_utc"] == start.isoformat()
    assert result["head_utc"] == world.simulation_time.isoformat()
    assert set(result["charged_seconds_per_resident"]) == {
        p.character_id for p in people
    }
    assert set(result["charged_seconds_per_resident"].values()) == {172900}
    assert result["physical_person_seconds"] == 172900 * 12
    assert len(result["complete_day_end_checkpoints"]) == 2
    assert all(p.body.age_days == pytest.approx(ages[p.character_id] + 172900 / 86400)
               for p in people)
    with store._connect() as c:
        before = (c.execute("SELECT COUNT(*) FROM core_activity_boundaries_v1").fetchone()[0],
                  c.execute("SELECT COUNT(*) FROM core_activity_physical_receipts_v1").fetchone()[0],
                  c.execute("SELECT COUNT(*) FROM core_activity_day_snapshots_v1").fetchone()[0])
    for _ in range(2):
        assert certify_b_physical_time_v1(
            SQLiteStore(store.database_path), world.world_id, required_days=2
        ) == result
    with store._connect() as c:
        after = (c.execute("SELECT COUNT(*) FROM core_activity_boundaries_v1").fetchone()[0],
                 c.execute("SELECT COUNT(*) FROM core_activity_physical_receipts_v1").fetchone()[0],
                 c.execute("SELECT COUNT(*) FROM core_activity_day_snapshots_v1").fetchone()[0])
    assert before == after
    assert [store.load_character(p.character_id) for p in people] == people


def test_paid_action_and_uninvited_11_share_exact_same_clock(tmp_path):
    data, core, dispatcher = upgraded(tmp_path)
    store, world, people = data[:3]
    started = dispatcher.invite(
        world, people, people[1].character_id,
        ExplicitOfflineLivelihoodFixtureV1(preference=("work",)),
    )
    assert started["status"] == "active"
    progress(core, world, people, 100)
    result = certify_b_physical_time_v1(store, world.world_id)
    assert result["boundary_count"] == 1
    assert set(result["charged_seconds_per_resident"].values()) == {100}
    assert result["complete_day_end_checkpoints"] == []


@pytest.mark.parametrize("attack", [
    "missing_physical", "forged_seconds", "stray_physical",
    "missing_day", "foreign_day", "bad_head", "bad_body_cas",
    "gap_boundary", "mixed_rc3",
])
def test_corrupted_receipts_or_body_or_day_cannot_certify(tmp_path, attack):
    data, core, dispatcher = upgraded(tmp_path)
    store, world, people = data[:3]
    started = dispatcher.invite(world, people, people[1].character_id,
        ExplicitOfflineLivelihoodFixtureV1(preference=("work",)))
    assert started["status"] == "active"
    progress(core, world, people, 100)
    progress(core, world, people, 86400)
    assert certify_b_physical_time_v1(store, world.world_id, required_days=1)
    with store._connect() as c:
        if attack == "missing_physical":
            c.execute("DELETE FROM core_activity_physical_receipts_v1 WHERE rowid=("
                      "SELECT MIN(rowid) FROM core_activity_physical_receipts_v1)")
        elif attack == "forged_seconds":
            row = c.execute("SELECT rowid,receipt_json FROM "
                            "core_activity_physical_receipts_v1 LIMIT 1").fetchone()
            forged = json.loads(row["receipt_json"])
            forged["elapsed_seconds"] += 60
            c.execute("UPDATE core_activity_physical_receipts_v1 SET receipt_json=? "
                      "WHERE rowid=?", (json.dumps(forged), row["rowid"]))
        elif attack == "stray_physical":
            row = c.execute("SELECT world_id,actor_id,receipt_json FROM "
                            "core_activity_physical_receipts_v1 LIMIT 1").fetchone()
            c.execute("INSERT INTO core_activity_physical_receipts_v1 VALUES(?,?,?,?)",
                      (row["world_id"], "orphan-boundary", row["actor_id"], row["receipt_json"]))
        elif attack == "missing_day":
            c.execute("DELETE FROM core_activity_day_snapshots_v1 WHERE rowid=("
                      "SELECT MIN(rowid) FROM core_activity_day_snapshots_v1)")
        elif attack == "foreign_day":
            c.execute("UPDATE core_activity_day_snapshots_v1 SET actor_id='intruder' "
                      "WHERE rowid=(SELECT MIN(rowid) FROM core_activity_day_snapshots_v1)")
        elif attack == "bad_head":
            original = c.execute("SELECT state_json FROM world_snapshots "
                                 "WHERE world_id=?", (world.world_id,)).fetchone()[0]
            forged = json.loads(original)
            forged["simulation_time"] = (world.simulation_time +
                                          timedelta(seconds=1)).isoformat()
            c.execute("UPDATE world_snapshots SET state_json=? WHERE world_id=?",
                      (json.dumps(forged), world.world_id))
        elif attack == "bad_body_cas":
            c.execute("UPDATE core_activity_physical_carry_v1 "
                      "SET body_snapshot_sha256='bad' WHERE actor_id=?",
                      (people[0].character_id,))
        elif attack == "gap_boundary":
            c.execute("DELETE FROM core_activity_boundaries_v1 WHERE rowid=("
                      "SELECT MIN(rowid) FROM core_activity_boundaries_v1)")
        else:
            original = c.execute("SELECT state_json FROM world_snapshots "
                                 "WHERE world_id=?", (world.world_id,)).fetchone()[0]
            forged = json.loads(original)
            forged["properties"]["research_v3_core_idle_v1"] = 1
            c.execute("UPDATE world_snapshots SET state_json=? WHERE world_id=?",
                      (json.dumps(forged), world.world_id))
    with pytest.raises(BTimeCoverageBlocked):
        certify_b_physical_time_v1(store, world.world_id)


def test_injected_sql_failure_leaves_previous_proof_and_full_bodies(tmp_path):
    signal = {"on": False}
    def fail(stage):
        if signal["on"] and stage == "after_body_sql":
            raise RuntimeError("partial SQL before rollback")
    data, core, dispatcher = upgraded(tmp_path, fault=fail)
    store, world, people = data[:3]
    started = dispatcher.invite(world, people, people[1].character_id,
        ExplicitOfflineLivelihoodFixtureV1(preference=("work",)))
    assert started["status"] == "active"
    progress(core, world, people, 100)
    progress(core, world, people, 7200)
    before = certify_b_physical_time_v1(store, world.world_id)
    bodies = [p.model_dump_json() for p in people]
    signal["on"] = True
    with pytest.raises(RuntimeError, match="partial SQL"):
        progress(core, world, people, 3600)
    assert certify_b_physical_time_v1(
        SQLiteStore(store.database_path), world.world_id
    ) == before
    assert [p.model_dump_json() for p in people] == bodies
    signal["on"] = False
    progress(core, world, people, 3600)
    after = certify_b_physical_time_v1(store, world.world_id)
    assert set(after["charged_seconds_per_resident"].values()) == {10900}


def test_legacy_world_is_not_promoted_by_reading_it(tmp_path):
    from test_strict_study_clock import _case
    store, world, people, _ = _case(tmp_path)
    with pytest.raises(BTimeCoverageBlocked, match="schema"):
        certify_b_physical_time_v1(store, world.world_id)
    assert all(store.load_character(p.character_id) == p for p in people)

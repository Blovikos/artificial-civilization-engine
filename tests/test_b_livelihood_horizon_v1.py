"""#231: D90 B-only boundary; unchanged D30/RC3, no free elapsed bodies."""
from datetime import timedelta
import json

import pytest

from app.experiments.b_livelihood_days_v1 import (
    advance_b_days_v1, open_b_livelihood_world_v1,
)
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.b_livelihood_horizon_v1 import (
    B_HORIZON_90_END_UTC, B_HORIZON_90_SECONDS, B_HORIZON_PROPERTY_V1,
    B_HORIZON_90_V1, enroll_b_horizon_90_v1,
)
from app.simulation.causal_time import V3_START_UTC, V3_END_UTC
from app.simulation.core_b_time_coverage_v1 import (
    BTimeCoverageBlocked, certify_b_physical_time_v1,
)
from app.simulation.resident_activity_lifecycle import (
    ActivityBlocked, ActivityBoundaryV1, ResidentActivityLifecycleV1,
)
from app.simulation.resident_activity_biology_v1 import BiologyPhysicalTimeAdapterV1
from app.simulation.resident_activity_economy_v1 import EconomyDueV1
from app.simulation.resident_livelihood_binding_v1 import (
    BiologyLivelihoodCompletionV1, BiologyLivelihoodResourcesV1,
)


def step(world, seconds):
    return ActivityBoundaryV1(
        world.world_id, "horizon:" + str(world.simulation_tick),
        world.simulation_time, world.simulation_tick,
        world.simulation_time + timedelta(seconds=seconds),
    )


def test_true_90_utc_days_all_12_and_replay_restart(tmp_path):
    store, world, people, core = open_b_livelihood_world_v1(
        tmp_path / "b90.sqlite", days=90, seed=77,
    )
    assert world.simulation_time == V3_START_UTC
    assert world.properties[B_HORIZON_PROPERTY_V1] == B_HORIZON_90_V1
    # At the first boundary 12 actual bodies accrue elapsed physics, not just
    # the invitees/paid actors. This exact Core receipt is replayable.
    one = step(world, 200)
    old = core.advance_to_next_boundary(one, world, people)
    assert old["elapsed_seconds"] == 200
    assert len(old["physical_receipt_ids"]) == 12
    reopened = SQLiteStore(store.database_path)
    w = reopened.load_world(world.world_id)
    ppl = [reopened.load_character(p.character_id) for p in people]
    next_core = ResidentActivityLifecycleV1(
        reopened, BiologyLivelihoodResourcesV1(), BiologyPhysicalTimeAdapterV1(),
        EconomyDueV1(reopened), BiologyLivelihoodCompletionV1(reopened),
    )
    assert next_core.advance_to_next_boundary(one, w, ppl) == old
    assert w.simulation_time == V3_START_UTC + timedelta(seconds=200)
    # More boundaries up to the exact exclusive Apr 1 D90 end. The new B
    # contract does not need any fake sleep/work/meal to advance physiology.
    while w.simulation_time < B_HORIZON_90_END_UTC:
        req = ActivityBoundaryV1(
            w.world_id, "horizon:" + str(w.simulation_tick),
            w.simulation_time, w.simulation_tick, B_HORIZON_90_END_UTC,
        )
        got = next_core.advance_to_next_boundary(req, w, ppl)
        assert len(got["physical_receipt_ids"]) == 12
    assert w.simulation_time == B_HORIZON_90_END_UTC
    proof = certify_b_physical_time_v1(reopened, w.world_id, required_days=90)
    assert set(proof["charged_seconds_per_resident"].values()) == {B_HORIZON_90_SECONDS}
    assert proof["physical_person_seconds"] == 12 * B_HORIZON_90_SECONDS
    assert proof["verified_day_end_resident_records"] == 12 * 90
    assert len(proof["complete_day_end_checkpoints"]) == 90
    assert proof["exclusive_horizon_utc"] == B_HORIZON_90_END_UTC.isoformat()
    assert len([reopened.load_character(p.character_id) for p in ppl]) == 12
    before = reopened.load_world(w.world_id)
    with pytest.raises(ActivityBlocked):
        next_core.advance_to_next_boundary(step(w, 1), w, ppl)
    assert reopened.load_world(w.world_id) == before


def test_default_b30_horizon_remains_exact_and_unknown_horizon_blocked(tmp_path):
    store, world, people, core = open_b_livelihood_world_v1(
        tmp_path / "b30.sqlite", days=30,
    )
    assert B_HORIZON_PROPERTY_V1 not in world.properties
    with pytest.raises(ActivityBlocked):
        core.advance_to_next_boundary(
            ActivityBoundaryV1(world.world_id, "overflow", world.simulation_time,
                               world.simulation_tick, B_HORIZON_90_END_UTC),
            world, people,
        )
    assert store.load_world(world.world_id).simulation_time == V3_START_UTC
    with pytest.raises(ActivityBlocked):
        core.advance_to_next_boundary(
            step(world, 30 * 86400 + 1), world, people,
        )
    # The unmodified legacy D30 signer can still reach its existing endpoint.
    while world.simulation_time < V3_END_UTC:
        core.advance_to_next_boundary(ActivityBoundaryV1(
            world.world_id, f"old-day:{world.simulation_tick}",
            world.simulation_time, world.simulation_tick, V3_END_UTC,
        ), world, people)
    assert certify_b_physical_time_v1(
        store, world.world_id, required_days=30,
    )["verified_day_end_resident_records"] == 360
    with pytest.raises(BTimeCoverageBlocked):
        certify_b_physical_time_v1(store, world.world_id, required_days=90)


def test_enrollment_fails_once_elapsed_and_rollback_preserves_all(tmp_path):
    signal = {"fail": True}
    def fail(stage):
        if signal["fail"] and stage == "after_b90_enrollment_sql":
            raise RuntimeError("enrollment SQL fault")
    # Opening B at Jan1, but default D30 until an atomic B90 migration.
    store, world, people, core = open_b_livelihood_world_v1(
        tmp_path / "failure.sqlite", days=30, fault=fail,
    )
    saved = store.load_world(world.world_id)
    bodies = [p.model_dump_json() for p in people]
    with pytest.raises(RuntimeError, match="enrollment SQL fault"):
        enroll_b_horizon_90_v1(core, world, people)
    assert store.load_world(world.world_id) == saved
    assert [p.model_dump_json() for p in people] == bodies
    assert B_HORIZON_PROPERTY_V1 not in world.properties
    with store._connect() as c:
        assert c.execute("""SELECT COUNT(*) FROM sqlite_master
            WHERE type='table' AND name='core_activity_b_horizon_enrollments_v1'""").fetchone()[0] == 0
    signal["fail"] = False
    proof = enroll_b_horizon_90_v1(core, world, people)
    assert enroll_b_horizon_90_v1(core, world, people) == proof
    core.advance_to_next_boundary(step(world, 1), world, people)
    with pytest.raises(ActivityBlocked):
        enroll_b_horizon_90_v1(core, world, people)


def test_deleted_or_downgraded_b90_marker_fails_closed(tmp_path):
    store, world, people, core = open_b_livelihood_world_v1(
        tmp_path / "tamper.sqlite", days=90,
    )
    with store._connect() as c:
        c.execute("""DELETE FROM core_activity_b_horizon_enrollments_v1
            WHERE world_id=?""", (world.world_id,))
    before = store.load_world(world.world_id)
    prior_people = [store.load_character(p.character_id) for p in people]
    with pytest.raises(ActivityBlocked, match="horizon"):
        core.advance_to_next_boundary(step(world, 1), world, people)
    with pytest.raises(BTimeCoverageBlocked, match="horizon"):
        certify_b_physical_time_v1(store, world.world_id)
    assert store.load_world(world.world_id) == before
    assert [store.load_character(p.character_id) for p in people] == prior_people


def test_offline_driver_bounded_real_30_days_read_only_owner_bridge(tmp_path):
    store, world, people, core = open_b_livelihood_world_v1(
        tmp_path / "driver.sqlite", days=30, seed=77, fatigued=True,
    )
    report = advance_b_days_v1(
        store, world, people, core, days=30, seed=77, fatigued=True,
        source_sha="a83c80edb7b8aa2936ecfada847281fabd6aebb2",
    )
    assert report["declared_virtual_days"] == 30
    assert report["physical_certificate"]["verified_day_end_resident_records"] == 360
    assert report["actual_elapsed_seconds"] == 30 * 86400
    assert report["initial_energy"] == 0.15
    assert report["scientific_claim"] is False
    bridge = report["economist_bridge_request"]
    assert bridge["report_contract"] == "economy.b_economic_truth_report.v1"
    assert bridge["scenario"] == {
        "family": "B", "version": "livelihood_b_v1",
        "initial_condition": "fatigued", "seed": 77, "days": 30,
    }
    with store._connect() as c:
        for owner_table in ("renewable_sources", "renewable_regeneration",
                            "renewable_harvests", "harvest_service_payments_v1"):
            assert c.execute("SELECT 1 FROM sqlite_master WHERE name=?",
                             (owner_table,)).fetchone() is not None
    assert report["work_receipts"] >= 0
    assert report["owned_food_debits"] <= report["paid_purchases"]
    assert store.load_world(world.world_id).simulation_time == V3_END_UTC


def test_opening_body_signature_cannot_be_rewritten(tmp_path):
    store, world, people, core = open_b_livelihood_world_v1(
        tmp_path / "digest.sqlite", days=90,
    )
    opening = store.load_world(world.world_id)
    with store._connect() as c:
        c.execute("""UPDATE core_activity_b_horizon_enrollments_v1
            SET opening_bodies_sha256=? WHERE world_id=?""",
            ("0" * 64, world.world_id))
    with pytest.raises(ActivityBlocked, match="horizon"):
        core.advance_to_next_boundary(step(world, 60), world, people)
    with pytest.raises(BTimeCoverageBlocked, match="horizon"):
        certify_b_physical_time_v1(store, world.world_id)
    assert store.load_world(world.world_id) == opening
    assert all(store.load_character(p.character_id) == p for p in people)


def test_downgrade_property_cannot_open_signed_b90_as_b30(tmp_path):
    store, world, people, core = open_b_livelihood_world_v1(
        tmp_path / "downgrade.sqlite", days=90,
    )
    forged = world.model_copy(deep=True)
    del forged.properties[B_HORIZON_PROPERTY_V1]
    with store._connect() as c:
        c.execute("BEGIN IMMEDIATE")
        c.execute("UPDATE world_snapshots SET state_json=? WHERE world_id=?",
                  (forged.model_dump_json(), world.world_id))
    with pytest.raises(ActivityBlocked, match="horizon"):
        core.advance_to_next_boundary(step(forged, 60), forged, people)
    assert store.load_world(world.world_id) == forged

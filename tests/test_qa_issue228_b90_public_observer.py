"""QA #228: one 90-day *passive engineering* B report, not a research cohort.

Use the real 12-body Core clock, both unmocked verifiers and the strict
Economist public observer. No resident is coerced into labor, purchase,
eating or sleep to create a favorable outcome.
"""
from datetime import timedelta
from hashlib import sha256
import sqlite3

import pytest

from app.experiments.b_economic_truth_report_v1 import certify_b_economic_report_v1
from app.experiments.b_livelihood_days_v1 import open_b_livelihood_world_v1
from app.simulation.b_livelihood_horizon_v1 import B_HORIZON_90_END_UTC
from app.simulation.causal_time import V3_START_UTC
from app.simulation.core_b_time_coverage_v1 import certify_b_physical_time_v1
from app.simulation.core_b_physical_effect_verify_v2 import certify_b_physical_effect_v2
from app.simulation.resident_activity_lifecycle import ActivityBoundaryV1

PINNED_HEAD = "ae9047dd38e485eaf16bfcc66973f59c4cdfe6d4"
B90 = {
    "family": "B", "version": "livelihood_b_v1", "seed": 88,
    "days": 90, "initial_condition": "rested",
}


def _digest(path):
    h = sha256()
    with sqlite3.connect(str(path)) as c:
        for statement in c.iterdump():
            h.update(statement.encode("utf-8") + b"\n")
    return h.hexdigest()


def test_no_action_d90_has_all_1080_real_midnights_and_real_public_observer(tmp_path):
    store, world, people, core = open_b_livelihood_world_v1(
        tmp_path / "passive_d90.sqlite", days=90, seed=88, fatigued=False,
    )
    initial_ages = {p.character_id: p.body.age_days for p in people}
    for day in range(90):
        target = V3_START_UTC + timedelta(days=day + 1)
        receipt = core.advance_to_next_boundary(
            ActivityBoundaryV1(
                world.world_id, f"qa228:no-action:{day}",
                world.simulation_time, world.simulation_tick, target,
            ), world, people,
        )
        assert receipt["elapsed_seconds"] == 86400
        assert len(receipt["physical_receipt_ids"]) == 12
        assert world.simulation_time == target
    assert world.simulation_time == B_HORIZON_90_END_UTC
    assert all(p.body.age_days == pytest.approx(initial_ages[p.character_id] + 90)
               for p in people)
    utc = certify_b_physical_time_v1(store, world.world_id, required_days=90)
    effects = certify_b_physical_effect_v2(store, world.world_id, required_days=90)
    assert set(utc["charged_seconds_per_resident"]) == {
        f"resident-{i:03d}" for i in range(12)
    }
    assert set(utc["charged_seconds_per_resident"].values()) == {90 * 86400}
    assert utc["physical_person_seconds"] == 12 * 90 * 86400
    assert effects["charged_seconds_per_resident"] == utc["charged_seconds_per_resident"]
    assert len(utc["complete_day_end_checkpoints"]) == 90
    assert effects["verified_day_end_resident_records"] == 1080

    unchanged = _digest(store.database_path)
    observed = certify_b_economic_report_v1(
        store, world.world_id, source_sha=PINNED_HEAD, scenario=B90,
    )
    assert observed == certify_b_economic_report_v1(
        store, world.world_id, source_sha=PINNED_HEAD, scenario=B90,
    )
    assert _digest(store.database_path) == unchanged
    assert observed["population"]["horizon_days"] == 90
    assert observed["population"]["day_end_samples_denominator"] == 1080
    assert observed["population"]["actual_full_interval_person_seconds"] == 12 * 90 * 86400
    assert [row["day_end_utc"] for row in observed["daily"]] == [
        (V3_START_UTC + timedelta(days=day)).isoformat()
        for day in range(1, 91)
    ]
    assert all(row["residents"] == 12 and
               row["verified_resident_seconds"] == 12 * 86400
               for row in observed["daily"])
    assert observed["totals"]["completed_paid_purchases"] == 0
    assert observed["totals"]["genuine_eaten_flour_units"] == 0
    assert observed["totals"]["completed_work_actions"] == 0
    assert observed["provenance"]["source_sha_authenticity"] == (
        "external_runner_attestation_required"
    )
    assert observed["measurement_status"] == "engineering_only_not_science"

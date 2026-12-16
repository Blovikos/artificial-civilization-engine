"""QA #228: independent, unmocked B30/B90 Core v1/v2 + Economist gates.

Threat boundaries: one authoritative Core writer, SQLite snapshot reader,
persisted personal stock/ledger, all twelve physical bodies. No fake Core
certificates, paid LLM, free resources, or scientific outcome assumptions.
"""
from datetime import timedelta
from hashlib import sha256
from pathlib import Path
import json
import shutil
import sqlite3

import pytest

from app.experiments.b_economic_truth_report_v1 import (
    BEconomicReportUnverified, certify_b_economic_report_v1,
)
from app.experiments.b_livelihood_days_v1 import open_b_livelihood_world_v1
from app.persistence.sqlite_store import SQLiteStore
from app.simulation import core_b_time_coverage_v1 as utc_core
from app.simulation.b_livelihood_horizon_v1 import B_HORIZON_90_END_UTC
from app.simulation.causal_time import V3_END_UTC, V3_START_UTC
from app.simulation.core_b_physical_effect_v2 import enroll_b_physical_effect_v2
from app.simulation.core_b_physical_effect_verify_v2 import certify_b_physical_effect_v2
from app.simulation.resident_activity_biology_v1 import BiologyPhysicalTimeAdapterV1
from app.simulation.resident_activity_economy_v1 import EconomyDueV1
from app.simulation.resident_activity_lifecycle import (
    ActivityBoundaryV1, ResidentActivityLifecycleV1,
)
from app.simulation.resident_livelihood_binding_v1 import (
    BiologyLivelihoodCompletionV1, BiologyLivelihoodResourcesV1,
)
from app.simulation.resident_livelihood_dispatcher_v1 import (
    ExplicitOfflineLivelihoodFixtureV1, ResidentLivelihoodDispatcherV1,
)

CANDIDATE_SHA = "ae9047dd38e485eaf16bfcc66973f59c4cdfe6d4"
SCENARIO_30 = {
    "family": "B", "version": "livelihood_b_v1", "seed": 77,
    "days": 30, "initial_condition": "rested",
}


def boundary(world, name, until):
    return ActivityBoundaryV1(
        world.world_id, name, world.simulation_time,
        world.simulation_tick, until,
    )


def db_digest(path):
    """Hash the *entire* persisted SQL image, not just observer counters."""
    digest = sha256()
    with sqlite3.connect(str(path)) as connection:
        for statement in connection.iterdump():
            digest.update(statement.encode("utf-8"))
            digest.update(b"\n")
    return digest.hexdigest()


def economic_counts(store, world_id):
    with store._connect() as c:
        return {
            name: c.execute(
                f"SELECT COUNT(*) FROM {name} WHERE world_id=?", (world_id,)
            ).fetchone()[0]
            for name in (
                "enterprise_purchases", "economy_b_purchase_receipts_v1",
                "economy_b_eat_debits_v1", "core_activity_boundaries_v1",
                "core_activity_physical_receipts_v1",
                "core_activity_physical_effect_receipts_v2",
            )
        }


@pytest.fixture(scope="module")
def genuine_paid_unconsumed_b30(tmp_path_factory):
    """One real signed 30-day world with an actual paid delivery, NO meal.

    This is 30 passive midnight intervals, not a science seed cohort.
    Unlike owner unit tests, both Core certificates and Economist public
    observer run without monkeypatches or synthetic witness dictionaries.
    """
    path = tmp_path_factory.mktemp("qa228_real_b30") / "world.sqlite"
    store, world, people, core = open_b_livelihood_world_v1(
        path, days=30, seed=77, fatigued=False,
    )
    enroll_b_physical_effect_v2(core, world, people)
    buyer = people[6]  # actual local worker with 100 RUB opening wallet
    dispatcher = ResidentLivelihoodDispatcherV1(core)
    accepted = dispatcher.invite(
        world, people, buyer.character_id,
        ExplicitOfflineLivelihoodFixtureV1(preference=("buy",)),
    )
    assert accepted["status"] == "active"
    first = core.advance_to_next_boundary(boundary(
        world, "qa228:paid-buy", world.simulation_time + timedelta(seconds=1000),
    ), world, people)
    assert first["elapsed_seconds"] == 300
    assert len(first["physical_receipt_ids"]) == 12
    while world.simulation_time < V3_END_UTC:
        tick = world.simulation_tick
        committed = core.advance_to_next_boundary(
            boundary(world, f"qa228:passive-day:{tick}", V3_END_UTC),
            world, people,
        )
        assert committed["elapsed_seconds"] > 0
        assert len(committed["physical_receipt_ids"]) == 12
    assert world.simulation_time == V3_END_UTC
    assert economic_counts(store, world.world_id)["enterprise_purchases"] == 1
    return Path(store.database_path), world.world_id, buyer.character_id


def test_public_b30_three_real_certifiers_paid_is_not_eaten_and_read_only(
    genuine_paid_unconsumed_b30,
):
    path, world_id, buyer_id = genuine_paid_unconsumed_b30
    store = SQLiteStore(path)
    old = db_digest(path)
    utc = utc_core.certify_b_physical_time_v1(store, world_id, required_days=30)
    biology = certify_b_physical_effect_v2(store, world_id, required_days=30)
    assert set(utc["charged_seconds_per_resident"]) == {
        f"resident-{i:03d}" for i in range(12)
    }
    assert set(utc["charged_seconds_per_resident"].values()) == {30 * 86400}
    assert utc["physical_person_seconds"] == 12 * 30 * 86400
    assert len(utc["complete_day_end_checkpoints"]) == 30
    assert biology["charged_seconds_per_resident"] == utc["charged_seconds_per_resident"]
    assert biology["verified_day_end_resident_records"] == 360
    assert biology["complete_day_end_checkpoints"] == utc["complete_day_end_checkpoints"]
    report1 = certify_b_economic_report_v1(
        store, world_id, source_sha=CANDIDATE_SHA, scenario=SCENARIO_30,
    )
    report2 = certify_b_economic_report_v1(
        SQLiteStore(path), world_id, source_sha=CANDIDATE_SHA, scenario=SCENARIO_30,
    )
    assert report1 == report2
    assert report1["population"]["day_end_samples_denominator"] == 360
    assert report1["population"]["actual_full_interval_person_seconds"] == 12 * 30 * 86400
    assert len(report1["daily"]) == 30
    assert all(d["residents"] == 12 and d["verified_resident_seconds"] == 12 * 86400
               for d in report1["daily"])
    assert report1["totals"]["completed_paid_purchases"] == 1
    assert report1["totals"]["purchased_flour_units"] == 1
    assert report1["totals"]["genuine_eaten_flour_units"] == 0
    assert report1["totals"]["paid_and_eaten_person_days"] == 0
    assert report1["materials"]["current_received_personal_flour_units"] == 1
    assert all(amount == 0
               for amount in report1["finance"]["currency_balances_minor"].values())
    assert economic_counts(store, world_id)["economy_b_eat_debits_v1"] == 0
    assert store.load_character(buyer_id).body.age_days == pytest.approx(18 * 365 + 30)
    assert db_digest(path) == old, "Real public observer mutated persisted world"


@pytest.mark.parametrize("attack", [
    "ledger_amount_sql_only", "missing_idle_day", "alter_biology_carry",
    "rc3_protocol_marker",
])
def test_public_observer_rejects_single_record_corruption_without_writing(
    genuine_paid_unconsumed_b30, tmp_path, attack,
):
    original, world_id, _ = genuine_paid_unconsumed_b30
    path = tmp_path / "forged.sqlite"
    shutil.copyfile(original, path)
    with sqlite3.connect(str(path)) as c:
        if attack == "ledger_amount_sql_only":
            c.execute(
                "UPDATE economic_ledger_entries SET amount_minor=amount_minor+1 "
                "WHERE rowid=(SELECT MIN(rowid) FROM economic_ledger_entries)"
            )
        elif attack == "missing_idle_day":
            # An uninvited person's missing real midnight cannot be inferred
            # from a global 86400s scalar or from the eleven other bodies.
            c.execute(
                "DELETE FROM core_activity_day_snapshots_v1 WHERE rowid=("
                "SELECT MIN(rowid) FROM core_activity_day_snapshots_v1 "
                "WHERE actor_id='resident-011')"
            )
        elif attack == "alter_biology_carry":
            c.execute(
                "UPDATE core_activity_physical_carry_v1 "
                "SET body_snapshot_sha256=? WHERE world_id=? AND actor_id=?",
                ("0" * 64, world_id, "resident-011"),
            )
        else:
            raw = c.execute(
                "SELECT state_json FROM world_snapshots WHERE world_id=?",
                (world_id,),
            ).fetchone()[0]
            document = json.loads(raw)
            document["properties"]["research_v3_core_idle_v1"] = 1
            c.execute(
                "UPDATE world_snapshots SET state_json=? WHERE world_id=?",
                (json.dumps(document), world_id),
            )
    before = db_digest(path)
    for _ in range(2):
        with pytest.raises(BEconomicReportUnverified):
            certify_b_economic_report_v1(
                SQLiteStore(path), world_id,
                source_sha=CANDIDATE_SHA, scenario=SCENARIO_30,
            )
    assert db_digest(path) == before


def test_real_sqlite_wal_writer_between_v1_v2_cannot_split_one_report(
    genuine_paid_unconsumed_b30, tmp_path, monkeypatch,
):
    original, world_id, _ = genuine_paid_unconsumed_b30
    path = tmp_path / "wal.sqlite"
    shutil.copyfile(original, path)
    store = SQLiteStore(path)
    with sqlite3.connect(str(path)) as setup:
        assert setup.execute("PRAGMA journal_mode=WAL").fetchone()[0] == "wal"

    baseline = certify_b_economic_report_v1(
        store, world_id, source_sha=CANDIDATE_SHA, scenario=SCENARIO_30,
    )
    original_certify = utc_core.certify_b_physical_time_v1
    writes = []

    def racing_writer(st, wid, *, required_days, connection):
        # Real Core v1 validates this read-only borrowed transaction.
        v1 = original_certify(
            st, wid, required_days=required_days, connection=connection,
        )
        assert connection.in_transaction
        assert connection.execute("PRAGMA query_only").fetchone()[0] == 1
        with sqlite3.connect(str(path), timeout=3) as outside:
            outside.execute(
                "UPDATE core_activity_physical_carry_v1 "
                "SET body_snapshot_sha256=? WHERE world_id=? AND actor_id=?",
                ("f" * 64, wid, "resident-011"),
            )
        writes.append(True)
        return v1

    # A concurrent writer commits AFTER the v1 snapshot is pinned and BEFORE
    # Core v2 and Economist read it. The old report must be coherent, while
    # a fresh audit MUST reject the now-corrupt committed body carry.
    with monkeypatch.context() as patch:
        patch.setattr(utc_core, "certify_b_physical_time_v1", racing_writer)
        same_snapshot = certify_b_economic_report_v1(
            store, world_id, source_sha=CANDIDATE_SHA, scenario=SCENARIO_30,
        )
    assert writes == [True]
    assert same_snapshot == baseline
    with pytest.raises(BEconomicReportUnverified):
        certify_b_economic_report_v1(
            SQLiteStore(path), world_id,
            source_sha=CANDIDATE_SHA, scenario=SCENARIO_30,
        )


def test_b90_atomic_sale_fault_replay_restart_and_twelve_body_clock(tmp_path):
    armed = {"fault": False}

    def fault(stage):
        if armed["fault"] and stage == "after_receipt_sql":
            raise RuntimeError("qa228:post-receipt-sql-crash")

    store, world, people, core = open_b_livelihood_world_v1(
        tmp_path / "b90.sqlite", days=90, seed=88, fault=fault,
    )
    buyer = people[6]
    dispatcher = ResidentLivelihoodDispatcherV1(core)
    proposed = dispatcher.invite(
        world, people, buyer.character_id,
        ExplicitOfflineLivelihoodFixtureV1(preference=("buy",)),
    )
    assert proposed["status"] == "active"
    before = db_digest(store.database_path)
    saved_world = world.model_dump_json()
    saved_bodies = [p.model_dump_json() for p in people]
    old_age = {p.character_id: p.body.age_days for p in people}
    req = boundary(world, "qa228:b90-sale", world.simulation_time + timedelta(seconds=300))
    armed["fault"] = True
    with pytest.raises(RuntimeError, match="qa228:post-receipt-sql-crash"):
        core.advance_to_next_boundary(req, world, people)
    armed["fault"] = False
    assert world.model_dump_json() == saved_world
    assert [p.model_dump_json() for p in people] == saved_bodies
    assert db_digest(store.database_path) == before, "Partial sale/clock/body state committed"

    accepted = core.advance_to_next_boundary(req, world, people)
    assert accepted["elapsed_seconds"] == 300
    assert len(accepted["physical_receipt_ids"]) == 12
    assert world.simulation_time == V3_START_UTC + timedelta(seconds=300)
    assert world.simulation_time < B_HORIZON_90_END_UTC
    assert all(p.body.age_days == pytest.approx(old_age[p.character_id] + 300 / 86400)
               for p in people)
    counts = economic_counts(store, world.world_id)
    assert counts["enterprise_purchases"] == 1
    assert counts["economy_b_purchase_receipts_v1"] == 1
    assert counts["economy_b_eat_debits_v1"] == 0
    assert counts["core_activity_boundaries_v1"] == 1
    assert counts["core_activity_physical_receipts_v1"] == 12
    assert counts["core_activity_physical_effect_receipts_v2"] == 12
    utc = utc_core.certify_b_physical_time_v1(store, world.world_id)
    biology = certify_b_physical_effect_v2(store, world.world_id)
    assert set(utc["charged_seconds_per_resident"].values()) == {300}
    assert biology["charged_seconds_per_resident"] == utc["charged_seconds_per_resident"]

    restarted = SQLiteStore(store.database_path)
    reopened_world = restarted.load_world(world.world_id)
    reopened_people = [restarted.load_character(p.character_id) for p in people]
    restarted_core = ResidentActivityLifecycleV1(
        restarted, BiologyLivelihoodResourcesV1(), BiologyPhysicalTimeAdapterV1(),
        EconomyDueV1(restarted), BiologyLivelihoodCompletionV1(restarted),
    )
    after_success = db_digest(store.database_path)
    assert restarted_core.advance_to_next_boundary(
        req, reopened_world, reopened_people,
    ) == accepted, "Same boundary must replay previous result"
    assert db_digest(store.database_path) == after_success
    assert economic_counts(restarted, world.world_id) == counts

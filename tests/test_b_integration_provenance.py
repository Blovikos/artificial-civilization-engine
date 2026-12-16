"""Cross-domain negative controls for the #258–268 integration."""
from datetime import timedelta
import sqlite3

import pytest

from app.experiments.b_economic_truth_report_v1 import (
    BEconomicReportUnverified, certify_b_economic_report_v1,
)
from app.experiments.b_livelihood_days_v1 import open_b_livelihood_world_v1
from app.experiments.b_mill_retail_v1 import _step
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.core_b_physical_effect_v2 import enroll_b_physical_effect_v2
from app.simulation.resident_activity_lifecycle import ActivityBoundaryV1


def report(path, wid, scenario):
    return certify_b_economic_report_v1(SQLiteStore(path), wid, source_sha="a" * 40,
                                       scenario=scenario)


@pytest.fixture(scope="module")
def observed(tmp_path_factory):
    # One real paid shift, sale and field service per site, then passive
    # intervals to D30. No synthetic Core or Biology certificates.
    path = tmp_path_factory.mktemp("b_earned") / "source.sqlite"
    state = open_b_livelihood_world_v1(
        path, days=30, retail_arm="listed", grain_cycle="renewing",
        fee_arm=100, milling_arm="specialized")
    store, world, people, core = state
    enroll_b_physical_effect_v2(core, world, people)
    end = world.simulation_time + timedelta(days=30)
    for _ in range(8):
        _step(*state, end)
        with store._connect() as c:
            if c.execute("SELECT COUNT(*) FROM harvest_service_payments_v1").fetchone()[0] == 6:
                break
    while world.simulation_time < end:
        core.advance_to_next_boundary(ActivityBoundaryV1(
            world.world_id, f"idle:{world.simulation_tick}", world.simulation_time,
            world.simulation_tick, end), world, people)
    scenario = dict(world.properties["core_b_offline_scenario_v1"],
                    family="B", version="livelihood_b_v1")
    totals = report(path, world.world_id, scenario)["totals"]
    assert totals["completed_work_actions"] == totals["completed_harvest_actions"] == 6
    assert totals["completed_paid_purchases"] == 12
    return path, world.world_id, scenario


@pytest.mark.parametrize("change", [
    {"seed": 78}, {"initial_condition": "fatigued"}, {"milling_arm": "control"},
    {"lean_stock": 0}, {"extra": True},
])
def test_reject_relabelled_scenario(observed, change):
    path, wid, scenario = observed
    with pytest.raises(BEconomicReportUnverified, match="Scenario differs"):
        report(path, wid, {**scenario, **change})


@pytest.mark.parametrize("sql", [
    "DELETE FROM renewable_sources WHERE source_id IN (SELECT source_id FROM renewable_harvests)",
    "UPDATE renewable_sources SET source_json=json_set(source_json,'$.world_id','foreign')",
    "UPDATE renewable_sources SET location_id='foreign'",
    "UPDATE renewable_harvests SET day=1",
    "UPDATE renewable_regeneration SET day=2",
    "UPDATE economy_b_harvest_receipts_v1 SET world_id='foreign'",
    "UPDATE harvest_service_payments_v1 SET receipt_json=json_set(receipt_json,'$.agreement_id','x')",
    "UPDATE economic_ledger_entries SET entry_json=json_set(entry_json,'$.occurred_at','2035-01-02T00:00:00Z')",
])
def test_reject_damaged_harvest_and_ledger(observed, tmp_path, sql):
    path, wid, scenario = observed
    copy = tmp_path / "altered.sqlite"
    with sqlite3.connect(path) as src, sqlite3.connect(copy) as dst:
        src.backup(dst)
        assert dst.execute(sql).rowcount > 0
    with pytest.raises(BEconomicReportUnverified):
        report(copy, wid, scenario)


def test_reject_redated_settlement_even_if_both_legs_agree(observed, tmp_path):
    path, wid, scenario = observed
    copy = tmp_path / "late.sqlite"
    late = "2035-01-02T00:00:00Z"
    with sqlite3.connect(path) as src, sqlite3.connect(copy) as dst:
        src.backup(dst)
        tx, = dst.execute("SELECT transaction_id FROM harvest_service_payments_v1 LIMIT 1").fetchone()
        assert dst.execute("""UPDATE economic_transactions SET created_at=?,
            transaction_json=json_set(transaction_json,'$.created_at',?)
            WHERE transaction_id=?""", (late, late, tx)).rowcount == 1
        assert dst.execute("""UPDATE economic_ledger_entries SET
            entry_json=json_set(entry_json,'$.occurred_at',?)
            WHERE transaction_id=?""", (late, tx)).rowcount == 2
    with pytest.raises(BEconomicReportUnverified, match="matching settled"):
        report(copy, wid, scenario)

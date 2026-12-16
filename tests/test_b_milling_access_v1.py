from datetime import timedelta
import json

import pytest

from app.experiments.b_livelihood_days_v1 import open_b_livelihood_world_v1
from app.experiments.b_mill_retail_v1 import _step
from app.experiments.b_milling_access_v1 import _rights, _day
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.causal_time import V3_START_UTC
from app.simulation.core_b_physical_effect_v2 import enroll_b_physical_effect_v2
from app.simulation.resident_activity_biology_v1 import BiologyPhysicalTimeAdapterV1
from app.simulation.resident_activity_economy_v1 import EconomyDueV1
from app.simulation.resident_activity_lifecycle import ActivityBoundaryV1, ResidentActivityLifecycleV1
from app.simulation.resident_livelihood_binding_v1 import (
    BiologyLivelihoodCompletionV1, BiologyLivelihoodResourcesV1,
)


def opening(path, arm, fee=100):
    state = open_b_livelihood_world_v1(path, days=30, retail_arm="listed",
        grain_cycle="renewing", fee_arm=fee, milling_arm=arm)
    store, world, people, core = state
    enroll_b_physical_effect_v2(core, world, people)
    return state


@pytest.mark.parametrize("arm,fee", [("specialized", 20), ("other", 100), (True, 100)])
def test_bad_pair(tmp_path, arm, fee):
    path = tmp_path / "invalid"
    with pytest.raises(ValueError, match="Milling comparison"):
        opening(path, arm, fee)
    assert not path.exists()


def test_closing_midnight():
    midnight = V3_START_UTC + timedelta(days=30)
    assert _day(midnight.isoformat(), 90) == 29
    assert _day((midnight + timedelta(seconds=1)).isoformat(), 90) == 30


@pytest.mark.parametrize("arm", ["control", "specialized"])
def test_distinct_earned_rights_and_refusal(tmp_path, arm):
    state = opening(tmp_path / "access", arm)
    store, world, people, core = state
    first = 0 if arm == "specialized" else 6
    _step(*state, V3_START_UTC + timedelta(days=30),
          declines=frozenset({people[first].character_id}))
    assert world.simulation_time == V3_START_UTC + timedelta(seconds=100)
    with store._connect() as c:
        sites = {org: int(loc[-1]) for org, loc in c.execute(
            "SELECT organization_id,location_id FROM organization_facilities")}
        assert len(_rights(c, world.world_id, sites)) == 10
        assert c.execute("SELECT COUNT(*) FROM employment_contracts").fetchone()[0] == 12
        for row in c.execute("SELECT record_json FROM work_records"):
            r = json.loads(row[0])
            site = int(r["location_id"][-1])
            assert site != 0 and r["worker_character_id"] == people[first + site].character_id
            assert r["wage_paid_minor"] == 100
        balances = [r[0] for r in c.execute("SELECT balance_minor FROM economic_accounts "
                                            "WHERE account_type='character' ORDER BY owner_id")]
        expected = [100] * 12
        for site in range(1, 6):
            expected[(site+1)%6] += 100
            expected[first + site] += 100
        assert balances == expected
        c.execute("UPDATE verified_manager_fee_results_v1 SET fee_minor=20")
        with pytest.raises(ValueError, match="Management right"):
            _rights(c, world.world_id, sites)
        c.rollback()


def test_joint_settlement_rollback_restart_and_replay(tmp_path):
    state = opening(tmp_path / "retry", "specialized")
    store, world, people, core = state

    def fail(stage):
        if stage == "after_receipt_sql":
            raise RuntimeError("abort before commit")

    core.fault = fail
    target = V3_START_UTC + timedelta(days=30)
    with pytest.raises(RuntimeError, match="abort before commit"):
        _step(*state, target)
    reopened = SQLiteStore(store.database_path)
    w = reopened.load_world(world.world_id)
    ppl = [reopened.load_character(p.character_id) for p in people]
    assert w.simulation_time == V3_START_UTC
    with reopened._connect() as c:
        assert c.execute("SELECT count(*) FROM economic_transactions").fetchone()[0] == 18
        assert c.execute("SELECT count(*) FROM work_records").fetchone()[0] == 0
        assert c.execute("SELECT count(*) FROM economic_action_claims_v1 "
                         "WHERE state='active'").fetchone()[0] == 6
    retry = ResidentActivityLifecycleV1(
        reopened, BiologyLivelihoodResourcesV1(), BiologyPhysicalTimeAdapterV1(),
        EconomyDueV1(reopened), BiologyLivelihoodCompletionV1(reopened, manager_fee_minor=100))
    req = ActivityBoundaryV1(w.world_id, f"retail-v1:{w.simulation_tick}", w.simulation_time,
                             w.simulation_tick, w.simulation_time + timedelta(hours=4))
    receipt = retry.advance_to_next_boundary(req, w, ppl)
    assert retry.advance_to_next_boundary(req, w, ppl) == receipt
    with reopened._connect() as c:
        assert c.execute("SELECT count(*) FROM economic_transactions").fetchone()[0] == 30
        assert c.execute("SELECT count(*) FROM verified_manager_fee_results_v1").fetchone()[0] == 6
        assert c.execute("SELECT SUM(amount_minor) FROM economic_ledger_entries").fetchone()[0] == 0
    _step(reopened, w, ppl, retry, target)

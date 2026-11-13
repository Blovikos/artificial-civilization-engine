"""Measured initial physiology versus authoritative work and paid food."""
import json
from types import SimpleNamespace

import pytest

from app.experiments.physiology_supply_audit import (
    workforce_snapshot,summarize_physiology_supply,
)
from app.experiments.physiology_supply_study import matched_physiology_supply


def _person(cid,hunger,energy):
    return SimpleNamespace(character_id=cid,
        body=SimpleNamespace(hunger=hunger,energy=energy))


def _job(cid):
    return SimpleNamespace(worker_id=cid)


def test_work_capacity_partition_never_double_counts_and_preserves_privacy():
    actors=[_person("a",0.95,0.1),_person("b",0.95,0.8),
            _person("c",0.2,0.05),_person("d",0.2,0.8)]
    data=workforce_snapshot(actors,[_job(x.character_id) for x in actors])
    assert data=={
        "workplace_workers_observed":4,
        "hunger_only":1,"exhaustion_only":1,
        "hunger_and_exhaustion":1,"body_can_attempt_work":1}
    assert not any(cid in data for cid in ("a","b","c","d"))
    with pytest.raises(ValueError,match="Duplicate"):
        workforce_snapshot(actors,[_job("a"),_job("a")])


def test_daily_supply_observer_maintains_separate_real_outcome_counters():
    daily=[]
    for idx in range(2):
        daily.append({"day":idx+1,
            "prework_capacity":{"workplace_workers_observed":3,
                "hunger_only":1,"exhaustion_only":0,
                "hunger_and_exhaustion":1,"body_can_attempt_work":1},
            "work_opportunities_issued":3,"work_completed":1,
            "work_refusal_physiology":2,"production_unavailable":0,
            "new_offers":1,"paid_orders":1,"harvested":2})
    result=summarize_physiology_supply(daily)
    assert result["prework_worker_person_days_by_body_state"]["hunger_and_exhaustion"]==2
    assert result["physiological_work_refusals"]==4
    assert result["completed_production_orders"]==2
    assert result["paid_food_purchases"]==2
    assert len(result["daily_timeline"])==2
    daily[-1]["prework_capacity"]["body_can_attempt_work"]=2
    with pytest.raises(AssertionError,match="exclusive"):
        summarize_physiology_supply(daily)


def test_real_matched_initial_fatigue_two_days_preserves_all_cash_and_food(tmp_path):
    path=tmp_path/"physiology"
    result=matched_physiology_supply(output=path,seed=77,days=2)
    assert result["additional_funding_minor"]==0
    assert result["free_public_food_units"]==0
    assert result["unfatigued"]["initial_fatigue"] is False
    assert result["fatigued"]["initial_fatigue"] is True
    for name in ("unfatigued","fatigued"):
        arm=result[name]
        assert len(arm["work_food_timeline"]["daily_timeline"])==2
        report=json.loads((path/arm["raw_report"]).read_text(encoding="utf-8"))
        assert report["money_conserved"]
        assert report["physiology_supply_chain"]==arm["work_food_timeline"]
        assert report["funding_during_run_minor"]==0
        assert all(x["reconciles"] for x in report["enterprise_cash_bridges"])
    for metric,value in result["fatigued_minus_unfatigued"].items():
        assert value==result["fatigued"][metric]-result["unfatigued"][metric]
    assert json.loads((path/"physiology-supply-comparison.json").read_text(
        encoding="utf-8"))==result


@pytest.mark.parametrize("kwargs",[
    {"days":1},{"days":91},{"days":True},{"seed":True},
    {"regeneration_per_day":3},{"regeneration_per_day":True},
])
def test_invalid_matched_trials_have_no_side_effects(tmp_path,kwargs):
    path=tmp_path/"invalid"
    with pytest.raises(ValueError):
        matched_physiology_supply(output=path,**kwargs)
    assert not path.exists()


def test_study_refuses_overwrite(tmp_path):
    path=tmp_path/"existing"
    path.mkdir()
    with pytest.raises(FileExistsError):
        matched_physiology_supply(output=path)

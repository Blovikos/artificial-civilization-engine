"""Offline 30-day economics: wage flows, food trade and finite inputs."""
import json

import pytest
from app.experiments.renewable_economy import renewable_trial


def test_30_day_reproducible_renewable_economy(tmp_path):
    result=renewable_trial(output=tmp_path/"trial",seed=77,days=30)
    assert len(result["daily"])==30
    assert result["money_conserved"]
    assert result["funding_during_run_minor"]==0
    assert sum(d["work_completed"] for d in result["daily"])>0
    assert sum(d["paid_orders"] for d in result["daily"])>0
    assert sum(d["harvested"] for d in result["daily"])==30*3*2
    assert all(r["closing_quantity"]<=r["capacity"] for r in result["sources"])
    assert all(r["opening_quantity"]==2 for r in result["sources"])
    assert all(r["days_advanced"]==30 for r in result["sources"])
    assert all(b["reconciles"] for b in result["enterprise_cash_bridges"])
    assert json.loads((tmp_path/"trial"/"renewable-report.json").read_text())==result
    with pytest.raises(FileExistsError):
        renewable_trial(output=tmp_path/"trial",seed=77,days=30)


def test_zero_and_small_finite_meal_endowments_are_audited(tmp_path):
    common=dict(seed=77,days=12,adaptive=True,regeneration_per_day=1,
        individual_households=True,individual_work_and_harvest=True,
        individual_recovery=True,sequential_care=True,
        initial_fatigue=True,finite_community_food=True,
        coordinated_labor_market=True,workforce_departure_day=3)
    zero=renewable_trial(output=tmp_path/"none",community_meals_per_location=0,**common)
    small=renewable_trial(output=tmp_path/"small",community_meals_per_location=3,**common)
    assert sum(zero["opening_public_provisions"].values())==0
    assert sum(zero["closing_public_provisions"].values())==0
    assert sum(d["personal_public_meals"] for d in zero["daily"])==0
    assert sum(small["opening_public_provisions"].values())==9
    assert sum(d["personal_public_meals"] for d in small["daily"])<=9
    for result in (zero,small):
        assert result["money_conserved"] and result["funding_during_run_minor"]==0
        assert all(item["reconciles"] for item in result["enterprise_cash_bridges"])
        assert all(d["work_refusal_physiology"]+d["work_refusal_other"]==
            d["voluntary_work_declines"] for d in result["daily"])
        assert all(d["work_opportunities_issued"]>=d["voluntary_work_declines"]
            for d in result["daily"])
        assert sum(d["voluntary_departures"] for d in result["daily"])==1


def test_finite_endowment_validation_before_database_creation(tmp_path):
    for invalid in (-1,241,True,2.5):
        with pytest.raises(ValueError,match="Community food"):
            renewable_trial(output=tmp_path/str(invalid),finite_community_food=True,
                community_meals_per_location=invalid)
    with pytest.raises(ValueError,match="Community food"):
        renewable_trial(output=tmp_path/"no-pantry",community_meals_per_location=0)


def test_private_paid_morning_meals_require_purchased_food_and_are_replay_safe(tmp_path):
    from app.simulation.autonomous_households import AutonomousHouseholdScheduler
    from test_organization_employment import enterprise
    store,world,manager,worker,_,econ,orgs,org,employment,contract,order,wallet=enterprise(tmp_path)
    scheduler=AutonomousHouseholdScheduler(store)
    worker.body.hunger=.9
    store.save_character(worker)
    assert scheduler.run_morning_paid_meals(world.world_id,0,world.simulation_time,
        [worker.character_id])==0
    assert scheduler.run_morning_paid_meals(world.world_id,0,world.simulation_time,
        [worker.character_id])==0
    assert scheduler.households.consumed_by_type(world.world_id)=={}
    with pytest.raises(ValueError,match='morning meal'):
        scheduler.run_morning_paid_meals(world.world_id,1,world.simulation_time,
            [worker.character_id,worker.character_id])


def test_zero_public_food_paid_morning_care_trial_keeps_ledger_audits(tmp_path):
    common=dict(seed=77,days=15,adaptive=True,regeneration_per_day=1,
        individual_households=True,individual_work_and_harvest=True,
        individual_recovery=True,sequential_care=True,initial_fatigue=True,
        finite_community_food=True,community_meals_per_location=0,
        coordinated_labor_market=True,workforce_departure_day=4)
    control=renewable_trial(output=tmp_path/'control',**common)
    assisted=renewable_trial(output=tmp_path/'paid',paid_morning_care=True,**common)
    for report in (control,assisted):
        assert report['money_conserved'] and report['funding_during_run_minor']==0
        assert sum(report['opening_public_provisions'].values())==0
        assert all(b['reconciles'] for b in report['enterprise_cash_bridges'])
        assert all(d['paid_morning_meals']<=d['flour_eaten'] for d in report['daily'])
    assert sum(d['voluntary_departures'] for d in assisted['daily'])==1
    assert sum(d['local_rehires'] for d in assisted['daily'])==1
    with pytest.raises(ValueError,match='Paid morning care'):
        renewable_trial(output=tmp_path/'invalid',paid_morning_care=True)

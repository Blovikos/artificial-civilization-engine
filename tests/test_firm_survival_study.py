"""Paired firm survival follows actual settlements, never hypothetical cash."""
import json

import pytest

from app.experiments.firm_survival_study import (
    compare_firm_survival, summarize_survival, METRICS,
)


def test_real_two_day_matched_firm_survival_preserves_cash_and_food(tmp_path):
    path=tmp_path/"paired"
    paired=compare_firm_survival(output=path,seed=77,days=2,
                                 regeneration_per_day=1)
    assert paired["days"]==2 and paired["additional_funding_minor"]==0
    assert paired["fixed_initial_public_food_units"]==0
    assert paired["baseline"]["cash_conserved"]
    assert paired["recovery"]["cash_conserved"]
    assert paired["baseline"]["no_public_food"]
    assert paired["recovery"]["no_public_food"]
    assert paired["baseline"]["firms"]==paired["recovery"]["firms"]==3
    assert paired["baseline"]["manager_pause_events"]==0
    assert paired["baseline"]["manager_resume_events"]==0
    assert paired["baseline"]["end_manager_paused_firms"]==0
    for metric in METRICS:
        assert paired["differences"][metric]==(
            paired["recovery"][metric]-paired["baseline"][metric])
    assert paired==json.loads((path/"firm-survival-comparison.json").read_text(
        encoding="utf-8"))
    assert (path/"baseline"/"renewable-report.json").is_file()
    assert (path/"recovery"/"renewable-report.json").is_file()


@pytest.mark.parametrize("params",[
    {"days":1},{"days":91},{"days":True},{"seed":True},
    {"regeneration_per_day":-1},{"regeneration_per_day":3},
])
def test_invalid_parameters_rejected_before_creating_any_world(tmp_path,params):
    output=tmp_path/"invalid"
    with pytest.raises(ValueError):
        compare_firm_survival(output=output,**params)
    assert not output.exists()


def test_study_never_overwrites(tmp_path):
    output=tmp_path/"old"
    output.mkdir()
    with pytest.raises(FileExistsError):
        compare_firm_survival(output=output)


def _close(day, sales, operating, *, treasury=200, pressure=False):
    return dict(world_id="world",organization_id="firm-a",day=day,
        treasury_minor=treasury,sales_minor=sales,payroll_minor=0,
        other_operating_net_minor=operating-sales,
        operating_net_minor=operating,financing_net_minor=0,
        unclassified_net_minor=0,total_net_minor=operating,
        changes_since_previous_minor=operating, cash_reconciles=True,
        cash_pressure=pressure)


def _report(*, managed=True):
    return {
        "days":3,
        "firm_cash_history":[
            {"day":1,"firms":[_close(0,0,0)]},
            {"day":2,"firms":[_close(1,100,-50,treasury=125,pressure=True)]},
            {"day":3,"firms":[_close(2,150,40,treasury=90,pressure=True)]},
        ],
        "firm_crisis_management":managed,
        "firm_crisis_actions":[
            {"day":2,"organization_id":"firm-a","manager_paused":True,"revision":1},
            {"day":3,"organization_id":"firm-a","manager_paused":False,"revision":2},
        ] if managed else [],
        "money_conserved":True,"funding_during_run_minor":0,
        "opening_world_cash_minor":1000,"closing_world_cash_minor":1000,
        "enterprise_cash_bridges":[{
            "organization_id":"firm-a","treasury_balance_minor":90,
            "reconciles":True,
        }],
        "opening_public_provisions":{"north":0},
        "closing_public_provisions":{"north":0},
        "consumed_by_type":{"flour:units":2},
        "household_access_summary":{
            "person_days_severe_hunger":3,
            "person_days_hungry_without_paid_food":4,
        },
        "daily":[{
            "paid_orders":1,"fulfilled_revenue_minor":10,
            "work_completed":1,"insufficient_treasury":0
        }]*3,
    }


def test_observer_only_metrics_count_real_period_differences_and_ordered_policy():
    report=_report()
    report["firm_cash_history"][1]["firms"][0]["changes_since_previous_minor"]=-50
    report["firm_cash_history"][2]["firms"][0]["changes_since_previous_minor"]=90
    result=summarize_survival(report)
    assert result["firm_sales_active_days"]==2
    assert result["firm_sales_drought_days"]==1
    assert result["firm_negative_operating_days"]==1
    assert result["firm_cash_pressure_days"]==2
    assert result["manager_pause_events"]==1
    assert result["manager_resume_events"]==1
    assert result["end_manager_paused_firms"]==0
    assert result["closing_firm_treasury_minor"]==90
    assert result["real_meals"]==2


def test_observer_rejects_broken_cash_audits_and_duplicate_actions():
    report=_report()
    report["firm_cash_history"][1]["firms"][0]["changes_since_previous_minor"]=-50
    report["firm_cash_history"][2]["firms"][0]["changes_since_previous_minor"]=90
    report["firm_cash_history"][2]["firms"][0]["sales_minor"]=5
    with pytest.raises(AssertionError,match="nonmonotonically"):
        summarize_survival(report)
    report=_report()
    report["firm_cash_history"][1]["firms"][0]["changes_since_previous_minor"]=-50
    report["firm_cash_history"][2]["firms"][0]["changes_since_previous_minor"]=90
    report["firm_crisis_actions"].append(report["firm_crisis_actions"][-1].copy())
    with pytest.raises(AssertionError,match="duplicate"):
        summarize_survival(report)
    report=_report(managed=False)
    report["firm_cash_history"][1]["firms"][0]["changes_since_previous_minor"]=-50
    report["firm_cash_history"][2]["firms"][0]["changes_since_previous_minor"]=90
    report["opening_public_provisions"]["north"]=1
    with pytest.raises(AssertionError,match="cash/public-food"):
        summarize_survival(report)

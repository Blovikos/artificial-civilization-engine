"""The day-five cliff is investigated with real paid role receipts, not handouts."""
import pytest

from app.experiments.local_food_purchase_order import afternoon_buyers
from app.experiments.afternoon_food_priority_study import compare_afternoon_priority
from app.experiments.renewable_economy import renewable_trial


class Workplace:
    def __init__(self,manager,worker):
        self.manager_id,self.worker_id=manager,worker


def test_workers_first_changes_only_stable_invitation_sequence():
    jobs=[Workplace("resident-000","resident-003"),
          Workplace("resident-001","resident-004")]
    assert afternoon_buyers(jobs,"sorted",include_managers=True)==[
        "resident-000","resident-001","resident-003","resident-004"
    ]
    assert afternoon_buyers(jobs,"workers-first",include_managers=True)==[
        "resident-003","resident-004","resident-000","resident-001"
    ]
    with pytest.raises(ValueError):
        afternoon_buyers(jobs,"workers-first",include_managers=1)
    with pytest.raises(ValueError):
        afternoon_buyers(jobs,"unknown",include_managers=True)


def _trial(tmp_path,order,days=6):
    return renewable_trial(
        output=tmp_path/order,days=days,seed=77,adaptive=True,
        regeneration_per_day=1,
        individual_households=True,individual_work_and_harvest=True,
        individual_recovery=True,sequential_care=True,
        paid_morning_care=True,paid_food_world_time=True,
        finite_community_food=True,community_meals_per_location=0,
        coordinated_labor_market=True,firm_cash_discipline=True,
        afternoon_purchase_order=order,
        afternoon_purchase_role_audit=True,
    )


def test_five_day_market_role_shift_uses_real_money_and_food(tmp_path):
    control=_trial(tmp_path,"sorted")
    change=_trial(tmp_path,"workers-first")
    assert control["money_conserved"] and change["money_conserved"]
    assert all(x["reconciles"] for x in change["enterprise_cash_bridges"])
    assert control["opening_materials"]==change["opening_materials"]
    for result in (control,change):
        for d in result["daily"]:
            roles=d["afternoon_paid_purchase_roles"]
            assert roles["manager"]+roles["worker"]==d["paid_orders"]
            assert roles["other"]==0
            assert d["production_unavailable"]==0
    # Two food firms keep selling while managers earn 20 minor RUB per shift.
    # On day five each manager can finally afford a 95-minor-RUB meal.
    baseline=control["daily"]
    priority=change["daily"]
    assert baseline[4]["afternoon_paid_purchase_roles"]["manager"]>0
    assert priority[4]["afternoon_paid_purchase_roles"]["worker"]>=baseline[4]["afternoon_paid_purchase_roles"]["worker"]
    assert baseline[5]["work_completed"]==0
    assert all(d["paid_orders"]==0 for d in baseline[5:])
    assert not any(d["harvested"] for d in baseline)


def test_invalid_priority_refused_without_creating_world(tmp_path):
    for label,kwargs in (
        ("invalid",{"afternoon_purchase_order":"all-first"}),
        ("unsupported",{"afternoon_purchase_order":"workers-first"}),
        ("premarket",{
            "afternoon_purchase_order":"workers-first",
            "prework_paid_market":True,
            "individual_households":True,
            "individual_work_and_harvest":True,
            "individual_recovery":True,
            "sequential_care":True,
            "paid_morning_care":True,
            "paid_food_world_time":True,
            "coordinated_labor_market":True,
            "adaptive":True,
        }),
    ):
        p=tmp_path/label
        with pytest.raises(ValueError,match="retail ordering"):
            renewable_trial(output=p,**kwargs)
        assert not p.exists()
    with pytest.raises(ValueError):
        compare_afternoon_priority(output=tmp_path/"duplicate",seeds=(77,77))
    assert not (tmp_path/"duplicate").exists()

"""Wage/food diagnostic partitions real local observations without changing worlds."""
import json
from types import SimpleNamespace

import pytest

from app.simulation.autonomous_households import HouseholdRequest
from app.experiments.circulation_diagnostics import (
    food_purchase_reachability, summarize_circulation,
)
from app.experiments.wage_food_circulation_study import study_wage_food_circulation


def _household(actor, hunger, wallet, owned=0, offers=(), loc="north"):
    return HouseholdRequest.model_construct(
        character_id=actor,location_id=loc,day=0,
        hunger=hunger,wallet_minor=wallet,owned_paid_flour=owned,
        opportunity="purchase",offers=list(offers))


def _offer(price, location="north"):
    return SimpleNamespace(resource_type="flour",unit="units",
                           location_id=location,remaining_quantity=3,
                           unit_price_minor=price)


def test_exclusive_actor_private_affordability_categories():
    offers=[_offer(95)]
    observations=[
        _household("not-hungry",0.1,0,offers=offers),
        _household("has-paid-food",0.8,10,owned=1,offers=offers),
        _household("no-listing",0.8,200),
        _household("distant-listing",0.8,200,offers=[_offer(60,"south")]),
        _household("unaffordable",0.8,94,offers=offers),
        _household("affordable",0.8,95,offers=offers),
    ]
    result=food_purchase_reachability(observations)
    assert result["purchase_opportunity_categories"]=={
        "not_hungry":1,"already_owned_paid_food":1,
        "no_local_flour_offer":2,"unaffordable_local_flour":1,
        "affordable_local_flour":1,
    }
    assert result["hungry_without_paid_food_households"]==4
    assert result["hungry_with_local_food_offer"]==2
    assert result["potential_affordable_buyers"]==1
    assert result["hungry_without_paid_food_wallet_minor"]==589
    assert result["all_observed_wallet_minor"]==599
    assert not any("actor" in k or "buyer" in k for k in result
                   if k not in ("potential_affordable_buyers",))
    with pytest.raises(ValueError,match="double count"):
        food_purchase_reachability([observations[0],observations[0]])
    with pytest.raises(ValueError,match="purchase opportunities"):
        food_purchase_reachability([
            observations[0].model_copy(update={"opportunity":"meal"})])


def test_circulation_aggregates_distinct_work_and_food_bottlenecks():
    a=food_purchase_reachability([
        _household("one",0.8,10,offers=[_offer(95)]),
        _household("two",0.8,100,offers=[_offer(95)]),
    ])
    days=[
        {"day":1,"purchase_reachability":a,
         "paid_orders":1,"work_opportunities_issued":2,
         "work_refusal_physiology":1,"voluntary_work_declines":1,
         "production_unavailable":2,"rejected_offers":0},
        {"day":2,"purchase_reachability":a,
         "paid_orders":0,"work_opportunities_issued":0,
         "work_refusal_physiology":0,"voluntary_work_declines":0,
         "production_unavailable":3,"rejected_offers":1},
    ]
    summary=summarize_circulation(days)
    assert summary["actual_paid_orders"]==1
    assert summary["potential_affordable_buyers_person_days"]==2
    assert summary["purchase_opportunity_person_days_by_barrier"]["unaffordable_local_flour"]==2
    assert summary["production_unavailable"]==5
    assert summary["physiological_work_refusals"]==1
    days[-1]["day"]=4
    with pytest.raises(AssertionError,match="continuous"):
        summarize_circulation(days)


def test_real_two_ecology_day_pairs_preserve_wages_money_and_public_food(tmp_path):
    path=tmp_path/"study"
    result=study_wage_food_circulation(
        output=path,days=2,seed=77,regeneration_levels=(0,1))
    assert result["extra_funding_minor"]==0
    assert result["seeded_public_food_units"]==0
    assert set(result["scenarios"])=={"0","1"}
    for key,scenario in result["scenarios"].items():
        raw=json.loads((path/scenario["raw_report"]).read_text(encoding="utf-8"))
        assert raw["money_conserved"]
        assert raw["wage_food_circulation"]==scenario["circulation"]
        assert len(raw["daily"])==2
        assert raw["funding_during_run_minor"]==0
        assert all(b["reconciles"] for b in raw["enterprise_cash_bridges"])
        for day in raw["daily"]:
            snap=day["purchase_reachability"]
            assert sum(snap["purchase_opportunity_categories"].values())==snap["observed_households"]
        assert scenario["paid_orders"]==sum(day["paid_orders"] for day in raw["daily"])
    assert json.loads((path/"wage-food-circulation.json").read_text(
        encoding="utf-8"))==result


@pytest.mark.parametrize("kwargs",[
    {"days":1},{"days":91},{"days":True},{"seed":True},
    {"regeneration_levels":(0,0)},{"regeneration_levels":(3,)},
    {"regeneration_levels":()},{"regeneration_levels":[0,1]},
])
def test_invalid_study_params_have_no_world_side_effects(tmp_path,kwargs):
    path=tmp_path/"invalid"
    with pytest.raises(ValueError):
        study_wage_food_circulation(output=path,**kwargs)
    assert not path.exists()


def test_observational_study_never_overwrites(tmp_path):
    path=tmp_path/"already"
    path.mkdir()
    with pytest.raises(FileExistsError):
        study_wage_food_circulation(output=path)

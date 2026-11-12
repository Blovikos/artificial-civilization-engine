"""Actor-private future food planning without minted resources or cash."""
import pytest

from app.simulation.autonomous_households import (
    AutonomousHouseholdScheduler, FoodReservePlanningProvider, HouseholdRequest,
)
from test_enterprise_operations import scenario


def _local_offer(tmp_path):
    store,world,now,people,econ,system,wallet,orgs,seller,buyer,sfac,bfac,goods,market=scenario(tmp_path)
    flour=orgs.issue_resource(seller.organization_id,"seller",sfac.facility_id,
        "flour","Flour",4,"units","food",now)
    offer=market.post_offer(seller.organization_id,"seller",flour.stack_id,4,50,now)
    return store,world,now,econ,wallet,market,offer


def test_planner_predicts_future_food_even_before_current_hunger(tmp_path):
    store,world,now,econ,wallet,market,offer=_local_offer(tmp_path)
    person=store.load_character("customer")
    person.body.hunger=.1
    store.save_character(person)
    policy=FoodReservePlanningProvider(reserve_days=2)
    scheduler=AutonomousHouseholdScheduler(store,policy)
    first=scheduler.run_day(world.world_id,0,now,["customer"],retain_paid_food=True)
    assert first.fulfilled==1
    assert scheduler._request(world.world_id,"customer",1).owned_paid_flour==1
    assert scheduler.households.consumed_by_type(world.world_id)=={}
    second=scheduler.run_day(world.world_id,1,now,["customer"],retain_paid_food=True)
    assert second.fulfilled==1
    assert scheduler._request(world.world_id,"customer",2).owned_paid_flour==2
    third=scheduler.run_day(world.world_id,2,now,["customer"],retain_paid_food=True)
    assert third.fulfilled==0 and third.unfulfilled==1
    assert scheduler._request(world.world_id,"customer",3).owned_paid_flour==2
    assert market.get_offer(offer.offer_id).remaining_quantity==2
    assert econ.get_account(wallet.account_id).balance_minor==2400
    assert scheduler.run_day(world.world_id,0,now,["customer"],retain_paid_food=True).fulfilled==0
    assert econ.get_account(wallet.account_id).balance_minor==2400


def test_planner_spends_protected_cash_only_if_real_offer_affordable(tmp_path):
    store,world,now,econ,wallet,market,offer=_local_offer(tmp_path)
    policy=FoodReservePlanningProvider(reserve_days=3,minimum_cash_minor=2460)
    scheduler=AutonomousHouseholdScheduler(store,policy)
    person=store.load_character("customer")
    person.body.hunger=.1
    store.save_character(person)
    assert scheduler.run_day(world.world_id,0,now,["customer"],retain_paid_food=True).fulfilled==0
    assert scheduler._request(world.world_id,"customer",1).owned_paid_flour==0
    assert econ.get_account(wallet.account_id).balance_minor==2500


def test_planner_distinguishes_private_meal_from_purchase_opportunity(tmp_path):
    store,world,now,econ,wallet,market,offer=_local_offer(tmp_path)
    policy=FoodReservePlanningProvider(reserve_days=2)
    scheduler=AutonomousHouseholdScheduler(store,policy)
    person=store.load_character("customer")
    person.body.hunger=.9
    store.save_character(person)
    assert scheduler.run_morning_paid_meals(world.world_id,0,now,["customer"])==0
    assert scheduler.run_day(world.world_id,0,now,["customer"],retain_paid_food=True).fulfilled==1
    assert scheduler.run_morning_paid_meals(world.world_id,1,now,["customer"])==1
    assert scheduler.households.consumed_by_type(world.world_id)=={"flour:units":1}
    assert scheduler.run_day(world.world_id,1,now,["customer"],retain_paid_food=True).fulfilled==1
    assert scheduler._request(world.world_id,"customer",2).owned_paid_flour==1


@pytest.mark.parametrize("reserve,cash",[(0,0),(4,0),(True,0),(2,-1),(2,True)])
def test_invalid_private_planning_preferences_rejected(reserve,cash):
    with pytest.raises(ValueError):
        FoodReservePlanningProvider(reserve_days=reserve,minimum_cash_minor=cash)


def test_plan_can_be_disabled_without_affecting_existing_economy(tmp_path):
    from app.experiments.renewable_economy import renewable_trial
    options=dict(seed=77,days=12,adaptive=True,regeneration_per_day=1,
        individual_households=True,individual_work_and_harvest=True,
        individual_recovery=True,sequential_care=True,paid_morning_care=True,
        paid_food_world_time=True,paid_food_postmeal_rest=True,
        initial_fatigue=True,finite_community_food=True,
        community_meals_per_location=0,coordinated_labor_market=True,
        workforce_departure_day=3)
    control=renewable_trial(output=tmp_path/"control",**options)
    planned=renewable_trial(output=tmp_path/"planned",
        household_food_reserve_days=2,**options)
    for report in (control,planned):
        assert report["money_conserved"]
        assert report["funding_during_run_minor"]==0
        assert sum(report["opening_public_provisions"].values())==0
        assert all(row["reconciles"] for row in report["enterprise_cash_bridges"])
    assert planned["household_food_reserve_days"]==2
    assert all(row["food_reserve_units"]>=0 for row in planned["daily"])
    assert sum(row["local_rehires"] for row in planned["daily"])==1
    with pytest.raises(ValueError,match="Food reserve planning"):
        renewable_trial(output=tmp_path/"invalid",household_food_reserve_days=2)


def test_planner_never_sees_another_character_wallet(tmp_path):
    store,world,now,econ,wallet,market,offer=_local_offer(tmp_path)
    req=AutonomousHouseholdScheduler(store)._request(world.world_id,"customer",0)
    assert "other_wallet" not in req.model_dump_json()
    assert "private_memories" not in req.model_dump_json()
    assert FoodReservePlanningProvider(reserve_days=2).decide(req).action=="buy"

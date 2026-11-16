"""Same-day food decisions remain voluntary, real, atomic and replay-safe."""
from datetime import timedelta
from uuid import uuid5, NAMESPACE_URL
import sqlite3

import pytest

from app.experiments.same_day_nutrition_study import compare_same_day_nutrition
from app.experiments.nutrition_readiness_audit import (
    classify_nutrition_opportunity,nutrition_readiness_snapshot,
    summarize_nutrition_readiness,
)
from app.experiments.renewable_economy import renewable_trial
from app.simulation.autonomous_households import (
    AutonomousHouseholdScheduler,HouseholdChoice,
)
from test_enterprise_operations import scenario


def _purchased_after_morning(tmp_path):
    data=scenario(tmp_path)
    store,world,now,people,economy,system,wallet,orgs,seller,buyer,sfac,bfac,goods,market=data
    flour=orgs.issue_resource(
        seller.organization_id,"seller",sfac.facility_id,
        "flour","Purchased flour",2,"units","study-stock",now,
    )
    offer=market.post_offer(seller.organization_id,"seller",flour.stack_id,2,50,now)
    customer=store.load_character("customer")
    customer.body.hunger=.8
    store.save_character(customer)
    household=AutonomousHouseholdScheduler(store)
    # Independent morning choice sees no personally bought flour.
    assert household.run_morning_paid_meals(
        world.world_id,0,now,["customer"],world=world
    )==0
    assert household.run_day(
        world.world_id,0,world.simulation_time,["customer"],retain_paid_food=True
    ).fulfilled==1
    return data,household,offer


def test_same_day_meal_spends_authoritative_time_and_cannot_replay(tmp_path):
    data,household,offer=_purchased_after_morning(tmp_path)
    store,world,now,people,economy,system,wallet,orgs,seller,buyer,sfac,bfac,goods,market=data
    start=world.simulation_time
    balance=economy.get_account(wallet.account_id).balance_minor
    seller_age=store.load_character("seller").body.age_days
    assert household.run_afternoon_paid_meals(world.world_id,0,["customer"],world=world)==1
    assert world.simulation_time==start+timedelta(seconds=1800)
    assert store.load_world(world.world_id).simulation_time==world.simulation_time
    assert store.load_character("seller").body.age_days>seller_age
    assert household.households.consumed_by_type(world.world_id)=={"flour:units":1}
    assert economy.get_account(wallet.account_id).balance_minor==balance
    assert market.get_offer(offer.offer_id).remaining_quantity==1
    assert household.run_afternoon_paid_meals(world.world_id,0,["customer"],world=world)==0
    assert household.run_morning_paid_meals(world.world_id,0,now,["customer"],world=world)==0

    with store._connect() as c:
        c.execute("DELETE FROM household_afternoon_paid_meals WHERE world_id=?",(world.world_id,))

    class NoSecondDecision:
        def decide(self,request):
            raise AssertionError("Committed action must never rerun private choice.")

    replay=AutonomousHouseholdScheduler(store,NoSecondDecision())
    assert replay.run_afternoon_paid_meals(world.world_id,0,["customer"],world=world)==0
    action_id=str(uuid5(NAMESPACE_URL,
        f"ace:paid-food:afternoon:{world.world_id}:customer:0"))
    assert store.get_action_result(action_id).accepted
    assert world.simulation_time==start+timedelta(seconds=1800)
    with store._connect() as c:
        assert c.execute("""SELECT status FROM household_afternoon_paid_meals
                            WHERE world_id=?""",(world.world_id,)).fetchone()["status"]=="ate"


def test_voluntary_refusal_and_prior_morning_meal_prevent_double_food(tmp_path):
    data,household,offer=_purchased_after_morning(tmp_path)
    store,world,now,*_=data

    class Declines:
        def decide(self,request):
            return HouseholdChoice(action="no_action",reason="Declined a meal.")

    refusal=AutonomousHouseholdScheduler(store,Declines())
    start=world.simulation_time
    assert refusal.run_afternoon_paid_meals(world.world_id,0,["customer"],world=world)==0
    assert world.simulation_time==start
    assert refusal._request(world.world_id,"customer",0).owned_paid_flour==1
    assert refusal.run_afternoon_paid_meals(world.world_id,0,["customer"],world=world)==0

    # On a fresh world, purchasing food before the morning action means the
    # authoritative morning meal consumes the only daily allowance.
    (tmp_path/"another").mkdir()
    other=scenario(tmp_path/"another")
    store2,world2,at2,people,economy,system,wallet,orgs,seller,buyer,sfac,bfac,goods,market=other
    item=orgs.issue_resource(seller.organization_id,"seller",sfac.facility_id,
                             "flour","Flour",2,"units","valid",at2)
    offer2=market.post_offer(seller.organization_id,"seller",item.stack_id,2,50,at2)
    actor=store2.load_character("customer")
    actor.body.hunger=.9
    store2.save_character(actor)
    agent=AutonomousHouseholdScheduler(store2)
    assert agent.run_day(world2.world_id,0,at2,["customer"],retain_paid_food=True).fulfilled==1
    assert agent.run_morning_paid_meals(world2.world_id,0,at2,["customer"],world=world2)==1
    after=world2.simulation_time
    assert agent.run_afternoon_paid_meals(world2.world_id,0,["customer"],world=world2)==0
    assert world2.simulation_time==after
    assert agent.households.consumed_by_type(world2.world_id)=={"flour:units":1}


def test_afternoon_paid_food_rolls_back_atomically(tmp_path):
    data,household,offer=_purchased_after_morning(tmp_path)
    store,world,now,*_=data
    start=world.simulation_time
    hunger=store.load_character("customer").body.hunger
    with store._connect() as c:
        c.execute("""CREATE TRIGGER block_meal BEFORE INSERT
                     ON household_food_consumption BEGIN
                     SELECT RAISE(ABORT,'forced rollback'); END""")
    with pytest.raises(sqlite3.IntegrityError,match="forced rollback"):
        household.run_afternoon_paid_meals(world.world_id,0,["customer"],world=world)
    assert world.simulation_time==start
    assert store.load_character("customer").body.hunger==hunger
    assert household._request(world.world_id,"customer",0).owned_paid_flour==1
    with store._connect() as c:
        assert c.execute("SELECT COUNT(*) n FROM household_afternoon_paid_meals").fetchone()["n"]==0
        c.execute("DROP TRIGGER block_meal")
    assert household.run_afternoon_paid_meals(world.world_id,0,["customer"],world=world)==1


def test_local_care_snapshot_does_not_export_private_actor_state(tmp_path):
    data,household,offer=_purchased_after_morning(tmp_path)
    store,world,now,*_=data
    request=household._request(world.world_id,"customer",0)
    assert classify_nutrition_opportunity(request)=="owned_paid_food"
    observation=nutrition_readiness_snapshot(
        store,world.world_id,[request],{"customer"})
    assert observation["workers_observed"]==1
    assert observation["categories"]["owned_paid_food"]==1
    assert "customer" not in str(observation)
    assert "wallet_minor" not in str(observation)
    assert classify_nutrition_opportunity(
        request.model_copy(update={"owned_paid_flour":0,"offers":[]})
    )=="no_local_offer"
    with pytest.raises(ValueError):
        nutrition_readiness_snapshot(store,"wrong-world",[request],{"customer"})
    with pytest.raises(ValueError):
        nutrition_readiness_snapshot(store,world.world_id,[request,request],{"customer"})


def test_short_matched_economy_reconciles_real_money_and_food(tmp_path):
    study=compare_same_day_nutrition(
        output=tmp_path/"paired",days=2,seeds=(77,))
    assert len(study["groups"])==4
    for group in study["groups"].values():
        before,after=group["next_morning"],group["voluntary_same_day"]
        assert before["opening_world_cash_minor"]==after["opening_world_cash_minor"]
        assert before["opening_materials"]==after["opening_materials"]
        for arm in (before,after):
            assert arm["flour_eaten"]>=arm["paid_morning_meals"]+arm["paid_afternoon_meals"]
            assert arm["nutrition_readiness"]["overall"]["before_morning_market"]["workers_observed"]==6
            assert arm["nutrition_readiness"]["overall"]["after_afternoon_market"]["workers_observed"]==6


def test_invalid_modes_fail_before_creating_world(tmp_path):
    with pytest.raises(ValueError,match="Afternoon paid meals"):
        renewable_trial(output=tmp_path/"bad",afternoon_paid_meals=True)
    with pytest.raises(ValueError,match="Nutrition observer"):
        renewable_trial(output=tmp_path/"bad2",nutrition_readiness_audit=True)
    with pytest.raises(ValueError):
        compare_same_day_nutrition(output=tmp_path/"duplicate",seeds=(77,77))
    assert not (tmp_path/"bad").exists()
    assert not (tmp_path/"bad2").exists()
    assert not (tmp_path/"duplicate").exists()
    with pytest.raises(ValueError):
        summarize_nutrition_readiness([])

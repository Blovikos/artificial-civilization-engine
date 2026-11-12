"""Time-bearing paid meals are causal, paid, transactional and replay-safe."""
from datetime import timedelta
from uuid import uuid5, NAMESPACE_URL
import sqlite3

import pytest

from app.domain.models import ActionProposal
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.autonomous_households import AutonomousHouseholdScheduler
from app.simulation.daily_personal_recovery import DailyPersonalRecovery
from app.simulation.engine import SimulationEngine
from test_enterprise_operations import scenario


def _purchased_food(tmp_path):
    store,world,now,people,econ,system,wallet,orgs,seller,buyer,sfac,bfac,goods,market=scenario(tmp_path)
    flour=orgs.issue_resource(seller.organization_id,"seller",sfac.facility_id,
        "flour","Flour",2,"units","food",now)
    offer=market.post_offer(seller.organization_id,"seller",flour.stack_id,2,50,now)
    actor=store.load_character("customer")
    actor.body.hunger=.9
    actor.body.energy=.1
    store.save_character(actor)
    scheduler=AutonomousHouseholdScheduler(store)
    bought=scheduler.run_day(world.world_id,0,now,["customer"],retain_paid_food=True)
    assert bought.fulfilled==1 and bought.spent_minor==50
    assert scheduler._request(world.world_id,"customer",1).owned_paid_flour==1
    assert scheduler.households.consumed_by_type(world.world_id)=={}
    return store,world,now,econ,wallet,market,offer,scheduler


def test_paid_food_action_spends_real_time_and_stock_atomically(tmp_path):
    store,world,now,econ,wallet,market,offer,scheduler=_purchased_food(tmp_path)
    world.properties["paid_food_duration_seconds"]=1800
    store.save_world(world)
    before=world.simulation_time
    seller_before=store.load_character("seller").body.age_days
    funds=econ.get_account(wallet.account_id).balance_minor
    assert scheduler.run_morning_paid_meals(world.world_id,1,now,
        ["customer"],world=world)==1
    assert world.simulation_time==before+timedelta(seconds=1800)
    assert store.load_world(world.world_id).simulation_time==world.simulation_time
    assert store.load_character("seller").body.age_days>seller_before
    assert store.load_character("customer").body.hunger<.9
    assert scheduler.households.consumed_by_type(world.world_id)=={"flour:units":1}
    assert scheduler._request(world.world_id,"customer",1).owned_paid_flour==0
    assert market.get_offer(offer.offer_id).remaining_quantity==1
    assert econ.get_account(wallet.account_id).balance_minor==funds
    assert scheduler.run_morning_paid_meals(world.world_id,1,now,
        ["customer"],world=world)==0
    with store._connect() as c:
        c.execute("DELETE FROM household_morning_paid_meals WHERE world_id=?",
            (world.world_id,))
    assert AutonomousHouseholdScheduler(store).run_morning_paid_meals(
        world.world_id,1,now,["customer"],world=world)==0
    assert world.simulation_time==before+timedelta(seconds=1800)
    action_id=str(uuid5(NAMESPACE_URL,
        f"ace:paid-food:{world.world_id}:customer:1"))
    assert store.get_action_result(action_id).accepted


def test_no_unpaid_or_remote_flour_can_be_eaten_as_paid_food(tmp_path):
    store,world,now,people,econ,system,wallet,orgs,seller,buyer,sfac,bfac,goods,market=scenario(tmp_path)
    actor=store.load_character("customer")
    actor.body.hunger=.9
    store.save_character(actor)
    result=SimulationEngine(store).step(world,actor,proposal=ActionProposal(
        action_id="forged-paid-food",world_id=world.world_id,
        actor_character_id="customer",action_type="eat_owned_flour",
        parameters={"local_day":0},proposed_at=world.simulation_time))
    assert not result.result.accepted
    assert result.result.failure_code=="paid_food_unavailable"
    assert store.get_action_result("forged-paid-food") is not None
    assert AutonomousHouseholdScheduler(store).households.consumed_by_type(
        world.world_id)=={}


def test_atomic_paid_food_rollback_prevents_free_time_and_hunger_relief(tmp_path):
    store,world,now,econ,wallet,market,offer,scheduler=_purchased_food(tmp_path)
    before=world.simulation_time
    hunger=store.load_character("customer").body.hunger
    with store._connect() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS household_food_consumption(
            world_id TEXT,buyer_character_id TEXT,local_day INTEGER,
            resource_type TEXT,quantity INTEGER,
            PRIMARY KEY(world_id,buyer_character_id,local_day))""")
        c.execute("""CREATE TRIGGER reject_food BEFORE INSERT
            ON household_food_consumption BEGIN
            SELECT RAISE(ABORT,'deliberate rollback');
            END""")
    with pytest.raises(sqlite3.IntegrityError,match="deliberate rollback"):
        scheduler.run_morning_paid_meals(world.world_id,1,now,
            ["customer"],world=world)
    assert world.simulation_time==before
    assert store.load_world(world.world_id).simulation_time==before
    assert store.load_character("customer").body.hunger==hunger
    assert scheduler._request(world.world_id,"customer",1).owned_paid_flour==1
    assert scheduler.households.consumed_by_type(world.world_id)=={}
    assert not store.get_action_result(str(uuid5(NAMESPACE_URL,
        f"ace:paid-food:{world.world_id}:customer:1")))
    with store._connect() as c:
        c.execute("DROP TRIGGER reject_food")
    assert scheduler.run_morning_paid_meals(world.world_id,1,now,
        ["customer"],world=world)==1


def test_independent_post_paid_meal_rest_has_real_duration_and_no_replay(tmp_path):
    store,world,now,econ,wallet,market,offer,scheduler=_purchased_food(tmp_path)
    world.properties["paid_food_duration_seconds"]=1800
    world.properties["sleep_duration_seconds"]=7200
    store.save_world(world)
    recovery=DailyPersonalRecovery(store)
    assert recovery.rest_after_paid_meal(world,1,"customer")==0
    before=world.simulation_time
    assert scheduler.run_morning_paid_meals(world.world_id,1,now,
        ["customer"],world=world)==1
    assert recovery.rest_after_paid_meal(world,1,"customer")==1
    assert world.simulation_time==before+timedelta(seconds=9000)
    assert recovery.rest_after_paid_meal(world,1,"customer")==0
    assert DailyPersonalRecovery(store).rest_after_paid_meal(world,1,"customer")==0
    assert scheduler.households.consumed_by_type(world.world_id)=={"flour:units":1}


def test_paired_short_zero_pantry_trial_preserves_real_time_and_money(tmp_path):
    from app.experiments.renewable_economy import renewable_trial
    options=dict(seed=77,days=12,adaptive=True,regeneration_per_day=1,
        individual_households=True,individual_work_and_harvest=True,
        individual_recovery=True,sequential_care=True,paid_morning_care=True,
        initial_fatigue=True,finite_community_food=True,
        community_meals_per_location=0,coordinated_labor_market=True,
        workforce_departure_day=3)
    baseline=renewable_trial(output=tmp_path/"base",**options)
    trial=renewable_trial(output=tmp_path/"timed",
        paid_food_world_time=True,paid_food_postmeal_rest=True,**options)
    for report in (baseline,trial):
        assert report["money_conserved"] and report["funding_during_run_minor"]==0
        assert all(row["reconciles"] for row in report["enterprise_cash_bridges"])
        assert sum(report["opening_public_provisions"].values())==0
    assert sum(d["paid_morning_meals"] for d in trial["daily"])>=0
    assert all(d["paid_postmeal_sleep_actions"]>=0 for d in trial["daily"])
    with pytest.raises(ValueError,match="Timed paid food"):
        renewable_trial(output=tmp_path/"invalid",paid_food_world_time=True)


def test_recover_committed_timed_meal_after_lost_checkpoint(tmp_path):
    store,world,now,econ,wallet,market,offer,scheduler=_purchased_food(tmp_path)
    before=world.simulation_time
    assert scheduler.run_morning_paid_meals(world.world_id,1,now,
        ["customer"],world=world)==1
    assert scheduler._request(world.world_id,"customer",1).owned_paid_flour==0
    with store._connect() as c:
        c.execute("""DELETE FROM household_morning_paid_meals
            WHERE world_id=? AND character_id=? AND local_day=?""",
            (world.world_id,"customer",1))

    class MustNotDecide:
        def decide(self,request):
            raise AssertionError("Committed meal must not be decided twice")

    restarted=AutonomousHouseholdScheduler(store,MustNotDecide())
    assert restarted.run_morning_paid_meals(world.world_id,1,now,
        ["customer"],world=world)==0
    with store._connect() as c:
        receipt=c.execute("""SELECT result FROM household_morning_paid_meals
            WHERE world_id=? AND character_id=? AND local_day=?""",
            (world.world_id,"customer",1)).fetchone()
    assert receipt["result"]=="ate"
    assert restarted.households.consumed_by_type(world.world_id)=={"flour:units":1}
    assert world.simulation_time==before+timedelta(seconds=1800)
    assert restarted.run_morning_paid_meals(world.world_id,1,now,
        ["customer"],world=world)==0

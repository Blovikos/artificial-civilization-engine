"""Private household preferences are proposals; purchases and food are authoritative."""
from datetime import datetime,timezone
from app.simulation.autonomous_households import (
    HouseholdRequest,HouseholdChoice,NeedsBasedHouseholdProvider,AutonomousHouseholdScheduler)
from app.simulation.renewable_resources import RenewableResourceEngine
from app.experiments.renewable_economy import renewable_trial
from test_enterprise_operations import scenario


def test_personal_choice_depends_on_actual_hunger_and_wallet():
    p=NeedsBasedHouseholdProvider()
    req=HouseholdRequest(character_id="person",location_id="town",day=0,
        hunger=.9,wallet_minor=0,owned_paid_flour=0,offers=[])
    assert p.decide(req).action=="no_action"
    assert p.decide(req.model_copy(update={"owned_paid_flour":1})).action=="eat"
    assert p.decide(req.model_copy(update={"hunger":.1})).action=="no_action"
    assert "other_person" not in req.model_dump_json()


def test_real_purchase_consumption_and_once_per_day(tmp_path):
    store,world,now,people,econ,system,wallet,orgs,seller,buyer,sfac,bfac,goods,market=scenario(tmp_path)
    food=orgs.issue_resource(seller.organization_id,"seller",sfac.facility_id,
        "flour","Flour",2,"units","food",now)
    offer=market.post_offer(seller.organization_id,"seller",food.stack_id,2,50,now)
    actor=store.load_character("customer")
    actor.body.hunger=.9
    store.save_character(actor)
    scheduler=AutonomousHouseholdScheduler(store)
    result=scheduler.run_day(world.world_id,0,now,["customer"])
    assert result.fulfilled==1 and result.spent_minor==50
    assert scheduler.run_day(world.world_id,0,now,["customer"]).fulfilled==0
    assert scheduler.households.consumed_by_type(world.world_id)=={"flour:units":1}
    assert store.load_character("customer").body.hunger<.9
    assert econ.get_account(wallet.account_id).balance_minor==2450
    assert market.get_offer(offer.offer_id).remaining_quantity==1


def test_invalid_local_proposal_cannot_spend(tmp_path):
    store,world,now,people,econ,system,wallet,orgs,seller,buyer,sfac,bfac,goods,market=scenario(tmp_path)
    class Malicious:
        def decide(self,request):
            assert "intruder" not in request.model_dump_json()
            return HouseholdChoice(action="buy",offer_id="remote-or-forged")
    actor=store.load_character("customer")
    actor.body.hunger=.9
    store.save_character(actor)
    scheduler=AutonomousHouseholdScheduler(store,Malicious())
    assert scheduler.run_day(world.world_id,0,now,["customer"]).unfulfilled==1
    assert econ.get_account(wallet.account_id).balance_minor==2500


def test_30_day_renewable_economy_with_individual_food_choices(tmp_path):
    result=renewable_trial(output=tmp_path/"choices",seed=77,days=30,
        adaptive=True,individual_households=True)
    assert len(result["daily"])==30
    assert result["money_conserved"]
    assert sum(d["paid_orders"] for d in result["daily"])>0
    assert all(b["reconciles"] for b in result["enterprise_cash_bridges"])


def test_90_day_individual_households_balance_and_daily_food(tmp_path):
    result=renewable_trial(output=tmp_path/"individual-90",seed=77,days=90,
        adaptive=True,individual_households=True,regeneration_per_day=1)
    assert result["money_conserved"]
    assert sum(d["paid_orders"] for d in result["daily"])>0
    assert all(0<=d["flour_eaten"]<=3 for d in result["daily"])
    assert sum(d["flour_eaten"] for d in result["daily"])==result["consumed_by_type"].get("flour:units",0)


def test_purchased_food_remains_owned_then_consumed_once_before_work(tmp_path):
    store,world,now,people,econ,system,wallet,orgs,seller,buyer,sfac,bfac,goods,market=scenario(tmp_path)
    # The local seller's finite real inventory enters a verified sale, not a gift.
    flour=orgs.issue_resource(seller.organization_id,"seller",sfac.facility_id,
        "flour","Flour",2,"units","food",now)
    offer=market.post_offer(seller.organization_id,"seller",flour.stack_id,2,50,now)
    person=store.load_character("customer")
    person.body.hunger=.9
    store.save_character(person)
    scheduler=AutonomousHouseholdScheduler(store)
    bought=scheduler.run_day(world.world_id,0,now,["customer"],retain_paid_food=True)
    assert bought.fulfilled==1 and bought.spent_minor==50
    assert scheduler.households.consumed_by_type(world.world_id)=={}
    assert scheduler._request(world.world_id,"customer",1).owned_paid_flour==1
    assert econ.get_account(wallet.account_id).balance_minor==2450
    assert scheduler.run_morning_paid_meals(world.world_id,1,now,["customer"])==1
    assert scheduler.run_morning_paid_meals(world.world_id,1,now,["customer"])==0
    assert AutonomousHouseholdScheduler(store).run_morning_paid_meals(
        world.world_id,1,now,["customer"])==0
    assert scheduler.households.consumed_by_type(world.world_id)=={"flour:units":1}
    assert scheduler._request(world.world_id,"customer",1).owned_paid_flour==0
    assert market.get_offer(offer.offer_id).remaining_quantity==1
    assert econ.get_account(wallet.account_id).balance_minor==2450
    assert store.load_character("customer").body.hunger<.9

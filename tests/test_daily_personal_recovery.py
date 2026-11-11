"""Actor-private bodily rest: real time, energy and durable once-per-day action."""
from datetime import timedelta
import pytest

from app.simulation.daily_personal_recovery import (
    RecoveryRequest,RecoveryChoice,FatigueRecoveryProvider,DailyPersonalRecovery)
from app.experiments.renewable_economy import renewable_trial
from test_organization_employment import enterprise


def test_private_rest_policy_is_bounded_and_voluntary():
    request=RecoveryRequest(actor_id="x",location_id="mill",energy=.1,
        hunger=.8,health=.9,local_day=0)
    policy=FatigueRecoveryProvider()
    assert policy.decide(request).action=="sleep"
    assert policy.decide(request.model_copy(update={"energy":.8})).action=="no_action"
    assert "worker_wallet" not in request.model_dump_json()


def test_real_sleep_consumes_time_and_is_restart_idempotent(tmp_path):
    store,world,manager,worker,_,economy,orgs,org,employment,contract,order,wallet=enterprise(tmp_path)
    manager.body.energy=.1
    store.save_character(manager)
    world.properties["sleep_duration_seconds"]=7200
    world.properties["sleep_energy_recovery"]=.25
    store.save_world(world)
    recovery=DailyPersonalRecovery(store)
    before=world.simulation_time
    result=recovery.run_day(world,0,[manager.character_id])
    assert result.slept==1 and result.rejected==0
    assert world.simulation_time==before+timedelta(hours=2)
    assert store.load_character(manager.character_id).body.energy>.1
    assert store.load_character(worker.character_id).body.energy<worker.body.energy
    after=store.load_character(manager.character_id).body.energy
    assert DailyPersonalRecovery(store).run_day(world,0,[manager.character_id]).slept==0
    assert store.load_character(manager.character_id).body.energy==after
    with pytest.raises(ValueError,match="unique"):
        recovery.run_day(world,1,["manager","manager"])


def test_recovery_after_committed_sleep_without_observer_checkpoint(tmp_path):
    store,world,manager,worker,_,economy,orgs,org,employment,contract,order,wallet=enterprise(tmp_path)
    manager.body.energy=.1
    store.save_character(manager)
    world.properties["sleep_duration_seconds"]=7200
    world.properties["sleep_energy_recovery"]=.25
    store.save_world(world)
    scheduler=DailyPersonalRecovery(store)
    assert scheduler.run_day(world,0,["manager"]).slept==1
    with store._connect() as c:
        c.execute("DELETE FROM daily_recovery_decisions")
    assert DailyPersonalRecovery(store).run_day(world,0,["manager"]).slept==0
    assert world.simulation_time==store.load_world(world.world_id).simulation_time


def test_30day_individual_rest_trial_preserves_money_and_materials(tmp_path):
    result=renewable_trial(output=tmp_path/"rest",seed=77,days=30,adaptive=True,
        regeneration_per_day=1,individual_households=True,
        individual_work_and_harvest=True,individual_recovery=True)
    assert result["money_conserved"]
    assert len(result["daily"])==30
    assert all(x["rejected_rest_actions"]==0 for x in result["daily"])
    assert all(b["reconciles"] for b in result["enterprise_cash_bridges"])
    assert all(s["days_advanced"]==30 for s in result["sources"])


def test_daily_hunger_only_accrues_for_time_not_simulated_by_sleep(tmp_path):
    from app.simulation.household_market import HouseholdDemandMarket
    from app.simulation.needs import NeedsEngine
    store,world,manager,worker,_,economy,orgs,org,employment,contract,order,wallet=enterprise(tmp_path)
    worker.body.hunger=0
    store.save_character(worker)
    market=HouseholdDemandMarket(store)
    market.post_notice(world_id=world.world_id,buyer_id=worker.character_id,
        location_id="mill",resource_type="flour",max_price_minor=125)
    assert market.advance_buyer_needs(world.world_id,0,world.simulation_time,
        already_elapsed_seconds=7200)==1
    expected=22*NeedsEngine().rates.hunger_per_hour
    assert abs(store.load_character(worker.character_id).body.hunger-expected)<1e-9
    assert market.advance_buyer_needs(world.world_id,0,world.simulation_time,
        already_elapsed_seconds=7200)==0
    with pytest.raises(ValueError,match="Already elapsed"):
        market.advance_buyer_needs(world.world_id,1,world.simulation_time,
            already_elapsed_seconds=86401)

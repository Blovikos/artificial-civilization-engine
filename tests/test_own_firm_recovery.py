"""Real-transaction integration plus isolated firm-private recovery policy tests."""
import json

import pytest

from app.domain.enterprise import EnterpriseRequest
from app.experiments.renewable_economy import renewable_trial
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.enterprise import EnterpriseEngine
from app.simulation.enterprise_production_continuity import ProductionContinuityEngine
from app.simulation.firm_cash_resilience import FirmCashClose, FirmCashHistory
from app.simulation.own_firm_recovery import OwnFirmRecoveryProvider
from test_enterprise_operations import scenario


def _snapshot(world, org, day, sales, operating, pressure):
    return FirmCashClose(
        world_id=world,organization_id=org,day=day,
        treasury_minor=20 if pressure else 650,
        sales_minor=sales,payroll_minor=0,
        other_operating_net_minor=operating-sales,
        operating_net_minor=operating,financing_net_minor=0,
        unclassified_net_minor=0,total_net_minor=operating,
        changes_since_previous_minor=0,cash_reconciles=True,
        cash_pressure=pressure)


def _stage(history, rows):
    """Only synthetic own-history policy inputs; no ledger mutation or fake sales."""
    with history.store._connect() as c:
        for close in rows:
            c.execute("""INSERT INTO firm_cash_daily_closes
                (world_id,organization_id,local_day,close_json)
                VALUES(?,?,?,?)""",
                (close.world_id,close.organization_id,close.day,
                 close.model_dump_json()))


def test_cash_deficits_pause_new_production_and_real_manager_can_resume(tmp_path):
    store,world,now,people,economy,system,wallet,orgs,seller,buyer,sfac,bfac,goods,market=scenario(tmp_path)
    history=FirmCashHistory(store)
    oid=seller.organization_id
    _stage(history,[
        _snapshot(world.world_id,oid,0,0,0,False),
        _snapshot(world.world_id,oid,1,0,-150,True),
        _snapshot(world.world_id,oid,2,0,-350,True),
    ])
    policy=OwnFirmRecoveryProvider(history,world.world_id,"grain",95)
    initial=ProductionContinuityEngine(store).status(world.world_id,oid,now)
    assert initial.new_orders_allowed and not initial.manager_paused
    req=EnterpriseRequest(
        organization_id=oid,manager_character_id="seller",
        location_id="town",simulation_time=now,currency="RUB",
        treasury_balance_minor=20,organization_status="active",
        resources=[],local_offers=[],active_orders=[],facility_ids=[sfac.facility_id],
        own_production_continuity=initial.model_dump(mode="json"))
    evidence=policy.evidence(req)
    assert evidence.completed_closes==3
    assert evidence.consecutive_negative_operating_periods==2
    assert evidence.last_period_sales_minor==0
    assert evidence.recommended_action=="pause_production"
    assert policy.decide(req).action=="pause_production"
    actual=market.decide(oid,"seller","town",now,policy,"crisis-stop")
    assert actual.manager_paused and not actual.new_orders_allowed
    assert actual.revision==1
    # The manager's *committed* pause is replayable even if subsequent
    # decisions now observe a different paused state.
    replay=ProductionContinuityEngine(store).set_paused(
        world.world_id,oid,"seller",True,
        "Own committed cash closes show recurring outflows and low liquidity.",
        now,"enterprise-decision:crisis-stop")
    assert replay==actual
    assert ProductionContinuityEngine(store).status(world.world_id,oid,now).revision==1
    assert economy.get_account(seller.treasury_account_id).balance_minor==0

    # Recovery signal consists of two new completed positive periods and
    # actual sale amounts in source snapshots. This part is policy-unit-only;
    # independent integration tests separately audit real ledgers.
    _stage(history,[
        _snapshot(world.world_id,oid,3,100,-300,False),
        _snapshot(world.world_id,oid,4,300,-100,False),
    ])
    req2=req.model_copy(update={
        "own_production_continuity":{
            **actual.model_dump(mode="json"),"manager_paused":True}})
    recovered=policy.evidence(req2)
    assert recovered.last_period_sales_minor==200
    assert recovered.consecutive_negative_operating_periods==0
    assert recovered.recommended_action=="resume_production"
    resumed=market.decide(oid,"seller","town",now,policy,"crisis-resume")
    assert not resumed.manager_paused and resumed.new_orders_allowed
    assert resumed.revision==2


def test_default_cannot_be_overridden_by_private_recovery_strategy(tmp_path):
    store,world,now,people,economy,system,wallet,orgs,seller,buyer,sfac,bfac,goods,market=scenario(tmp_path)
    history=FirmCashHistory(store)
    oid=seller.organization_id
    _stage(history,[
        _snapshot(world.world_id,oid,0,0,0,False),
        _snapshot(world.world_id,oid,1,100,50,False),
        _snapshot(world.world_id,oid,2,300,100,False),
    ])
    policy=OwnFirmRecoveryProvider(history,world.world_id,"grain",95)
    request=EnterpriseRequest(
        organization_id=oid,manager_character_id="seller",location_id="town",
        simulation_time=now,currency="RUB",treasury_balance_minor=650,
        organization_status="active",resources=[],local_offers=[],active_orders=[],
        facility_ids=[sfac.facility_id],
        own_production_continuity={"manager_paused":True,"blocked_by_default":True},
        own_debt_exposure={"credit_frozen":True})
    assert policy.evidence(request).recommended_action=="market"
    assert policy.decide(request).action!="resume_production"
    with pytest.raises(ValueError,match="another world's"):
        OwnFirmRecoveryProvider(history,"foreign-world","grain").evidence(request)


def test_recovery_policy_requires_separate_opt_in_and_never_invents_money(tmp_path):
    path=tmp_path/"invalid"
    with pytest.raises(ValueError,match="requires opt-in firm cash discipline"):
        renewable_trial(output=path,days=2,adaptive=True,firm_crisis_management=True)
    assert not path.exists()

    out=tmp_path/"real"
    report=renewable_trial(output=out,seed=77,days=4,adaptive=True,
        firm_cash_discipline=True,firm_crisis_management=True,
        individual_work_and_harvest=True,individual_households=True,
        individual_recovery=True,sequential_care=True,paid_morning_care=True,
        paid_food_world_time=True,finite_community_food=True,
        community_meals_per_location=0,coordinated_labor_market=True)
    assert report["firm_crisis_management"]
    assert len(report["firm_cash_history"])==4
    assert report["funding_during_run_minor"]==0
    assert report["money_conserved"]
    assert all(x["reconciles"] for x in report["enterprise_cash_bridges"])
    assert all(f["cash_reconciles"] for d in report["firm_cash_history"]
               for f in d["firms"])
    assert all(0<=x["day"]<=4 for x in report["firm_crisis_actions"])
    assert all("organization_id" in x and "revision" in x
               for x in report["firm_crisis_actions"])
    saved=json.loads((out/"renewable-report.json").read_text(encoding="utf-8"))
    assert saved["firm_crisis_actions"]==report["firm_crisis_actions"]
    assert saved["firm_crisis_management"] is True

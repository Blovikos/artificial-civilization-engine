"""#212 integrated B proof: real owners and one persisted 12-resident writer.

Offline fixture is explicitly supplied consent, not scientific cognition/survival.
"""
from dataclasses import replace
from datetime import timedelta
import json

import pytest

from app.domain.models import WorldObject
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.b_livelihood_economy_v1 import B_BUY_DURATION_SECONDS
from app.simulation.economy import EconomicEngine
from app.simulation.enterprise import EnterpriseEngine
from app.simulation.resident_activity_biology_v1 import BiologyPhysicalTimeAdapterV1
from app.simulation.resident_activity_economy_v1 import EconomyDueV1
from app.simulation.resident_activity_lifecycle import (
    ActivityBlocked, ActivityBoundaryV1, ActivityTerminalV1,
    ResidentActivityLifecycleV1, ActivityStartV1, PaidWorkTermsV1,
    PHYSICAL_PROPERTY, RESOURCE_PROPERTY,
)
from app.simulation.resident_livelihood_binding_v1 import (
    BiologyLivelihoodCompletionV1, BiologyLivelihoodResourcesV1,
)
from app.simulation.resident_livelihood_dispatcher_v1 import (
    ExplicitOfflineLivelihoodFixtureV1, ResidentLivelihoodDispatcherV1,
)
from test_core_economy_integration_v1 import funded_world


def upgraded(tmp_path, *, fault=None, resources=True):
    data = funded_world(tmp_path,capital=100)
    (store,world,people,_,econ,orgs,org,_,contract,order,
     worker_wallet,manager_wallet,_,_) = data
    worker=people[1]
    if resources:
        loc=worker.body.location_id
        world.objects["b-public-water"] = WorldObject(
            object_id="b-public-water",name="Finite public water",location_id=loc,
            properties={"consumable_type":"water","water_quantity_ml":500,
                "water_capacity_ml":500,"water_portion_ml":250,
                "water_duration_seconds":60,"water_thirst_relief":0.2,
                "water_origin_receipt":"fixture-opening-500ml",
                "water_access_policy":"public"})
        world.objects["b-public-bed"] = WorldObject(
            object_id="b-public-bed",name="Public real rest asset",location_id=loc,
            properties={"sleep_asset_type":"bed","sleep_access_policy":"public",
                        "sleep_capacity_slots":12})
    world.properties.update({
        "core_resident_livelihood_dispatcher_v1":1,
        "biology_owned_food_contract":"biology.owned_food_eat.v1",
        RESOURCE_PROPERTY:"core.biology_livelihood_resources.v1",
    })
    store.save_world(world)
    physics=BiologyPhysicalTimeAdapterV1()
    assert world.properties[PHYSICAL_PROPERTY]==physics.contract_version
    core=ResidentActivityLifecycleV1(
        store,BiologyLivelihoodResourcesV1(),physics,EconomyDueV1(store),
        BiologyLivelihoodCompletionV1(store,manager_fee_minor=100),fault=fault)
    core.install_schema(world)
    return data,core,ResidentLivelihoodDispatcherV1(core)


def boundary(world,name,seconds=86400):
    return ActivityBoundaryV1(
        world.world_id,name,world.simulation_time,world.simulation_tick,
        world.simulation_time+timedelta(seconds=seconds))


def test_private_voluntary_work_12_physical_bodies_and_replay(tmp_path):
    data,core,d=upgraded(tmp_path)
    store,world,people=data[:3]
    worker=people[1]
    first=d.observe(world,people,worker.character_id)
    assert first.version=="cognition.actor_private_livelihood_gateway.v1"
    assert first.actor_id==worker.character_id
    assert len([o for o in first.opportunities if o.kind=="work"])==1
    assert "account_json" not in repr(first)
    assert "other_private" not in repr(first)
    initial_ages=[p.body.age_days for p in people]
    policy=ExplicitOfflineLivelihoodFixtureV1(preference=("work",))
    started=d.invite(world,people,worker.character_id,policy)
    assert started["status"]=="active"
    assert world.simulation_tick==0
    with pytest.raises(ActivityBlocked,match="decision|occupied|already"):
        d.invite(world,people,worker.character_id,policy)
    step=boundary(world,"real-paid-work",seconds=1000)
    committed=core.advance_to_next_boundary(step,world,people)
    assert committed["elapsed_seconds"]==100
    assert len(committed["physical_receipt_ids"])==12
    assert committed["completion_receipt_ids"]==["economy:paid-work:"+started["action_id"]]
    assert all(p.body.age_days==pytest.approx(b+100/86400)
               for p,b in zip(people,initial_ages))
    assert all(store.load_character(p.character_id)==p for p in people)
    assert core.advance_to_next_boundary(step,world,people)==committed
    reopened=SQLiteStore(store.database_path)
    w2=reopened.load_world(world.world_id)
    ppl=[reopened.load_character(p.character_id) for p in people]
    new=ResidentActivityLifecycleV1(
        reopened,BiologyLivelihoodResourcesV1(),BiologyPhysicalTimeAdapterV1(),
        EconomyDueV1(reopened),BiologyLivelihoodCompletionV1(
            reopened,manager_fee_minor=100))
    assert new.advance_to_next_boundary(step,w2,ppl)==committed
    with reopened._connect() as c:
        assert c.execute("SELECT COUNT(*) FROM work_records").fetchone()[0]==1
        assert c.execute("SELECT COUNT(*) FROM core_activity_physical_receipts_v1").fetchone()[0]==12
        assert c.execute("SELECT COUNT(*) FROM core_activity_livelihood_decisions_v1 WHERE status='started'").fetchone()[0]==1


def test_refusal_no_clock_and_wrong_actor_private_replay_denied(tmp_path):
    data,core,d=upgraded(tmp_path)
    store,w,people=data[:3]
    refusals=ExplicitOfflineLivelihoodFixtureV1(decline_actor_ids=frozenset(
        (p.character_id for p in people)))
    for p in people:
        assert d.invite(w,people,p.character_id,refusals)["status"]=="decline"
    assert w.simulation_tick==0
    with store._connect() as c:
        assert c.execute("SELECT COUNT(*) FROM core_activity_actions_v1").fetchone()[0]==0
        assert c.execute("SELECT COUNT(*) FROM core_activity_livelihood_decisions_v1").fetchone()[0]==12
    obs=d.observe(w,people,people[1].character_id)
    old=refusals.decide(obs)
    with pytest.raises(ActivityBlocked,match="Forged|different"):
        core.record_livelihood_decision(replace(old,reason_code="edited",
            decision_id="other"),w,people)
    assert all(store.load_character(p.character_id)==p for p in people)


def test_real_local_buy_last_unit_and_owned_eat_positive_elapsed(tmp_path):
    data,core,d=upgraded(tmp_path)
    (store,w,people,_,econ,orgs,org,_,_,order,wallet,_,_,_)=data
    manager,worker,other=people[:3]
    d.invite(w,people,worker.character_id,
             ExplicitOfflineLivelihoodFixtureV1(preference=("work",)))
    core.advance_to_next_boundary(boundary(w,"work-paid",1000),w,people)
    assert econ.get_account(wallet.account_id).balance_minor==100
    # Explicitly declared paid opening inventory for this commerce probe;
    # separate renewable->manufacture full provenance is a second witness.
    flour=orgs.issue_resource(
        org.organization_id,manager.character_id,order.facility_id,
        "flour","Audited opening flour",1,"units",
        "explicit scenario opening, not an earned harvest",w.simulation_time)
    offer=EnterpriseEngine(store).post_offer(
        org.organization_id,manager.character_id,flour.stack_id,1,10,
        w.simulation_time,idempotency_key="b-one-last-unit")
    # Funds for a genuine competing buyer are a separately audited opening
    # transfer, not a hidden worker/manager or Core subsidy.
    other_wallet=econ.get_character_wallet(w.world_id,other.character_id,"RUB")
    system=econ.create_system_account(w.world_id,"buyer-competition-fixture","RUB")
    econ._transfer(w.world_id,system.account_id,other_wallet.account_id,100,
                   "opening-other", "system_funding",w.simulation_time)
    buy_policy=ExplicitOfflineLivelihoodFixtureV1(preference=("buy",))
    started=d.invite(w,people,worker.character_id,buy_policy)
    second=d.invite(w,people,other.character_id,buy_policy)
    assert started["status"]==second["status"]=="active"
    buy_clock=boundary(w,"two-buys",1000)
    tick=core.advance_to_next_boundary(buy_clock,w,people)
    assert tick["elapsed_seconds"]==B_BUY_DURATION_SECONDS
    assert len(tick["physical_receipt_ids"])==12
    with store._connect() as c:
        purchases=c.execute("""SELECT purchase_id FROM enterprise_purchases
            WHERE world_id=?""",(w.world_id,)).fetchall()
        assert len(purchases)==1
        first=c.execute("""SELECT terminal_receipt FROM core_activity_actions_v1
            WHERE action_id=?""",(started["action_id"],)).fetchone()[0]
        denied=c.execute("""SELECT terminal_receipt FROM core_activity_actions_v1
            WHERE action_id=?""",(second["action_id"],)).fetchone()[0]
        assert json.loads(first)["status"]=="completed"
        assert json.loads(denied)["status"]=="cancelled"
        assert c.execute("SELECT COUNT(*) FROM economy_b_purchase_receipts_v1").fetchone()[0]==1
        eaten_stack=c.execute("""SELECT received_stack_id FROM enterprise_purchases
            WHERE world_id=?""",(w.world_id,)).fetchone()[0]
    assert econ.get_account(wallet.account_id).balance_minor==90
    assert econ.get_account(other_wallet.account_id).balance_minor==100
    # No eating credit before a genuine owned-debit and another real interval.
    before_hunger=worker.body.hunger
    assert before_hunger<0.4
    # Physical time for ALL residents until the Biology signed hunger gate.
    for i in range(2):
        core.advance_to_next_boundary(boundary(w,"passive-"+str(i),8*3600),
                                      w,people)
    assert worker.body.hunger>=0.4
    eat_policy=ExplicitOfflineLivelihoodFixtureV1(preference=("eat",))
    meal=d.invite(w,people,worker.character_id,eat_policy)
    assert meal["status"]=="active"
    prior=worker.body.hunger
    eaten=core.advance_to_next_boundary(boundary(w,"eat-real",3600),w,people)
    assert eaten["elapsed_seconds"]==1800
    assert len(eaten["physical_receipt_ids"])==12
    assert worker.body.hunger<prior
    assert all(store.load_character(p.character_id)==p for p in people)
    with store._connect() as c:
        receipt=json.loads(c.execute("""SELECT receipt_json FROM core_activity_livelihood_receipts_v1
            WHERE action_id=?""",(meal["action_id"],)).fetchone()[0])
        assert receipt["biology"]["debit_receipt_id"]==receipt["economy"]["debit_receipt_id"]
        assert receipt["biology"]["purchase_id"]==receipt["economy"]["purchase_id"]
        assert receipt["economy"]["quantity_after_units"]==0
        assert c.execute("""SELECT COUNT(*) FROM resource_stacks
            WHERE stack_id=?""",(eaten_stack,)).fetchone()[0]==0


@pytest.mark.parametrize("stage",["after_start_sql","after_body_sql","after_biology_completion_sql","after_receipt_sql"])
def test_integrated_writer_fault_prevents_partial_world_actor_payroll(stage,tmp_path):
    signal={"enabled":False}
    def fault(at):
        if signal["enabled"] and at==stage:
            raise RuntimeError("injected:"+stage)
    data,core,d=upgraded(tmp_path,fault=fault)
    store,w,people=data[:3]
    policy=ExplicitOfflineLivelihoodFixtureV1(preference=("work",))
    if stage=="after_start_sql":
        before=[p.model_dump_json() for p in people]
        signal["enabled"]=True
        with pytest.raises(RuntimeError):
            d.invite(w,people,people[1].character_id,policy)
        assert [p.model_dump_json() for p in people]==before
        with store._connect() as c:
            assert c.execute("SELECT COUNT(*) FROM core_activity_actions_v1").fetchone()[0]==0
            assert c.execute("SELECT COUNT(*) FROM core_activity_livelihood_decisions_v1").fetchone()[0]==0
    else:
        d.invite(w,people,people[1].character_id,policy)
        before=[p.model_dump_json() for p in people]
        signal["enabled"]=True
        with pytest.raises(RuntimeError):
            core.advance_to_next_boundary(boundary(w,"fault",1000),w,people)
        assert [p.model_dump_json() for p in people]==before
        assert w==store.load_world(w.world_id)
        with store._connect() as c:
            assert c.execute("SELECT COUNT(*) FROM work_records").fetchone()[0]==0
            assert c.execute("SELECT COUNT(*) FROM core_activity_boundaries_v1").fetchone()[0]==0
    assert w==store.load_world(w.world_id)


def test_bounded_two_virtual_day_12_body_clock_and_day_evidence(tmp_path):
    """Engineering witness only: one real paid shift plus 48h shared physics."""
    data,core,dispatcher=upgraded(tmp_path)
    store,world,people=data[:3]
    start=world.simulation_time
    age=[p.body.age_days for p in people]
    labor=dispatcher.invite(
        world,people,people[1].character_id,
        ExplicitOfflineLivelihoodFixtureV1(preference=("work",)))
    first=core.advance_to_next_boundary(boundary(world,"witness-work",1000),
                                        world,people)
    assert first["elapsed_seconds"]==100
    assert first["completion_receipt_ids"]==["economy:paid-work:"+labor["action_id"]]
    # Exactly two full virtual days after the actual paid-work close; no
    # per-resident second clock and no fictional sleep/food/water actions.
    interval_start=world.simulation_time
    target=interval_start+timedelta(days=2)
    receipts=[first]
    while world.simulation_time<target:
        req=ActivityBoundaryV1(
            world.world_id,"2day:"+str(world.simulation_tick),
            world.simulation_time,world.simulation_tick,target)
        receipt=core.advance_to_next_boundary(req,world,people)
        assert receipt["elapsed_seconds"]>0
        assert len(receipt["physical_receipt_ids"])==12
        receipts.append(receipt)
    assert world.simulation_time==target
    assert sum(x["elapsed_seconds"] for x in receipts)==100+172800
    assert all(p.body.age_days==pytest.approx(b+(172900/86400))
               for p,b in zip(people,age))
    assert all(store.load_character(p.character_id)==p for p in people)
    with store._connect() as c:
        rows=c.execute("""SELECT actor_id,receipt_json FROM
            core_activity_physical_receipts_v1 WHERE world_id=?""",
            (world.world_id,)).fetchall()
        assert len(rows)==12*len(receipts)
        totals={p.character_id:0 for p in people}
        for row in rows:
            details=json.loads(row["receipt_json"])
            assert details["elapsed_seconds"]>0
            assert details["actor_id"]==row["actor_id"]
            totals[row["actor_id"]]+=details["elapsed_seconds"]
        assert set(totals.values())=={172900}
        days=c.execute("""SELECT day_end_utc,COUNT(*) AS n
            FROM core_activity_day_snapshots_v1 WHERE world_id=?
            GROUP BY day_end_utc""",(world.world_id,)).fetchall()
        assert len(days)==2
        assert all(row["n"]==12 for row in days)
    print(json.dumps({"proof":"engineering_only","elapsed_seconds":172900,
        "physical_person_seconds":172900*12,"unique_residents":12,
        "calendar_day_boundaries":2,"completed_paid_work":1,
        "scientific_survival_claim":False},sort_keys=True))

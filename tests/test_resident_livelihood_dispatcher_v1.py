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


def upgraded(tmp_path, *, fault=None, resources=True, capital=100, preinstalled_data=None):
    data = preinstalled_data if preinstalled_data is not None else funded_world(tmp_path,capital=capital)
    (store,world,people,_,econ,orgs,org,_,contract,order,
     worker_wallet,manager_wallet,_,_) = data
    # From an ALREADY signed old paid-B world. Never standalone-save a
    # registered B world or invent opening water/food during migration.
    worker=people[1]
    physics=BiologyPhysicalTimeAdapterV1()
    assert world.properties[PHYSICAL_PROPERTY]==physics.contract_version
    core=ResidentActivityLifecycleV1(
        store,BiologyLivelihoodResourcesV1(),physics,EconomyDueV1(store),
        BiologyLivelihoodCompletionV1(store,manager_fee_minor=100),fault=fault)
    migrated=core.upgrade_paid_b_to_livelihood(world,people)
    assert migrated["origin"]=="signed_paid_b"
    assert migrated["world_clock_seconds"]==0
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
            decision_id="other"),w,people,
            gateway_token=core._livelihood_gateway_token)
    assert all(store.load_character(p.character_id)==p for p in people)


def test_real_local_buy_last_unit_and_owned_eat_positive_elapsed(tmp_path):
    preinstalled,_,_=sourced_funded_world(tmp_path,capital=100,competition=True)
    data,core,d=upgraded(tmp_path,preinstalled_data=preinstalled)
    (store,w,people,_,econ,orgs,org,_,_,order,wallet,_,_,_)=data
    manager,worker,other=people[:3]
    d.invite(w,people,worker.character_id,
             ExplicitOfflineLivelihoodFixtureV1(preference=("work",)))
    core.advance_to_next_boundary(boundary(w,"work-paid",1000),w,people)
    assert econ.get_account(wallet.account_id).balance_minor==100
    # Finite opening flour and competing buyer's funded wallet were explicitly
    # installed through authorized owner APIs BEFORE any B lifecycle marker.
    # No external inventory or cash writer runs after enrollment.
    other_wallet=econ.get_character_wallet(w.world_id,other.character_id,"RUB")
    assert econ.get_account(other_wallet.account_id).balance_minor==100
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
        from app.domain.enterprise import EnterprisePurchase
        purchase=EnterprisePurchase.model_validate_json(c.execute(
            """SELECT purchase_json FROM enterprise_purchases
            WHERE world_id=?""",(w.world_id,)).fetchone()[0])
        eaten_stack=purchase.received_stack_id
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



def test_genuine_renewable_to_paid_work_to_bought_and_eaten_flour(tmp_path):
    """Bounded full material/wage/food chain; no fictitious supply at buy/eat."""
    from app.domain.models import PhysicalConditionState
    from app.domain.production import ProductionRecipe, ResourceRequirement
    from app.simulation.harvest_compensation import HarvestCompensationEngine
    from app.simulation.renewable_resources import RenewableResourceEngine

    data,source,natural=sourced_funded_world(tmp_path,capital=500)
    data,core,dispatcher=upgraded(tmp_path,preinstalled_data=data)
    (store,world,people,_,econ,orgs,org,_,contract,first_order,
     wallet,_,_,_)=data
    manager,worker=people[:2]
    assert natural.audit_source(source.source_id)["closing_quantity"]==5

    # An independent real existing order is completed and paid before
    # new harvested material is available to the later flour batch.
    dispatcher.invite(world,people,worker.character_id,
        ExplicitOfflineLivelihoodFixtureV1(preference=("work",)))
    first=core.advance_to_next_boundary(
        boundary(world,"source-chain-first-order",1000),world,people)
    assert first["elapsed_seconds"]==100
    assert econ.get_account(wallet.account_id).balance_minor==100

    service=HarvestCompensationEngine(store)
    agreement=service.offer(
        organization_id=org.organization_id,source_id=source.source_id,
        facility_id=first_order.facility_id,
        manager_id=manager.character_id,worker_id=worker.character_id,
        employment_contract_id=contract.contract_id,fee_minor=20,
        occurred_at=world.simulation_time)
    service.accept(agreement.agreement_id,worker.character_id,
                   world.simulation_time)
    observed=dispatcher.observe(world,people,worker.character_id)
    assert any(o.kind=="harvest" and o.handle==source.source_id
               for o in observed.opportunities)
    harvest=dispatcher.invite(world,people,worker.character_id,
        ExplicitOfflineLivelihoodFixtureV1(preference=("harvest",)))
    assert harvest["status"]=="active"
    half=boundary(world,"source-chain-harvest-450",450)
    midpoint=core.advance_to_next_boundary(half,world,people)
    assert midpoint["elapsed_seconds"]==450
    assert midpoint["completion_receipt_ids"]==[]

    # Actual crash/reopen/continue during an occupied extraction.
    reopened=SQLiteStore(store.database_path)
    w=reopened.load_world(world.world_id)
    residents=[reopened.load_character(p.character_id) for p in people]
    restarted=ResidentActivityLifecycleV1(
        reopened,BiologyLivelihoodResourcesV1(),BiologyPhysicalTimeAdapterV1(),
        EconomyDueV1(reopened),BiologyLivelihoodCompletionV1(
            reopened,manager_fee_minor=100))
    restarted.install_schema(w)
    dispatcher=ResidentLivelihoodDispatcherV1(restarted)
    second=restarted.advance_to_next_boundary(
        boundary(w,"source-chain-harvest-finish",1000),w,residents)
    assert second["elapsed_seconds"]==450
    assert len(second["physical_receipt_ids"])==12
    assert "economy:b-harvest:"+harvest["action_id"] in second["completion_receipt_ids"]
    assert restarted.advance_to_next_boundary(half,w,residents)==midpoint
    assert natural.audit_source(source.source_id)["closing_quantity"]==4
    assert econ.get_account(wallet.account_id).balance_minor==120

    # The only new grain is the one audited finite extraction. Manufacture
    # its one flour unit under an actual second contract-backed paid shift.
    recipe=ProductionRecipe(
        recipe_id="harvest-grain-flour-1u",name="Real source flour",
        inputs=[ResourceRequirement(resource_type="grain",quantity=1,unit="kg")],
        output_resource_type="flour",output_name="Purchased food",
        output_quantity=1,output_unit="units",duration_seconds=100,
        required_facility_type="mill")
    second_order=orgs.start_production(
        org.organization_id,manager.character_id,first_order.facility_id,
        recipe,required_labor_seconds=100,
        idempotency_key="source-chain-production",occurred_at=w.simulation_time)
    shift=dispatcher.invite(w,residents,worker.character_id,
        ExplicitOfflineLivelihoodFixtureV1(preference=("work",)))
    assert shift["status"]=="active"
    manufactured=restarted.advance_to_next_boundary(
        boundary(w,"source-chain-mill",1000),w,residents)
    assert manufactured["elapsed_seconds"]==100
    assert econ.get_account(wallet.account_id).balance_minor==220
    food=[s for s in orgs.list_resources(org.organization_id)
          if s.resource_type=="flour" and s.unit=="units"]
    assert len(food)==1 and food[0].quantity==1

    offer=EnterpriseEngine(store).post_offer(
        org.organization_id,manager.character_id,food[0].stack_id,
        1,10,w.simulation_time,idempotency_key="source-chain-public-food")
    bought=dispatcher.invite(w,residents,worker.character_id,
        ExplicitOfflineLivelihoodFixtureV1(preference=("buy",)))
    sold=restarted.advance_to_next_boundary(
        boundary(w,"source-chain-sale",1000),w,residents)
    assert sold["elapsed_seconds"]==300
    assert bought["status"]=="active"
    assert econ.get_account(wallet.account_id).balance_minor==210

    # Twelve independent signed real sleeps, one global 7200-second interval.
    all_rest=dispatcher.dispatch_same_head(
        w,residents,ExplicitOfflineLivelihoodFixtureV1(preference=("sleep",)))
    assert len(all_rest)==12
    assert all(result["status"]=="active" for _,result in all_rest)
    rest=restarted.advance_to_next_boundary(
        boundary(w,"source-chain-12-overlap-sleeps",3*3600),w,residents)
    assert rest["elapsed_seconds"]==7200
    assert len(rest["physical_receipt_ids"])==12
    assert len(rest["completion_receipt_ids"])==12

    # Two local portions of finite water overlap for one genuine minute.
    water_policy=ExplicitOfflineLivelihoodFixtureV1(preference=("drink",))
    dispatcher.invite(w,residents,manager.character_id,water_policy)
    dispatcher.invite(w,residents,worker.character_id,water_policy)
    water=restarted.advance_to_next_boundary(
        boundary(w,"source-chain-two-local-drinks",3600),w,residents)
    assert water["elapsed_seconds"]==60
    assert len(water["physical_receipt_ids"])==12
    assert len(water["completion_receipt_ids"])==2
    assert w.objects["b-public-water"].properties["water_quantity_ml"]==0

    # Time-to-hunger uses Biology's original rate, not a modified threshold.
    for i in range(2):
        restarted.advance_to_next_boundary(
            boundary(w,"source-chain-passive-"+str(i),8*3600),w,residents)
    assert residents[1].body.hunger>=0.4
    before=resident_before=residents[1].body.hunger
    eaten=dispatcher.invite(w,residents,worker.character_id,
        ExplicitOfflineLivelihoodFixtureV1(preference=("eat",)))
    last=restarted.advance_to_next_boundary(
        boundary(w,"source-chain-eaten",3600),w,residents)
    assert last["elapsed_seconds"]==1800
    assert residents[1].body.hunger<before
    assert len(last["physical_receipt_ids"])==12
    assert all(reopened.load_character(p.character_id)==p for p in residents)
    assert natural.audit_source(source.source_id)["harvested_quantity"]==1
    with reopened._connect() as c:
        counts={t:c.execute("SELECT COUNT(*) FROM "+t).fetchone()[0] for t in (
            "renewable_harvests","economy_b_harvest_receipts_v1",
            "work_records","enterprise_purchases","economy_b_eat_debits_v1")}
        assert counts=={"renewable_harvests":1,
            "economy_b_harvest_receipts_v1":1,
            "work_records":2,"enterprise_purchases":1,
            "economy_b_eat_debits_v1":1}
        ledger=c.execute("""SELECT SUM(amount_minor) FROM economic_ledger_entries
            WHERE world_id=?""",(w.world_id,)).fetchone()[0]
        assert ledger==0
        assert c.execute("SELECT COUNT(*) FROM core_activity_physical_receipts_v1"
                         ).fetchone()[0]%12==0
    print(json.dumps({"scope":"engineering","source_harvest_units":1,
         "real_paid_work_records":2,"public_paid_food_purchases":1,
         "owned_food_debits":1,"all_twelve_bodies":True,
         "research_or_survival_claim":False},sort_keys=True))



def sourced_funded_world(tmp_path, *, capital, competition=False):
    """Use a test-local hook BEFORE prior B installation, never a B bypass.

    Produces the regular owner-approved paid-world fixture unchanged except
    explicitly existing Biology profile, finite water/bed and finite grain.
    """
    from unittest.mock import patch
    from app.domain.models import PhysicalConditionState
    from app.simulation.renewable_resources import RenewableResourceEngine

    original=ResidentActivityLifecycleV1.install_schema
    captured={}
    def install_after_opening(self,world):
        # This hook is invoked only during existing scenario setup, BEFORE
        # the first lifecycle schema marker exists. Domain owners retain their
        # actual source, cash, employment, work and inventory APIs.
        with self.store._connect() as c:
            schema = c.execute("""SELECT 1 FROM sqlite_master
                WHERE type='table' AND name='core_activity_schema_v1'""").fetchone()
            if schema is not None:
                assert c.execute("""SELECT 1 FROM core_activity_schema_v1
                    WHERE world_id=?""",(world.world_id,)).fetchone() is None
        actor=self.store.load_character("resident-001")
        actor.body.weight_kg=70.0
        actor.body.physical_condition=PhysicalConditionState(
            skeletal_muscle_mass_kg=25.0,fat_mass_kg=15.0,
            strength_capacity=0.5,endurance_capacity=0.5)
        self.store.save_character(actor)
        loc=actor.body.location_id
        world.objects["b-public-water"]=WorldObject(
            object_id="b-public-water",name="Finite pre-enrollment water",
            location_id=loc,properties={
                "consumable_type":"water","water_quantity_ml":500,
                "water_capacity_ml":500,"water_portion_ml":250,
                "water_duration_seconds":60,"water_thirst_relief":0.2,
                "water_origin_receipt":"declared-pre-enrollment-500ml",
                "water_access_policy":"public"})
        world.objects["b-public-bed"]=WorldObject(
            object_id="b-public-bed",name="Existing rest asset",
            location_id=loc,properties={
                "sleep_asset_type":"bed","sleep_capacity_slots":12,
                "sleep_access_policy":"public"})
        world.properties["timed_harvest_epoch_utc_v1"]=world.simulation_time.replace(
            hour=0,minute=0,second=0,microsecond=0).isoformat()
        # Exact Biology #97 approved engineering physical policy unchanged.
        world.properties["timed_harvest_physics_v1"]={"grain|kg":{
            "seconds_per_unit":900,"max_duration_seconds":14400,
            "labor_intensity":0.5,"minimum_health":0.3,
            "minimum_energy":0.1,"maximum_hunger":0.9,
            "maximum_thirst":0.9,"maximum_acute_fatigue":0.9}}
        self.store.save_world(world)
        natural=RenewableResourceEngine(self.store)
        source=natural.create_source(
            world.world_id,loc,"grain","kg",5,5,2)
        natural.advance_day(source.source_id,0,world.simulation_time)
        captured["source"],captured["natural"]=source,natural
        if competition:
            from app.simulation.organizations import OrganizationEngine
            with self.store._connect() as c:
                org_id=c.execute("""SELECT organization_id FROM organizations
                    WHERE world_id=? ORDER BY organization_id""",
                    (world.world_id,)).fetchone()["organization_id"]
                facility_id=c.execute("""SELECT facility_id FROM organization_facilities
                    WHERE world_id=? AND organization_id=? LIMIT 1""",
                    (world.world_id,org_id)).fetchone()["facility_id"]
            seeded=OrganizationEngine(self.store).issue_resource(
                org_id,"resident-000",facility_id,"flour",
                "Declared opening flour",1,"units",
                "explicit pre-enrollment inventory",world.simulation_time)
            EnterpriseEngine(self.store).post_offer(
                org_id,"resident-000",seeded.stack_id,1,10,
                world.simulation_time,idempotency_key="b-one-last-unit")
            econ=EconomicEngine(self.store)
            system=econ.create_system_account(
                world.world_id,"pre-enrollment-buy-competition","RUB")
            other=econ.get_character_wallet(world.world_id,"resident-002","RUB")
            econ._transfer(world.world_id,system.account_id,other.account_id,
                           100,"pre-enrollment-opening-other",
                           "system_funding",world.simulation_time)
        return original(self,world)

    with patch.object(ResidentActivityLifecycleV1,"install_schema",install_after_opening):
        data=funded_world(tmp_path,capital=capital)
    data=list(data)
    data[2][1]=data[0].load_character(data[2][1].character_id)
    return tuple(data),captured["source"],captured["natural"]



def test_livelihood_enrollment_forbids_legacy_downgrade_and_forged_snapshot(tmp_path):
    from app.simulation.resident_activity_economy_v1 import (
        BiologyEconomyResourcesV1,BiologyEconomyCompletionV1,
    )
    data,core,dispatcher=upgraded(tmp_path)
    store,w,people=data[:3]
    old=ResidentActivityLifecycleV1(
        store,BiologyEconomyResourcesV1(),BiologyPhysicalTimeAdapterV1(),
        EconomyDueV1(store),BiologyEconomyCompletionV1(store))
    # Even a forensic SQL mutation of the persisted WorldState cannot erase
    # the independent versioned Core enrollment and resurrect paid-B writes.
    fake=w.model_copy(deep=True)
    del fake.properties["core_resident_livelihood_dispatcher_v1"]
    fake.properties[RESOURCE_PROPERTY]="core.biology_economy_resources.v1"
    with store._connect() as c:
        c.execute("BEGIN IMMEDIATE")
        store._upsert_world(c,fake)
    with pytest.raises(ActivityBlocked,match="Persisted livelihood enrollment"):
        old.install_schema(fake)
    with pytest.raises(ActivityBlocked,match="Persisted livelihood enrollment"):
        old.start(ActivityStartV1(
            fake.world_id,"forged-downgrade","resident-001","work",
            fake.simulation_time,100,
            paid_work=PaidWorkTermsV1("forged-contract","forged-order")),
            fake,people)
    with store._connect() as c:
        assert c.execute("""SELECT COUNT(*) FROM core_activity_actions_v1
            WHERE world_id=?""",(w.world_id,)).fetchone()[0]==0
        assert c.execute("""SELECT COUNT(*) FROM core_activity_livelihood_enrollments_v1
            WHERE world_id=?""",(w.world_id,)).fetchone()[0]==1


def test_deleted_enrollment_cannot_be_auto_repaired_or_advance_clock(tmp_path):
    data,core,dispatcher=upgraded(tmp_path)
    store,w,people=data[:3]
    before=w.model_dump_json()
    with store._connect() as c:
        c.execute("BEGIN IMMEDIATE")
        c.execute("""DELETE FROM core_activity_livelihood_enrollments_v1
            WHERE world_id=?""",(w.world_id,))
    with pytest.raises(ActivityBlocked,match="Missing versioned enrollment"):
        core.install_schema(w)
    with pytest.raises(ActivityBlocked,match="Missing signed B livelihood enrollment"):
        dispatcher.observe(w,people,people[1].character_id)
    assert w.model_dump_json()==before
    assert store.load_world(w.world_id)==w
    with store._connect() as c:
        assert c.execute("SELECT COUNT(*) FROM core_activity_boundaries_v1").fetchone()[0]==0



def test_untrusted_direct_forged_proposal_cannot_write_or_become_refusal(tmp_path):
    data,core,gateway=upgraded(tmp_path)
    store,world,people=data[:3]
    actor=people[1]
    visible=gateway.observe(world,people,actor.character_id)
    decision=ExplicitOfflineLivelihoodFixtureV1(
        preference=("work",)).decide(visible)
    work=next(x for x in visible.opportunities if x.kind=="work")
    request=ActivityStartV1(world.world_id,
        "b:"+decision.decision_id.removeprefix("decision:"),
        actor.character_id,"work",world.simulation_time,
        work.duration_seconds,paid_work=PaidWorkTermsV1(
            work.terms.contract_id,work.handle))
    with pytest.raises(ActivityBlocked,match="audited private gateway"):
        core.start(request,world,people,decision=decision)
    with pytest.raises(ActivityBlocked,match="audited private gateway"):
        core.record_livelihood_decision(decision,world,people)
    with pytest.raises(ActivityBlocked,match="approved explicit offline fixture"):
        gateway.invite(world,people,actor.character_id,
                       policy=lambda observation: decision)
    assert store.load_world(world.world_id)==world
    with store._connect() as c:
        assert c.execute("SELECT COUNT(*) FROM core_activity_livelihood_decisions_v1").fetchone()[0]==0
        assert c.execute("SELECT COUNT(*) FROM core_activity_actions_v1").fetchone()[0]==0

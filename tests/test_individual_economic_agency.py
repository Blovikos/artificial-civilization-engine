"""Real voluntary wage and local natural-source choices without omniscience."""
import pytest
from app.simulation.individual_economic_agency import (
    WorkOpportunity,WorkChoice,NeedsAwareWorkProvider,
    HarvestOpportunity,HarvestChoice,NeedsAwareHarvestProvider,IndividualHarvestScheduler)
from app.simulation.renewable_resources import RenewableResourceEngine
from app.experiments.renewable_economy import renewable_trial
from test_enterprise_operations import scenario


def test_worker_can_decline_or_accept_own_local_shift():
    policy=NeedsAwareWorkProvider()
    request=WorkOpportunity(actor_id="worker",location_id="town",
        workplace_location_id="town",contract_id="c",wage_minor=100,wallet_minor=0,
        hunger=.3,energy=.9,initiative=.6,paid_duration_seconds=100)
    assert policy.decide(request).action=="work"
    assert policy.decide(request.model_copy(update={"hunger":.96})).action=="decline"
    assert policy.decide(request.model_copy(update={"wallet_minor":2000})).action=="decline"
    assert policy.decide(request.model_copy(update={"wallet_minor":2000,"prior_warnings":1})).action=="work"
    assert policy.decide(request.model_copy(update={"hunger":.96,"prior_warnings":2})).action=="decline"
    assert policy.decide(request.model_copy(update={"workplace_location_id":"remote"})).action=="decline"
    assert "other_worker" not in request.model_dump_json()


def test_local_harvest_choices_are_finite_and_not_compulsory():
    policy=NeedsAwareHarvestProvider()
    r=HarvestOpportunity(actor_id="manager",source_id="s",location_id="town",
        facility_id="f",organization_id="o",resource_type="grain",
        available_quantity=1,own_local_quantity=0,
        hunger=.3,energy=.9,initiative=.7)
    assert policy.decide(r).quantity==1
    assert policy.decide(r.model_copy(update={"energy":.1})).quantity==0
    assert policy.decide(r.model_copy(update={"own_local_quantity":2})).quantity==0


def test_authoritative_harvest_and_restart_idempotency(tmp_path):
    store,world,now,people,econ,system,wallet,orgs,seller,buyer,sfac,bfac,goods,market=scenario(tmp_path)
    nature=RenewableResourceEngine(store)
    source=nature.create_source(world.world_id,"town","ore","kg",5,3,1)
    nature.advance_day(source.source_id,0,now)
    sch=IndividualHarvestScheduler(store)
    q=sch.run(source.source_id,seller.organization_id,"seller",sfac.facility_id,0,now)
    assert q==2
    restarted=IndividualHarvestScheduler(store)
    assert restarted.run(source.source_id,seller.organization_id,"seller",sfac.facility_id,0,now)==0
    audit=nature.audit_source(source.source_id)
    assert audit["harvested_quantity"]==2
    assert audit["closing_quantity"]==1


def test_invalid_source_proposal_cannot_create_material(tmp_path):
    store,world,now,people,econ,system,wallet,orgs,seller,buyer,sfac,bfac,goods,market=scenario(tmp_path)
    nature=RenewableResourceEngine(store)
    source=nature.create_source(world.world_id,"town","ore","kg",1,1,0)
    nature.advance_day(source.source_id,0,now)
    class BadProvider:
        def decide(self,request):
            return HarvestChoice(quantity=10)
    sch=IndividualHarvestScheduler(store,BadProvider())
    with pytest.raises(ValueError,match="actor-visible"):
        sch.run(source.source_id,seller.organization_id,"seller",sfac.facility_id,0,now)
    assert nature.audit_source(source.source_id)["harvested_quantity"]==0


def test_30day_individual_work_harvest_food_and_cash_integrity(tmp_path):
    result=renewable_trial(output=tmp_path/"individual-agency",days=30,seed=77,
        adaptive=True,individual_households=True,
        individual_work_and_harvest=True,regeneration_per_day=1)
    assert result["money_conserved"]
    assert len(result["daily"])==30
    assert all(s["days_advanced"]==30 for s in result["sources"])
    assert all(b["reconciles"] for b in result["enterprise_cash_bridges"])
    assert sum(d["paid_orders"] for d in result["daily"])<=sum(
        d["work_completed"] for d in result["daily"])


def test_recovery_from_committed_harvest_without_actor_checkpoint(tmp_path):
    store,world,now,people,econ,system,wallet,orgs,seller,buyer,sfac,bfac,goods,market=scenario(tmp_path)
    nature=RenewableResourceEngine(store)
    source=nature.create_source(world.world_id,"town","ore","kg",5,3,1)
    nature.advance_day(source.source_id,0,now)
    nature.harvest(source.source_id,seller.organization_id,"seller",sfac.facility_id,0,2,now)
    sch=IndividualHarvestScheduler(store)
    assert sch.run(source.source_id,seller.organization_id,"seller",sfac.facility_id,0,now)==0
    assert sch.run(source.source_id,seller.organization_id,"seller",sfac.facility_id,0,now)==0
    assert nature.audit_source(source.source_id)["harvested_quantity"]==2
    with store._connect() as c:
        row=c.execute("SELECT chosen_quantity,status FROM individual_harvest_decisions").fetchone()
        assert (row["chosen_quantity"],row["status"])==(2,"harvested")

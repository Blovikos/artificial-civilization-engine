"""End-to-end organization employment, treasury payroll, and production work."""
from datetime import datetime, timezone
import pytest
from app.domain.models import ActionProposal, BodyState, CharacterState, Location, WorldState
from app.domain.production import ProductionRecipe, ResourceRequirement
from app.domain.organization import OrganizationRole, OrganizationProductionStatus
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.economy import EconomicEngine
from app.simulation.employment import EmploymentEngine, LaborError
from app.simulation.organizations import OrganizationEngine
from app.simulation.engine import SimulationEngine


def enterprise(tmp_path, funded=1000):
    store = SQLiteStore(tmp_path / "enterprise.sqlite3")
    store.initialize()
    now = datetime(2032, 1, 1, tzinfo=timezone.utc)
    world = WorldState(world_id="enterprise", name="Enterprise", simulation_time=now,
        locations={"mill": Location(location_id="mill", name="Mill")})
    manager = CharacterState(world_id=world.world_id, character_id="manager", name="Manager",
        body=BodyState(location_id="mill"))
    worker = CharacterState(world_id=world.world_id, character_id="worker", name="Worker",
        body=BodyState(location_id="mill"), skills={"milling": 0.8})
    outsider = CharacterState(world_id=world.world_id, character_id="outsider", name="Outsider",
        body=BodyState(location_id="mill"))
    store.save_world(world)
    for person in (manager,worker,outsider):
        store.save_character(person)
    economy = EconomicEngine(store)
    worker_wallet = economy.create_wallet(world.world_id, worker.character_id, "RUB")
    economy.create_wallet(world.world_id, outsider.character_id, "RUB")
    orgs = OrganizationEngine(store)
    org = orgs.create_organization(world.world_id, manager.character_id, "Mill Ltd", "RUB", occurred_at=now)
    orgs.add_member(org.organization_id, manager.character_id, worker.character_id, OrganizationRole.WORKER, now)
    facility = orgs.register_facility(org.organization_id, manager.character_id, "mill", "Mill", "mill", occurred_at=now)
    orgs.issue_resource(org.organization_id,manager.character_id,facility.facility_id,"grain","Grain",10,"kg","Scenario",now)
    system = economy.create_system_account(world.world_id,"seed","RUB")
    if funded:
        economy._transfer(world.world_id,system.account_id,org.treasury_account_id,funded,"seed-enterprise","system_funding",now)
    employment = EmploymentEngine(store,economy)
    job = employment.post_job(world,manager.character_id,org.treasury_account_id,"Miller",3600,"RUB",
        required_skills={"milling":0.5},employer_organization_id=org.organization_id,
        workplace_location_id="mill")
    application = employment.apply(world.world_id,worker.character_id,job.job_id,now)
    contract = employment.decide_application(application.application_id,manager.character_id,True,now)
    recipe = ProductionRecipe(recipe_id="flour",name="Flour",inputs=[ResourceRequirement(resource_type="grain",quantity=10,unit="kg")],
        output_resource_type="flour",output_name="Flour",output_quantity=8,output_unit="kg",duration_seconds=100,
        required_facility_type="mill")
    order = orgs.start_production(org.organization_id,manager.character_id,facility.facility_id,recipe,
        required_labor_seconds=100,idempotency_key="order",occurred_at=now)
    return store,world,manager,worker,outsider,economy,orgs,org,employment,contract,order,worker_wallet


def work(store,world,manager,worker,contract,order):
    engine=SimulationEngine(store,employment_engine=EmploymentEngine(store,EconomicEngine(store)))
    proposal=ActionProposal(world_id=world.world_id,actor_character_id=worker.character_id,action_type="work",
        parameters={"contract_id":contract.contract_id,"duration_seconds":100,
                    "production_order_id":order.order_id},proposed_at=world.simulation_time)
    return engine.step(world,worker,proposal=proposal,world_characters=[manager,worker])


def test_organization_work_pays_from_treasury_and_completes_production(tmp_path):
    store,world,manager,worker,_,economy,orgs,org,employment,contract,order,wallet=enterprise(tmp_path)
    result=work(store,world,manager,worker,contract,order)
    assert result.result.accepted
    assert economy.get_account(org.treasury_account_id).balance_minor==900
    assert economy.get_account(wallet.account_id).balance_minor==100
    assert employment.get_contract(contract.contract_id).accrued_work_seconds==100
    assert orgs.get_order(order.order_id).status==OrganizationProductionStatus.COMPLETED
    assert sorted((s.resource_type,s.quantity) for s in orgs.list_resources(org.organization_id))==[("flour",8)]
    assert world.simulation_time>datetime(2032,1,1,tzinfo=timezone.utc)
    assert worker.body.energy<1
    with pytest.raises(Exception):
        work(store,world,manager,worker,contract,order)
    assert economy.get_account(wallet.account_id).balance_minor==100


def test_insufficient_treasury_rolls_back_work_time_and_production(tmp_path):
    store,world,manager,worker,_,economy,orgs,org,employment,contract,order,wallet=enterprise(tmp_path,funded=0)
    now=world.simulation_time
    original=world.simulation_time
    with pytest.raises(ValueError,match="insufficient funds"):
        employment.record_work(contract.contract_id,worker.character_id,100,now,"unfunded")
    assert world.simulation_time==original
    assert employment.get_contract(contract.contract_id).accrued_work_seconds==0
    assert orgs.get_order(order.order_id).completed_labor_seconds==0
    assert economy.get_account(wallet.account_id).balance_minor==0


def test_manager_authority_is_required_for_organization_postings(tmp_path):
    store,world,manager,worker,outsider,economy,orgs,org,employment,contract,order,wallet=enterprise(tmp_path)
    with pytest.raises(LaborError,match="manager"):
        employment.post_job(world,outsider.character_id,org.treasury_account_id,"Unauthorized",100,"RUB",
            employer_organization_id=org.organization_id,workplace_location_id="mill")


def test_unrelated_production_order_rolls_back_payroll(tmp_path):
    store,world,manager,worker,_,economy,orgs,org,employment,contract,order,wallet=enterprise(tmp_path)
    with pytest.raises(ValueError,match="Production order"):
        engine=SimulationEngine(store,employment_engine=employment)
        proposal=ActionProposal(world_id=world.world_id,actor_character_id=worker.character_id,
            action_type="work",parameters={"contract_id":contract.contract_id,"duration_seconds":100,
                "production_order_id":"missing"},proposed_at=world.simulation_time)
        engine.step(world,worker,proposal=proposal,world_characters=[manager,worker])
    assert economy.get_account(wallet.account_id).balance_minor==0
    assert employment.get_contract(contract.contract_id).accrued_work_seconds==0

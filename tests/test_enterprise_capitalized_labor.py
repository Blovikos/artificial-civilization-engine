"""Cost attribution into produced stock and conservative profit bridge."""
from app.domain.production import ProductionRecipe, ResourceRequirement
from app.domain.models import ActionProposal
from app.simulation.engine import SimulationEngine
from app.simulation.economy import EconomicEngine
from app.simulation.enterprise import EnterpriseEngine
from app.simulation.employment import EmploymentEngine
from app.simulation.enterprise_profitability import production_cost_closures, enterprise_operating_contribution
from test_organization_employment import enterprise, work
from test_enterprise_operations import scenario


def test_paid_work_on_seeded_unknown_inputs_is_not_called_zero_cost(tmp_path):
    store,world,manager,worker,_,econ,orgs,org,employment,contract,order,wallet=enterprise(tmp_path)
    assert work(store,world,manager,worker,contract,order).result.accepted
    close=production_cost_closures(store,org.organization_id)[0]
    assert close.material_cost_minor is None
    assert close.direct_labor_cost_minor==100
    assert close.total_cost_minor is None
    flour=orgs.list_resources(org.organization_id)[0]
    assert flour.inventory_cost_minor is None


def test_paid_procurement_plus_paid_labor_is_valued_and_sold_exactly(tmp_path):
    store,world,now,people,econ,system,wallet,orgs,seller,buyer,sfac,bfac,grain,market=scenario(tmp_path)
    sale=market.post_offer(seller.organization_id,"seller",grain.stack_id,10,7,now)
    market.purchase(sale.offer_id,"buyer",10,now,"input",buyer.organization_id,bfac.facility_id)
    # Real worker contract at buyer's firm, no artificial wage credits.
    from app.simulation.employment import EmploymentEngine
    from app.domain.models import ActionProposal
    from app.simulation.engine import SimulationEngine
    employment=EmploymentEngine(store,econ)
    job=employment.post_job(world,"buyer",buyer.treasury_account_id,"Miller",3600,"RUB",
        employer_organization_id=buyer.organization_id,workplace_location_id="town")
    application=employment.apply(world.world_id,"customer",job.job_id,now)
    contract=employment.decide_application(application.application_id,"buyer",True,now)
    # Company hiring now atomically enrolls the worker; no manual duplicate.
    assert any(m.character_id=="customer" for m in orgs.list_members(buyer.organization_id))
    recipe=ProductionRecipe(recipe_id="f",name="Flour",
        inputs=[ResourceRequirement(resource_type="grain",quantity=10,unit="kg")],
        output_resource_type="flour",output_name="Flour",output_quantity=4,
        output_unit="units",duration_seconds=100,required_facility_type="mill")
    order=orgs.start_production(buyer.organization_id,"buyer",bfac.facility_id,recipe,
        required_labor_seconds=100,idempotency_key="real-produce",occurred_at=now)
    customer=store.load_character("customer")
    manager=store.load_character("buyer")
    step=SimulationEngine(store,employment_engine=employment)
    proposal=ActionProposal(world_id=world.world_id,actor_character_id="customer",action_type="work",
        parameters={"contract_id":contract.contract_id,"duration_seconds":100,
                    "production_order_id":order.order_id},proposed_at=world.simulation_time)
    assert step.step(world,customer,proposal=proposal,world_characters=[manager,customer]).result.accepted
    close=production_cost_closures(store,buyer.organization_id)[0]
    assert (close.material_cost_minor,close.direct_labor_cost_minor,close.total_cost_minor)==(70,100,170)
    produced=next(s for s in orgs.list_resources(buyer.organization_id) if s.resource_type=="flour")
    assert produced.inventory_cost_minor==170
    listing=market.post_offer(buyer.organization_id,"buyer",produced.stack_id,4,60,world.simulation_time)
    intruder_wallet=econ.create_wallet(world.world_id,"intruder","RUB")
    econ.fund_wallet(system.account_id,intruder_wallet.account_id,500,"fund-intruder",now)
    a=market.purchase(listing.offer_id,"customer",1,world.simulation_time,"sell-one")
    b=market.purchase(listing.offer_id,"intruder",3,world.simulation_time,"sell-three")
    assert a.seller_inventory_cost_minor+b.seller_inventory_cost_minor==170
    report=enterprise_operating_contribution(store,buyer.organization_id)
    assert report.known_cost_of_goods_sold_minor==170
    assert report.limited_operating_contribution_minor==240-170
    assert report.accounting_net_profit_minor is None
    assert enterprise_operating_contribution(store,buyer.organization_id)==report


def test_manual_labor_production_has_unknown_direct_labor_cost(tmp_path):
    store,world,now,people,econ,system,wallet,orgs,seller,buyer,sfac,bfac,grain,market=scenario(tmp_path)
    offer=market.post_offer(seller.organization_id,"seller",grain.stack_id,5,11,now)
    market.purchase(offer.offer_id,"buyer",5,now,"buy",buyer.organization_id,bfac.facility_id)
    recipe=ProductionRecipe(recipe_id="f",name="Flour",
        inputs=[ResourceRequirement(resource_type="grain",quantity=5,unit="kg")],
        output_resource_type="flour",output_name="Flour",output_quantity=2,
        output_unit="units",duration_seconds=60,required_facility_type="mill")
    order=orgs.start_production(buyer.organization_id,"buyer",bfac.facility_id,recipe,
        required_labor_seconds=60,idempotency_key="manual",occurred_at=now)
    orgs.contribute_labor(order.order_id,"buyer",60,now,"manual-work")
    close=production_cost_closures(store,buyer.organization_id)[0]
    assert close.material_cost_minor==55
    assert close.direct_labor_cost_minor is None
    assert close.total_cost_minor is None
    assert orgs.list_resources(buyer.organization_id)[0].inventory_cost_minor is None


def test_seeded_sales_dont_create_fictitious_profit(tmp_path):
    store,world,now,people,econ,system,wallet,orgs,seller,buyer,sfac,bfac,grain,market=scenario(tmp_path)
    listing=market.post_offer(seller.organization_id,"seller",grain.stack_id,2,100,now)
    market.purchase(listing.offer_id,"customer",2,now,"uncosted")
    result=enterprise_operating_contribution(store,seller.organization_id)
    assert result.limited_operating_contribution_minor is None
    assert "unknown_inventory_cost" in result.exclusions

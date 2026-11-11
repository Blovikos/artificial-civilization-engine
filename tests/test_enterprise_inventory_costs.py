"""Conservative historical inventory valuation: known costs only, no fictional profit."""
from datetime import timedelta

from app.domain.organization import OrganizationResourceStack
from app.domain.production import ProductionRecipe, ResourceRequirement
from app.simulation.enterprise import EnterpriseEngine
from test_enterprise_operations import scenario


def test_unknown_seed_cost_is_not_interpreted_as_zero(tmp_path):
    store,world,now,people,econ,system,wallet,orgs,seller,buyer,sfac,bfac,goods,market=scenario(tmp_path)
    assert orgs.list_resources(seller.organization_id)[0].inventory_cost_minor is None
    offer=market.post_offer(seller.organization_id,"seller",goods.stack_id,4,100,now)
    first=market.purchase(offer.offer_id,"customer",2,now,"retail-seed")
    assert first.seller_inventory_cost_minor is None
    report=market.inventory_cost_report(seller.organization_id)
    assert report.total_sale_revenue_minor==200
    assert report.uncosted_sale_count==1
    assert report.complete_inventory_cost_coverage is False
    assert report.known_gross_margin_minor==0
    assert market.purchase(offer.offer_id,"customer",2,now,"retail-seed").purchase_id==first.purchase_id


def test_paid_procurement_resale_conserves_integer_cost(tmp_path):
    store,world,now,people,econ,system,wallet,orgs,seller,buyer,sfac,bfac,goods,market=scenario(tmp_path)
    offer=market.post_offer(seller.organization_id,"seller",goods.stack_id,7,11,now)
    bought=market.purchase(offer.offer_id,"buyer",7,now,"procure",buyer.organization_id,bfac.facility_id)
    stock=orgs.list_resources(buyer.organization_id)[0]
    assert stock.inventory_cost_minor==77
    resale=market.post_offer(buyer.organization_id,"buyer",stock.stack_id,7,20,now)
    a=market.purchase(resale.offer_id,"customer",3,now,"resale-a")
    b=market.purchase(resale.offer_id,"customer",4,now,"resale-b")
    assert (a.seller_inventory_cost_minor,b.seller_inventory_cost_minor)==(33,44)
    assert orgs.list_resources(buyer.organization_id)==[]
    report=market.inventory_cost_report(buyer.organization_id)
    assert report.complete_inventory_cost_coverage is True
    assert report.known_inventory_cost_minor==77
    assert report.total_sale_revenue_minor==140
    assert report.known_gross_margin_minor==63
    assert market.cash_flow(buyer.organization_id).net_flow_minor==5000-77+140
    assert market.purchase(resale.offer_id,"customer",3,now,"resale-a").purchase_id==a.purchase_id
    assert market.inventory_cost_report(buyer.organization_id)==report


def test_paid_production_inputs_carry_cost_but_not_implicit_wages(tmp_path):
    store,world,now,people,econ,system,wallet,orgs,seller,buyer,sfac,bfac,goods,market=scenario(tmp_path)
    offered=market.post_offer(seller.organization_id,"seller",goods.stack_id,10,9,now)
    market.purchase(offered.offer_id,"buyer",10,now,"production-input",buyer.organization_id,bfac.facility_id)
    recipe=ProductionRecipe(recipe_id="flour",name="Flour",
        inputs=[ResourceRequirement(resource_type="grain",quantity=6,unit="kg")],
        output_resource_type="flour",output_name="Flour",output_quantity=3,
        output_unit="kg",duration_seconds=60,required_facility_type="mill")
    order=orgs.start_production(buyer.organization_id,"buyer",bfac.facility_id,recipe,
        required_labor_seconds=60,idempotency_key="costed-order",occurred_at=now)
    finished,credit=orgs.contribute_labor(order.order_id,"buyer",60,now,"costed-labor")
    stock={s.resource_type:s for s in orgs.list_resources(buyer.organization_id)}
    assert stock["grain"].quantity==4
    assert stock["grain"].inventory_cost_minor==36
    # Materials are known (54) but manual labor was not wage-attributed.\n    # Full valuation must stay unknown; never silently treat labor as free.\n    assert stock["flour"].inventory_cost_minor is None\n    from app.simulation.enterprise_profitability import production_cost_closures\n    closed=production_cost_closures(store,buyer.organization_id)[0]\n    assert closed.material_cost_minor==54\n    assert closed.direct_labor_cost_minor is None
    assert market.inventory_cost_report(buyer.organization_id).total_sale_revenue_minor==0

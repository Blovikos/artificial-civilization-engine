"""Enterprise market, liquidity and provider isolation regression tests."""
from datetime import datetime, timezone

import pytest

from app.domain.enterprise import EnterpriseDecision, EnterpriseOfferStatus
from app.domain.models import BodyState, CharacterState, Location, WorldState
from app.domain.organization import OrganizationStatus
from app.domain.production import ProductionRecipe, ResourceRequirement
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.economy import EconomicEngine
from app.simulation.enterprise import EnterpriseEngine, EnterpriseError
from app.simulation.organizations import OrganizationEngine, OrganizationError


def scenario(tmp_path):
    store=SQLiteStore(tmp_path/"enterprise-operations.sqlite3")
    store.initialize()
    now=datetime(2033,1,3,9,tzinfo=timezone.utc)
    world=WorldState(world_id="market-world",name="Market",simulation_time=now,
        locations={"town":Location(location_id="town",name="Town"),
                   "elsewhere":Location(location_id="elsewhere",name="Elsewhere")})
    characters=[]
    for cid in ("seller","buyer","customer","intruder"):
        person=CharacterState(world_id=world.world_id,character_id=cid,name=cid.title(),
            body=BodyState(location_id="town"))
        store.save_character(person)
        characters.append(person)
    store.save_world(world)
    economy=EconomicEngine(store)
    system=economy.create_system_account(world.world_id,"trade-seed","RUB")
    personal_wallet=economy.create_wallet(world.world_id,"customer","RUB")
    economy.fund_wallet(system.account_id,personal_wallet.account_id,2500,"fund-customer",now)
    orgs=OrganizationEngine(store)
    seller=orgs.create_organization(world.world_id,"seller","Seller Co","RUB",occurred_at=now)
    buyer=orgs.create_organization(world.world_id,"buyer","Buyer Co","RUB",occurred_at=now)
    seller_facility=orgs.register_facility(seller.organization_id,"seller","town","Seller Mill","mill",occurred_at=now)
    buyer_facility=orgs.register_facility(buyer.organization_id,"buyer","town","Buyer Mill","mill",occurred_at=now)
    goods=orgs.issue_resource(seller.organization_id,"seller",seller_facility.facility_id,
        "grain","Grain",20,"kg","scenario",now)
    economy._transfer(world.world_id,system.account_id,buyer.treasury_account_id,5000,
        "seed-buyer","system_funding",now)
    market=EnterpriseEngine(store)
    return (store,world,now,characters,economy,system,personal_wallet,orgs,
            seller,buyer,seller_facility,buyer_facility,goods,market)


def test_org_procurement_partial_sales_and_balanced_ledger(tmp_path):
    (store,world,now,characters,econ,system,wallet,orgs,seller,buyer,sfac,bfac,goods,market)=scenario(tmp_path)
    offer=market.post_offer(seller.organization_id,"seller",goods.stack_id,12,100,now)
    assert market.list_offers(world.world_id,"town")[0].offer_id==offer.offer_id
    one=market.purchase(offer.offer_id,"buyer",5,now,"buy-1",buyer.organization_id,bfac.facility_id)
    assert one.amount_minor==500
    assert market.purchase(offer.offer_id,"buyer",5,now,"buy-1",buyer.organization_id,bfac.facility_id).purchase_id==one.purchase_id
    assert market.get_offer(offer.offer_id).remaining_quantity==7
    assert econ.get_account(seller.treasury_account_id).balance_minor==500
    assert econ.get_account(buyer.treasury_account_id).balance_minor==4500
    assert sum(x.amount_minor for x in econ.list_ledger(seller.treasury_account_id))==500
    assert [(s.resource_type,s.quantity) for s in orgs.list_resources(buyer.organization_id)]==[("grain",5)]
    last=market.purchase(offer.offer_id,"buyer",7,now,"buy-2",buyer.organization_id,bfac.facility_id)
    assert last.amount_minor==700
    assert market.get_offer(offer.offer_id).status==EnterpriseOfferStatus.SOLD
    assert orgs.list_resources(seller.organization_id)[0].quantity==8
    flow=market.cash_flow(buyer.organization_id)
    assert flow.procurement_minor==1200
    assert flow.net_flow_minor==3800
    assert flow.treasury_balance_minor==3800
    assert market.cash_flow(seller.organization_id).sales_minor==1200


def test_customer_sale_creates_carried_inventory_and_uses_wallet(tmp_path):
    store,world,now,chars,econ,system,wallet,orgs,seller,buyer,sfac,bfac,goods,market=scenario(tmp_path)
    offer=market.post_offer(seller.organization_id,"seller",goods.stack_id,3,75,now)
    purchase=market.purchase(offer.offer_id,"customer",2,now,"retail-1")
    with store._connect() as c:
        row=c.execute("SELECT stack_json FROM resource_stacks WHERE stack_id=?", (purchase.received_stack_id,)).fetchone()
    assert row is not None
    assert econ.get_account(wallet.account_id).balance_minor==2350
    assert econ.get_account(seller.treasury_account_id).balance_minor==150


def test_offer_reserves_inventory_against_production_and_other_offers(tmp_path):
    store,world,now,chars,econ,system,wallet,orgs,seller,buyer,sfac,bfac,goods,market=scenario(tmp_path)
    first=market.post_offer(seller.organization_id,"seller",goods.stack_id,15,10,now)
    with pytest.raises(EnterpriseError,match="unreserved"):
        market.post_offer(seller.organization_id,"seller",goods.stack_id,6,10,now)
    recipe=ProductionRecipe(recipe_id="flour",name="Flour",
        inputs=[ResourceRequirement(resource_type="grain",quantity=6,unit="kg")],
        output_resource_type="flour",output_name="Flour",output_quantity=4,output_unit="kg",
        duration_seconds=100,required_facility_type="mill")
    with pytest.raises(OrganizationError,match="Insufficient unreserved"):
        orgs.start_production(seller.organization_id,"seller",sfac.facility_id,recipe,
            idempotency_key="reserve-conflict",occurred_at=now)
    market.cancel_offer(first.offer_id,"seller",now)
    order=orgs.start_production(seller.organization_id,"seller",sfac.facility_id,recipe,
        idempotency_key="reserve-ok",occurred_at=now)
    assert order.order_id
    with pytest.raises(EnterpriseError,match="unreserved"):
        market.post_offer(seller.organization_id,"seller",goods.stack_id,15,10,now)


def test_rejected_purchases_do_not_mutate_stock_or_cash(tmp_path):
    store,world,now,chars,econ,system,wallet,orgs,seller,buyer,sfac,bfac,goods,market=scenario(tmp_path)
    offer=market.post_offer(seller.organization_id,"seller",goods.stack_id,5,100,now)
    with pytest.raises(EnterpriseError,match="exceeds"):
        market.purchase(offer.offer_id,"customer",30,now,"too-costly")
    with pytest.raises(EnterpriseError,match="same|own offer"):
        market.purchase(offer.offer_id,"seller",1,now,"self-buy",seller.organization_id,sfac.facility_id)
    chars[1].body.location_id="elsewhere"
    store.save_character(chars[1])
    with pytest.raises(EnterpriseError,match="offer location"):
        market.purchase(offer.offer_id,"buyer",2,now,"far-away",buyer.organization_id,bfac.facility_id)
    assert econ.get_account(seller.treasury_account_id).balance_minor==0
    assert orgs.list_resources(seller.organization_id)[0].quantity==20


def test_expense_idempotence_cash_flow_and_liquidity_recovery(tmp_path):
    store,world,now,chars,econ,system,wallet,orgs,seller,buyer,sfac,bfac,goods,market=scenario(tmp_path)
    expense=market.pay_expense(buyer.organization_id,"buyer",system.account_id,2000,
        "facility rent",now,"rent-1")
    again=market.pay_expense(buyer.organization_id,"buyer",system.account_id,2000,
        "facility rent",now,"rent-1")
    assert expense.transaction_id==again.transaction_id
    with pytest.raises(EnterpriseError,match="different parameters"):
        market.pay_expense(buyer.organization_id,"buyer",system.account_id,2001,
            "facility rent",now,"rent-1")
    assert market.cash_flow(buyer.organization_id).operating_cost_minor==2000
    insolvent=market.assess_liquidity(buyer.organization_id,"buyer",4000,now)
    assert insolvent.status==OrganizationStatus.INSOLVENT
    with pytest.raises(EnterpriseError,match="active"):
        market.pay_expense(buyer.organization_id,"buyer",system.account_id,1,"more",now,"more")
    offer=market.post_offer(buyer.organization_id,"buyer",
        orgs.issue_resource(buyer.organization_id,"buyer",bfac.facility_id,
            "flour","Flour",5,"kg","scenario",now).stack_id,5,300,now)
    market.purchase(offer.offer_id,"customer",4,now,"revenue")
    recovered=market.assess_liquidity(buyer.organization_id,"buyer",4000,now)
    assert recovered.status==OrganizationStatus.ACTIVE


def test_provider_request_excludes_private_character_cognition(tmp_path):
    store,world,now,chars,econ,system,wallet,orgs,seller,buyer,sfac,bfac,goods,market=scenario(tmp_path)
    class Provider:
        request=None
        def decide(self,request):
            self.request=request
            return EnterpriseDecision(action="list",stack_id=goods.stack_id,quantity=2,unit_price_minor=80)
    provider=Provider()
    listed=market.decide(seller.organization_id,"seller","town",now,provider,"decision-1")
    assert listed.quantity==2
    assert "recent_memories" not in provider.request.model_dump()
    assert "relationships" not in provider.request.model_dump()
    with pytest.raises(ValueError):
        market.decide(seller.organization_id,"intruder","town",now,provider,"unauthorized")


def test_enterprise_offer_idempotency_and_failed_buyer_funding(tmp_path):
    store,world,now,chars,econ,system,wallet,orgs,seller,buyer,sfac,bfac,goods,market=scenario(tmp_path)
    offer=market.post_offer(seller.organization_id,"seller",goods.stack_id,8,1000,now,"offer-key")
    again=market.post_offer(seller.organization_id,"seller",goods.stack_id,8,1000,now,"offer-key")
    assert again.offer_id==offer.offer_id
    with pytest.raises(EnterpriseError,match="different details"):
        market.post_offer(seller.organization_id,"seller",goods.stack_id,7,1000,now,"offer-key")
    before=econ.get_account(buyer.treasury_account_id).balance_minor
    with pytest.raises(EnterpriseError,match="Insufficient"):
        market.purchase(offer.offer_id,"buyer",8,now,"unfunded",buyer.organization_id,bfac.facility_id)
    assert econ.get_account(buyer.treasury_account_id).balance_minor==before
    assert market.get_offer(offer.offer_id).remaining_quantity==8
    assert orgs.list_resources(seller.organization_id)[0].quantity==20


def test_autonomous_scheduler_persists_cooldown_and_enforces_authority(tmp_path):
    from app.simulation.enterprise_scheduler import AutonomousEnterpriseScheduler
    store,world,now,chars,econ,system,wallet,orgs,seller,buyer,sfac,bfac,goods,market=scenario(tmp_path)
    class Provider:
        requests=[]
        def decide(self,request):
            self.requests.append(request)
            if request.organization_id==seller.organization_id:
                return EnterpriseDecision(action="list",stack_id=goods.stack_id,
                    quantity=3,unit_price_minor=25)
            return EnterpriseDecision(action="no_action")
    provider=Provider()
    scheduler=AutonomousEnterpriseScheduler(store,market,provider,check_interval_seconds=600)
    one=scheduler.run_cycle(world,chars)
    assert len(one)==2
    assert len(market.list_offers(world.world_id))==1
    assert all(result.status in {"executed","no_action"} for result in one)
    assert scheduler.run_cycle(world,chars)==[]
    restarted=AutonomousEnterpriseScheduler(store,market,provider,check_interval_seconds=600)
    assert restarted.run_cycle(world,chars)==[]
    assert market.cash_flow(seller.organization_id).sales_minor==0

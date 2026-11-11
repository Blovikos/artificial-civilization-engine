"""Reserved-stock visibility, authorized offer lifecycle, paid owned-food biology."""
from datetime import timedelta

import pytest

from app.domain.enterprise import EnterpriseDecision, EnterpriseOfferStatus
from app.simulation.enterprise import EnterpriseError
from app.simulation.enterprise_intentions import summarize_local_opportunities
from app.simulation.household_market import HouseholdDemandMarket
from app.simulation.enterprise_strategy import RuleBasedEnterpriseProvider, StrategyPolicy
from test_enterprise_operations import scenario


class Choose:
    def __init__(self, decision):
        self.decision=decision
        self.request=None

    def decide(self, request):
        self.request=request
        return self.decision


def test_reserved_inventory_and_own_offers_visible_without_private_data(tmp_path):
    (store,world,now,people,economy,system,wallet,orgs,
     seller,buyer,sfac,bfac,goods,market)=scenario(tmp_path)
    first=market.post_offer(seller.organization_id,"seller",goods.stack_id,12,65,now)
    choose=Choose(EnterpriseDecision(action="no_action"))
    assert market.decide(seller.organization_id,"seller","town",now,choose,
                         "reserved-view") is None
    stock=choose.request.resources[0]
    assert stock["quantity"]==20
    assert stock["reserved_quantity"]==12
    assert stock["available_quantity"]==8
    assert choose.request.owned_active_offers==[{
        "offer_id":first.offer_id,"stack_id":goods.stack_id,
        "resource_type":"grain","remaining_quantity":12,"unit_price_minor":65}]
    suggestions=summarize_local_opportunities(choose.request)
    listing=next(x for x in suggestions["possible_actions"] if x["action"]=="list")
    assert listing["maximum_unreserved_quantity"]==8
    policy=RuleBasedEnterpriseProvider({seller.organization_id:StrategyPolicy(
        target_resources={"grain":0},sale_prices_minor={"grain":65},
        max_offer_quantity=100)})
    determined=policy.decide(choose.request)
    assert determined.action=="list"
    assert determined.quantity==8
    assert "buyer_character_id" not in str(choose.request.model_dump())
    assert "customer" not in str(choose.request.model_dump())
    # Engine retains authoritative checks irrespective of bounded provider cues.
    with pytest.raises(EnterpriseError) as exc:
        market.post_offer(seller.organization_id,"seller",goods.stack_id,9,70,now)
    assert exc.value.code=="stock_reserved"


def test_cancel_and_reprice_are_authorized_real_offer_transactions(tmp_path):
    (store,world,now,people,economy,system,wallet,orgs,
     seller,buyer,sfac,bfac,goods,market)=scenario(tmp_path)
    offer=market.post_offer(seller.organization_id,"seller",goods.stack_id,18,90,now)
    observed=Choose(EnterpriseDecision(action="reprice",offer_id=offer.offer_id,
                                      unit_price_minor=75))
    result=market.decide(seller.organization_id,"seller","town",now,observed,"repricing")
    assert result.unit_price_minor==75
    assert result.remaining_quantity==18
    assert market.get_offer(offer.offer_id).unit_price_minor==75
    assert observed.request.resources[0]["available_quantity"]==2
    with pytest.raises(EnterpriseError) as error:
        market.decide(buyer.organization_id,"buyer","town",now,
                      Choose(EnterpriseDecision(action="cancel",offer_id=offer.offer_id)),
                      "intruder-cancel")
    assert error.value.code=="offer_not_owned"
    result=market.decide(seller.organization_id,"seller","town",now,
                         Choose(EnterpriseDecision(action="cancel",offer_id=offer.offer_id)),
                         "cancel-own")
    assert result.status==EnterpriseOfferStatus.CANCELLED
    assert market.get_offer(offer.offer_id).status==EnterpriseOfferStatus.CANCELLED
    choose=Choose(EnterpriseDecision(action="no_action"))
    market.decide(seller.organization_id,"seller","town",now,choose,"released-stock")
    assert choose.request.resources[0]["available_quantity"]==20
    with pytest.raises(EnterpriseError) as error:
        market.reprice_offer(offer.offer_id,"seller",80,now)
    assert error.value.code=="offer_inactive"
    events=store.list_events(world.world_id)
    types=[e.event_type.value for e in events]
    assert "enterprise.offer_repriced" in types
    assert "enterprise.offer_cancelled" in types


def test_food_consumption_changes_only_paying_owner_body_and_stock(tmp_path):
    (store,world,now,people,economy,system,wallet,orgs,
     seller,buyer,sfac,bfac,goods,market)=scenario(tmp_path)
    flour=orgs.issue_resource(seller.organization_id,"seller",sfac.facility_id,
                             "flour","Flour",3,"units","test flour",now)
    listing=market.post_offer(seller.organization_id,"seller",flour.stack_id,3,75,now)
    purchase=market.purchase(listing.offer_id,"customer",2,now,"real-customer-food")
    assert purchase.amount_minor==150
    food=HouseholdDemandMarket(store)
    owner=store.load_character("customer")
    owner.body.hunger=0.8
    store.save_character(owner)
    assert food.consume_owned_flour(world.world_id,"customer",0,now)
    assert not food.consume_owned_flour(world.world_id,"customer",0,now)
    assert food.consumed_by_type(world.world_id)=={"flour:units":1}
    assert store.load_character("customer").body.hunger==pytest.approx(0.25)
    assert store.load_character("intruder").body.hunger==0
    with store._connect() as c:
        remaining=c.execute("""SELECT quantity FROM resource_stacks WHERE stack_id=?""",
                            (purchase.received_stack_id,)).fetchone()["quantity"]
    assert remaining==1
    # A second day's consumption cannot happen without genuine hunger.
    assert not food.consume_owned_flour(world.world_id,"customer",1,now+timedelta(days=1))
    owner=store.load_character("customer")
    owner.body.hunger=0.8
    store.save_character(owner)
    assert food.consume_owned_flour(world.world_id,"customer",1,now+timedelta(days=1))
    assert food.consumed_by_type(world.world_id)=={"flour:units":2}
    with store._connect() as c:
        assert c.execute("""SELECT 1 FROM resource_stacks WHERE stack_id=?""",
                         (purchase.received_stack_id,)).fetchone() is None
    assert not food.consume_owned_flour(world.world_id,"intruder",2,now+timedelta(days=2))


def test_daily_hunger_update_is_transactional_and_restart_idempotent(tmp_path):
    (store,world,now,people,economy,system,wallet,orgs,
     seller,buyer,sfac,bfac,goods,market)=scenario(tmp_path)
    households=HouseholdDemandMarket(store)
    households.post_notice(world_id=world.world_id,buyer_id="customer",
                           location_id="town",resource_type="flour",
                           max_price_minor=100)
    assert households.advance_buyer_needs(world.world_id,0,now)==1
    hunger=store.load_character("customer").body.hunger
    assert hunger==pytest.approx(0.72)
    reopened=HouseholdDemandMarket(store)
    assert reopened.advance_buyer_needs(world.world_id,0,now)==0
    assert store.load_character("customer").body.hunger==hunger
    assert reopened.advance_buyer_needs(world.world_id,1,now+timedelta(days=1))==1
    assert store.load_character("customer").body.hunger==1.0


def test_free_or_provisioned_flour_does_not_count_as_paid_food(tmp_path):
    from app.domain.inventory import ResourceStack
    from app.simulation.household_market import HouseholdDemandMarket
    (store,world,now,people,economy,system,wallet,orgs,
     seller,buyer,sfac,bfac,goods,market)=scenario(tmp_path)
    free=ResourceStack(world_id=world.world_id,location_id="town",
        resource_type="flour",name="Free flour",quantity=2,unit="units",
        owner_character_id="customer",is_carried=True,created_at=now,updated_at=now)
    with store._connect() as c:
        c.execute("""INSERT INTO resource_stacks(
            stack_id,world_id,location_id,owner_character_id,is_carried,
            resource_type,quantity,stack_json) VALUES(?,?,?,?,?,?,?,?)""",
            (free.stack_id,world.world_id,"town","customer",1,"flour",2,free.model_dump_json()))
    consumer=store.load_character("customer")
    consumer.body.hunger=0.8
    store.save_character(consumer)
    food=HouseholdDemandMarket(store)
    assert food.consume_owned_flour(world.world_id,"customer",0,now) is False
    assert food.consumed_by_type(world.world_id)=={}
    assert store.load_character("customer").body.hunger==pytest.approx(0.8)
    with store._connect() as c:
        assert c.execute("SELECT quantity FROM resource_stacks WHERE stack_id=?",
            (free.stack_id,)).fetchone()["quantity"]==2
    priced=orgs.issue_resource(seller.organization_id,"seller",sfac.facility_id,
        "flour","Flour",1,"units","for actual sale",now)
    offer=market.post_offer(seller.organization_id,"seller",priced.stack_id,1,90,now)
    paid=market.purchase(offer.offer_id,"customer",1,now,"paid-flour")
    assert food.consume_owned_flour(world.world_id,"customer",0,now) is True
    assert food.consumed_by_type(world.world_id)=={"flour:units":1}
    with store._connect() as c:
        assert c.execute("SELECT quantity FROM resource_stacks WHERE stack_id=?",
            (free.stack_id,)).fetchone()["quantity"]==2
        assert c.execute("SELECT 1 FROM resource_stacks WHERE stack_id=?",
            (paid.received_stack_id,)).fetchone() is None

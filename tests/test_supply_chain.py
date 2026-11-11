"""Supply-chain links production shortages, local markets and virtual-time shipments."""
from datetime import timedelta
import pytest

from app.domain.production import ProductionRecipe, ResourceRequirement
from app.domain.supply_chain import ShipmentStatus
from app.simulation.supply_chain import SupplyChainEngine, SupplyChainError
from app.simulation.organizations import OrganizationError
from app.simulation.enterprise import EnterpriseError
from test_enterprise_operations import scenario


def recipe():
    return ProductionRecipe(recipe_id="flour",name="Mill grain",
        inputs=[ResourceRequirement(resource_type="grain",quantity=10,unit="kg")],
        output_resource_type="flour",output_name="Flour",
        output_quantity=8,output_unit="kg",duration_seconds=100,required_facility_type="mill")


def prepare_route(store,world,manager):
    world.locations["town"].properties["exits"]=["elsewhere"]
    world.locations["elsewhere"].properties["exits"]=["town"]
    world.properties["shipment_seconds_per_edge"]=600
    manager.known_exits={"town":["elsewhere"],"elsewhere":["town"]}
    manager.known_location_ids=["town","elsewhere"]
    store.save_world(world)
    store.save_character(manager)


def test_demand_planning_procurement_and_production_reservations(tmp_path):
    store,world,now,people,econ,system,wallet,orgs,seller,buyer,sfac,bfac,goods,market=scenario(tmp_path)
    chain=SupplyChainEngine(store,market)
    plan=chain.plan_inputs(buyer.organization_id,"buyer",bfac.facility_id,recipe(),2)
    assert plan.shortages[0].shortage_quantity==20
    assert not plan.can_start_now
    offer=market.post_offer(seller.organization_id,"seller",goods.stack_id,20,100,now)
    purchases=chain.procure_local(buyer.organization_id,"buyer",bfac.facility_id,recipe(),2,now,"plan-one")
    assert sum(p.quantity for p in purchases)==20
    after=chain.plan_inputs(buyer.organization_id,"buyer",bfac.facility_id,recipe(),2)
    assert after.shortages[0].shortage_quantity==0
    assert after.can_start_now
    order=orgs.start_production(buyer.organization_id,"buyer",bfac.facility_id,recipe(),
        idempotency_key="flour-start",occurred_at=now)
    assert order.order_id
    with pytest.raises(EnterpriseError,match="unreserved"):
        market.post_offer(buyer.organization_id,"buyer",
            purchases[0].received_stack_id,15,100,now)
    assert chain.procure_local(buyer.organization_id,"buyer",bfac.facility_id,recipe(),2,now,"plan-two")==[]
    assert market.get_offer(offer.offer_id).remaining_quantity==0


def test_dispatch_arrival_idempotence_and_cargo_conservation(tmp_path):
    store,world,now,people,econ,system,wallet,orgs,seller,buyer,sfac,bfac,goods,market=scenario(tmp_path)
    prepare_route(store,world,people[0])
    destination=orgs.register_facility(seller.organization_id,"seller","elsewhere",
        "Remote Storage","warehouse",occurred_at=now)
    chain=SupplyChainEngine(store,market)
    shipment=chain.dispatch(seller.organization_id,"seller",sfac.facility_id,
        destination.facility_id,goods.stack_id,8,["town","elsewhere"],now,"cargo-1")
    assert chain.dispatch(seller.organization_id,"seller",sfac.facility_id,
        destination.facility_id,goods.stack_id,8,["town","elsewhere"],now,"cargo-1").shipment_id==shipment.shipment_id
    assert orgs.list_resources(seller.organization_id,"town")[0].quantity==12
    assert orgs.list_resources(seller.organization_id,"elsewhere")==[]
    assert chain.advance_world(world.world_id,now)==[]
    world.simulation_time=now+timedelta(seconds=600)
    store.save_world(world)
    deliveries=chain.advance_world(world.world_id,world.simulation_time)
    assert len(deliveries)==1
    assert deliveries[0].status==ShipmentStatus.DELIVERED
    assert chain.advance_world(world.world_id,world.simulation_time)==[]
    assert orgs.list_resources(seller.organization_id,"elsewhere")[0].quantity==8
    assert sum(s.quantity for s in orgs.list_resources(seller.organization_id))==20
    with pytest.raises(SupplyChainError,match="different parameters"):
        chain.dispatch(seller.organization_id,"seller",sfac.facility_id,
            destination.facility_id,goods.stack_id,9,["town","elsewhere"],now,"cargo-1")


def test_shipments_respect_personal_knowledge_and_live_world_edges(tmp_path):
    store,world,now,people,econ,system,wallet,orgs,seller,buyer,sfac,bfac,goods,market=scenario(tmp_path)
    world.locations["town"].properties["exits"]=["elsewhere"]
    store.save_world(world)
    destination=orgs.register_facility(seller.organization_id,"seller","elsewhere","Remote","mill",occurred_at=now)
    chain=SupplyChainEngine(store,market)
    with pytest.raises(SupplyChainError,match="not learned"):
        chain.dispatch(seller.organization_id,"seller",sfac.facility_id,
            destination.facility_id,goods.stack_id,3,["town","elsewhere"],now,"unknown")
    people[0].known_exits={"town":["elsewhere"]}
    store.save_character(people[0])
    world.locations["town"].properties["exits"]=[]
    store.save_world(world)
    with pytest.raises(SupplyChainError,match="not physically reachable"):
        chain.dispatch(seller.organization_id,"seller",sfac.facility_id,
            destination.facility_id,goods.stack_id,3,["town","elsewhere"],now,"closed")
    assert orgs.list_resources(seller.organization_id,"town")[0].quantity==20


def test_reserved_sales_and_production_cannot_be_shipped(tmp_path):
    store,world,now,people,econ,system,wallet,orgs,seller,buyer,sfac,bfac,goods,market=scenario(tmp_path)
    prepare_route(store,world,people[0])
    dest=orgs.register_facility(seller.organization_id,"seller","elsewhere","Remote","mill",occurred_at=now)
    chain=SupplyChainEngine(store,market)
    offer=market.post_offer(seller.organization_id,"seller",goods.stack_id,15,100,now)
    with pytest.raises(SupplyChainError,match="unreserved"):
        chain.dispatch(seller.organization_id,"seller",sfac.facility_id,
            dest.facility_id,goods.stack_id,6,["town","elsewhere"],now,"too-much")
    market.cancel_offer(offer.offer_id,"seller",now)
    order=orgs.start_production(seller.organization_id,"seller",sfac.facility_id,recipe(),
        idempotency_key="production-hold",occurred_at=now)
    with pytest.raises(SupplyChainError,match="unreserved"):
        chain.dispatch(seller.organization_id,"seller",sfac.facility_id,
            dest.facility_id,goods.stack_id,11,["town","elsewhere"],now,"held")
    assert sum(s.quantity for s in orgs.list_resources(seller.organization_id))==20
    assert chain.list_shipments(seller.organization_id)==[]


def test_arrival_waits_for_reactivated_destination(tmp_path):
    store,world,now,people,econ,system,wallet,orgs,seller,buyer,sfac,bfac,goods,market=scenario(tmp_path)
    prepare_route(store,world,people[0])
    dest=orgs.register_facility(seller.organization_id,"seller","elsewhere","Remote","warehouse",occurred_at=now)
    chain=SupplyChainEngine(store,market)
    shipment=chain.dispatch(seller.organization_id,"seller",sfac.facility_id,
        dest.facility_id,goods.stack_id,5,["town","elsewhere"],now,"held-in-transit")
    with store._connect() as c:
        c.execute("UPDATE organization_facilities SET active=0 WHERE facility_id=?", (dest.facility_id,))
    world.simulation_time+=timedelta(seconds=600)
    store.save_world(world)
    assert chain.advance_world(world.world_id,world.simulation_time)==[]
    assert chain.get_shipment(shipment.shipment_id).status==ShipmentStatus.IN_TRANSIT
    with store._connect() as c:
        c.execute("UPDATE organization_facilities SET active=1 WHERE facility_id=?", (dest.facility_id,))
    assert len(chain.advance_world(world.world_id,world.simulation_time))==1
    assert orgs.list_resources(seller.organization_id,"elsewhere")[0].quantity==5


def test_procurement_requires_colocated_manager_and_is_budget_bounded(tmp_path):
    store,world,now,people,econ,system,wallet,orgs,seller,buyer,sfac,bfac,goods,market=scenario(tmp_path)
    chain=SupplyChainEngine(store,market)
    market.post_offer(seller.organization_id,"seller",goods.stack_id,20,1000,now)
    buys=chain.procure_local(buyer.organization_id,"buyer",bfac.facility_id,recipe(),1,now,"cash-limited")
    assert sum(p.quantity for p in buys)==5
    assert econ.get_account(buyer.treasury_account_id).balance_minor==0
    assert chain.plan_inputs(buyer.organization_id,"buyer",bfac.facility_id,recipe()).shortages[0].shortage_quantity==5
    people[1].body.location_id="elsewhere"
    store.save_character(people[1])
    with pytest.raises(SupplyChainError,match="receiving facility"):
        chain.procure_local(buyer.organization_id,"buyer",bfac.facility_id,recipe(),1,now,"remote")


def test_inbound_stock_is_not_usable_until_delivered(tmp_path):
    store,world,now,people,econ,system,wallet,orgs,seller,buyer,sfac,bfac,goods,market=scenario(tmp_path)
    prepare_route(store,world,people[0])
    chain=SupplyChainEngine(store,market)
    destination=orgs.register_facility(seller.organization_id,"seller","elsewhere",
        "Remote Mill","mill",occurred_at=now)
    chain.dispatch(seller.organization_id,"seller",sfac.facility_id,
        destination.facility_id,goods.stack_id,10,["town","elsewhere"],now,"grain-delivery")
    anticipated=chain.plan_inputs(seller.organization_id,"seller",destination.facility_id,recipe())
    assert anticipated.shortages[0].available_quantity==0
    assert anticipated.shortages[0].inbound_quantity==10
    assert anticipated.shortages[0].shortage_quantity==0
    assert not anticipated.can_start_now
    with pytest.raises(OrganizationError,match="Insufficient"):
        orgs.start_production(seller.organization_id,"seller",destination.facility_id,recipe(),
            idempotency_key="too-early",occurred_at=now)
    world.simulation_time+=timedelta(seconds=600)
    store.save_world(world)
    chain.advance_world(world.world_id,world.simulation_time)
    ready=chain.plan_inputs(seller.organization_id,"seller",destination.facility_id,recipe())
    assert ready.can_start_now
    assert ready.shortages[0].inbound_quantity==0
    assert orgs.start_production(seller.organization_id,"seller",destination.facility_id,recipe(),
        idempotency_key="after-delivery",occurred_at=world.simulation_time).order_id


def test_due_shipments_are_delivered_by_world_scheduler(tmp_path):
    from app.simulation.engine import SimulationEngine
    from app.simulation.world_scheduler import WorldSimulationScheduler
    store,world,now,people,econ,system,wallet,orgs,seller,buyer,sfac,bfac,goods,market=scenario(tmp_path)
    prepare_route(store,world,people[0])
    world.properties["shipment_seconds_per_edge"]=60
    store.save_world(world)
    destination=orgs.register_facility(seller.organization_id,"seller","elsewhere",
        "Remote Warehouse","warehouse",occurred_at=now)
    chain=SupplyChainEngine(store,market)
    shipment=chain.dispatch(seller.organization_id,"seller",sfac.facility_id,
        destination.facility_id,goods.stack_id,4,["town","elsewhere"],now,"scheduler-delivery")
    runner=WorldSimulationScheduler(SimulationEngine(store),supply_chain_engine=chain)
    tick=runner.run_tick(world,people)
    assert tick.shipment_results[0].shipment_id==shipment.shipment_id
    assert tick.shipment_results[0].status==ShipmentStatus.DELIVERED
    assert sum(s.quantity for s in orgs.list_resources(seller.organization_id))==20
    assert chain.advance_world(world.world_id,world.simulation_time)==[]

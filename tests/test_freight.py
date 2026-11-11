"""End-to-end escrowed remote trade with real staffed carrier authorization."""
from datetime import timedelta
import pytest

from app.domain.freight import FreightStatus
from app.domain.models import BodyState, CharacterState
from app.domain.organization import OrganizationRole
from app.simulation.employment import EmploymentEngine
from app.simulation.freight import FreightEngine, FreightError
from app.simulation.enterprise import EnterpriseEngine, EnterpriseError
from app.simulation.organizations import OrganizationEngine, OrganizationError
from app.simulation.economy import EconomicEngine
from test_enterprise_operations import scenario


def freight_world(tmp_path, *, buyer_funds=5000):
    store,world,now,people,economy,system,wallet,orgs,seller,buyer,sfac,bfac,goods,market=scenario(tmp_path)
    world.locations["town"].properties["exits"]=["elsewhere"]
    world.locations["elsewhere"].properties["exits"]=["town"]
    world.properties["shipment_seconds_per_edge"]=120
    people[0].known_exits={"town":["elsewhere"]}
    people[0].known_location_ids=["town","elsewhere"]
    people[1].body.location_id="elsewhere"
    store.save_world(world)
    store.save_character(people[0])
    store.save_character(people[1])
    dest=orgs.register_facility(buyer.organization_id,"buyer","elsewhere","Buyer Depot","warehouse",occurred_at=now)
    carrier_manager=CharacterState(world_id=world.world_id,character_id="carrier_manager",name="Carrier Manager",
        body=BodyState(location_id="town"))
    driver=CharacterState(world_id=world.world_id,character_id="driver",name="Driver",
        body=BodyState(location_id="town"),known_location_ids=["town","elsewhere"],
        known_exits={"town":["elsewhere"]})
    for person in (carrier_manager,driver):
        store.save_character(person)
    carrier=orgs.create_organization(world.world_id,carrier_manager.character_id,"Carrier Ltd","RUB",occurred_at=now)
    orgs.register_facility(carrier.organization_id,carrier_manager.character_id,"town","Carrier Garage","depot",occurred_at=now)
    orgs.add_member(carrier.organization_id,carrier_manager.character_id,driver.character_id,OrganizationRole.WORKER,now)
    economy.create_wallet(world.world_id,driver.character_id,"RUB")
    employment=EmploymentEngine(store,economy)
    job=employment.post_job(world,carrier_manager.character_id,carrier.treasury_account_id,
        "Freight driver",500,"RUB",employer_organization_id=carrier.organization_id,
        workplace_location_id="town")
    application=employment.apply(world.world_id,driver.character_id,job.job_id,now)
    contract=employment.decide_application(application.application_id,carrier_manager.character_id,True,now)
    engine=FreightEngine(store,market)
    return locals()


def propose(f, **kwargs):
    return f["engine"].offer(f["seller"].organization_id,"seller",f["buyer"].organization_id,
        f["carrier"].organization_id,f["sfac"].facility_id,f["dest"].facility_id,
        f["goods"].stack_id,kwargs.get("quantity",8),kwargs.get("goods_price_minor",800),
        kwargs.get("freight_fee_minor",100),["town","elsewhere"],f["now"],
        f["now"]+timedelta(hours=1),f["now"]+timedelta(hours=2),kwargs.get("key","freight-1"))


def advance_clock(f, seconds):
    f["world"].simulation_time+=timedelta(seconds=seconds)
    f["store"].save_world(f["world"])
    return f["world"].simulation_time


def test_escrowed_remote_sale_carrier_payment_and_material_conservation(tmp_path):
    f=freight_world(tmp_path)
    a=propose(f)
    assert propose(f).agreement_id==a.agreement_id
    with pytest.raises(FreightError,match="different terms"):
        propose(f,quantity=7)
    funded=f["engine"].accept(a.agreement_id,"buyer",f["now"])
    assert funded.status==FreightStatus.FUNDED
    assert f["engine"].accept(a.agreement_id,"buyer",f["now"]).agreement_id==a.agreement_id
    assert f["economy"].get_account(f["buyer"].treasury_account_id).balance_minor==4100
    assert f["economy"].get_account(f["seller"].treasury_account_id).balance_minor==0
    transit=f["engine"].dispatch(a.agreement_id,"driver",f["now"])
    assert transit.status==FreightStatus.IN_TRANSIT
    assert f["engine"].dispatch(a.agreement_id,"driver",f["now"]).agreement_id==a.agreement_id
    assert f["orgs"].list_resources(f["seller"].organization_id)[0].quantity==12
    assert f["orgs"].list_resources(f["buyer"].organization_id)==[]
    assert f["engine"].advance_world(f["world"].world_id,f["now"])==[]
    later=advance_clock(f,120)
    complete=f["engine"].advance_world(f["world"].world_id,later)
    assert len(complete)==1 and complete[0].status==FreightStatus.DELIVERED
    assert f["engine"].advance_world(f["world"].world_id,later)==[]
    assert f["orgs"].list_resources(f["buyer"].organization_id,"elsewhere")[0].quantity==8
    assert sum(x.quantity for x in f["orgs"].list_resources(f["seller"].organization_id))==12
    assert f["economy"].get_account(f["seller"].treasury_account_id).balance_minor==800
    assert f["economy"].get_account(f["carrier"].treasury_account_id).balance_minor==100
    assert f["economy"].get_account(funded.escrow_account_id).balance_minor==0
    assert f["market"].cash_flow(f["buyer"].organization_id).procurement_minor==800
    assert f["market"].cash_flow(f["seller"].organization_id).sales_minor==800


def test_freight_offer_reserves_against_sale_and_same_firm_transport(tmp_path):
    from app.simulation.supply_chain import SupplyChainEngine, SupplyChainError
    f=freight_world(tmp_path)
    a=propose(f,quantity=18)
    with pytest.raises(EnterpriseError,match="unreserved"):
        f["market"].post_offer(f["seller"].organization_id,"seller",f["goods"].stack_id,3,40,f["now"])
    remote= f["orgs"].register_facility(f["seller"].organization_id,"seller","elsewhere",
        "Seller Remote","depot",occurred_at=f["now"])
    chain=SupplyChainEngine(f["store"],f["market"])
    with pytest.raises(SupplyChainError,match="unreserved"):
        chain.dispatch(f["seller"].organization_id,"seller",f["sfac"].facility_id,
            remote.facility_id,f["goods"].stack_id,3,["town","elsewhere"],f["now"],"conflict")
    f["engine"].cancel(a.agreement_id,"seller",f["now"])
    offer=f["market"].post_offer(f["seller"].organization_id,"seller",f["goods"].stack_id,20,40,f["now"])
    assert offer.quantity==20


def test_default_refunds_buyer_and_releases_reserved_stock(tmp_path):
    f=freight_world(tmp_path)
    a=propose(f)
    funded=f["engine"].accept(a.agreement_id,"buyer",f["now"])
    later=advance_clock(f,3*3600)
    results=f["engine"].advance_world(f["world"].world_id,later)
    assert results==[]
    assert f["engine"].get(a.agreement_id).status==FreightStatus.DEFAULTED
    assert f["economy"].get_account(f["buyer"].treasury_account_id).balance_minor==5000
    assert f["economy"].get_account(funded.escrow_account_id).balance_minor==0
    assert f["orgs"].list_resources(f["seller"].organization_id)[0].quantity==20
    assert f["market"].post_offer(f["seller"].organization_id,"seller",f["goods"].stack_id,20,10,later).quantity==20
    assert f["engine"].advance_world(f["world"].world_id,later)==[]


def test_carrier_driver_must_be_employed_present_and_know_route(tmp_path):
    f=freight_world(tmp_path)
    a=propose(f)
    f["engine"].accept(a.agreement_id,"buyer",f["now"])
    intruder=f["people"][3]
    intruder.known_exits={"town":["elsewhere"]}
    intruder.known_location_ids=["town","elsewhere"]
    f["store"].save_character(intruder)
    with pytest.raises(FreightError,match="carrier employment"):
        f["engine"].dispatch(a.agreement_id,"intruder",f["now"])
    f["driver"].known_exits={}
    f["store"].save_character(f["driver"])
    with pytest.raises(FreightError,match="learned"):
        f["engine"].dispatch(a.agreement_id,"driver",f["now"])
    assert f["engine"].get(a.agreement_id).status==FreightStatus.FUNDED
    assert f["orgs"].list_resources(f["seller"].organization_id)[0].quantity==20


def test_buyer_cannot_accept_without_funds_and_no_money_is_created(tmp_path):
    f=freight_world(tmp_path)
    a=propose(f,goods_price_minor=6000)
    with pytest.raises(EnterpriseError,match="Insufficient"):
        f["engine"].accept(a.agreement_id,"buyer",f["now"])
    assert f["engine"].get(a.agreement_id).status==FreightStatus.OFFERED
    assert f["economy"].get_account(f["buyer"].treasury_account_id).balance_minor==5000
    assert f["orgs"].list_resources(f["seller"].organization_id)[0].quantity==20


def test_terminal_delivery_waits_for_active_buyer_facility(tmp_path):
    f=freight_world(tmp_path)
    a=propose(f)
    f["engine"].accept(a.agreement_id,"buyer",f["now"])
    f["engine"].dispatch(a.agreement_id,"driver",f["now"])
    with f["store"]._connect() as c:
        c.execute("UPDATE organization_facilities SET active=0 WHERE facility_id=?",(f["dest"].facility_id,))
    later=advance_clock(f,120)
    assert f["engine"].advance_world(f["world"].world_id,later)==[]
    assert f["engine"].get(a.agreement_id).status==FreightStatus.IN_TRANSIT
    with f["store"]._connect() as c:
        c.execute("UPDATE organization_facilities SET active=1 WHERE facility_id=?",(f["dest"].facility_id,))
    assert len(f["engine"].advance_world(f["world"].world_id,later))==1


def test_world_tick_settles_remote_freight_without_double_delivery(tmp_path):
    from app.simulation.engine import SimulationEngine
    from app.simulation.world_scheduler import WorldSimulationScheduler
    f=freight_world(tmp_path)
    a=propose(f)
    f["engine"].accept(a.agreement_id,"buyer",f["now"])
    f["engine"].dispatch(a.agreement_id,"driver",f["now"])
    advance_clock(f,120)
    scheduler=WorldSimulationScheduler(
        SimulationEngine(f["store"]),freight_engine=f["engine"],
    )
    participants=[*f["people"],f["carrier_manager"],f["driver"]]
    tick=scheduler.run_tick(f["world"],participants)
    assert len(tick.freight_results)==1
    assert tick.freight_results[0].agreement_id==a.agreement_id
    restarted=FreightEngine(f["store"],f["market"])
    assert restarted.advance_world(f["world"].world_id,f["world"].simulation_time)==[]
    assert f["orgs"].list_resources(f["buyer"].organization_id,"elsewhere")[0].quantity==8
    assert f["economy"].get_account(f["seller"].treasury_account_id).balance_minor==800

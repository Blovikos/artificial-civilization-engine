"""Finite natural regeneration and authorized one-time local extraction."""
from datetime import timedelta
import pytest

from app.simulation.renewable_resources import RenewableResourceEngine, RenewableResourceError
from test_enterprise_operations import scenario


def test_finite_regeneration_and_source_conservation(tmp_path):
    store,world,now,chars,econ,system,wallet,orgs,seller,buyer,sfac,bfac,goods,market=scenario(tmp_path)
    natural=RenewableResourceEngine(store)
    source=natural.create_source(world.world_id,"town","grain","kg",capacity=5,
        initial_quantity=3,regeneration_per_day=2)
    assert natural.advance_day(source.source_id,0,now)==0
    receipt=natural.harvest(source.source_id,seller.organization_id,"seller",
        sfac.facility_id,0,3,now)
    assert natural.harvest(source.source_id,seller.organization_id,"seller",
        sfac.facility_id,0,3,now).harvest_id==receipt.harvest_id
    assert natural.get_source(source.source_id).available_quantity==0
    assert natural.advance_day(source.source_id,1,now+timedelta(days=1))==2
    assert natural.advance_day(source.source_id,1,now+timedelta(days=1))==0
    assert natural.get_source(source.source_id).available_quantity==2
    with pytest.raises(RenewableResourceError,match="sequential"):
        natural.advance_day(source.source_id,3,now+timedelta(days=3))
    next_receipt=natural.harvest(source.source_id,buyer.organization_id,"buyer",
        bfac.facility_id,1,2,now+timedelta(days=1))
    assert next_receipt.quantity==2
    assert natural.audit_source(source.source_id)=={
        "source_id":source.source_id,"resource_type":"grain","unit":"kg",
        "opening_quantity":3,"regenerated_quantity":2,"harvested_quantity":5,
        "closing_quantity":0,"capacity":5,"days_advanced":2}
    assert sum(s.quantity for s in orgs.list_resources(buyer.organization_id))==2
    assert any(s.stack_id==receipt.resulting_stack_id and s.inventory_cost_minor is None
        for s in orgs.list_resources(seller.organization_id))


def test_authority_locality_capacity_and_failed_extraction_are_atomic(tmp_path):
    store,world,now,chars,econ,system,wallet,orgs,seller,buyer,sfac,bfac,goods,market=scenario(tmp_path)
    natural=RenewableResourceEngine(store)
    source=natural.create_source(world.world_id,"town","ore","kg",capacity=2,
        initial_quantity=2,regeneration_per_day=0)
    natural.advance_day(source.source_id,0,now)
    with pytest.raises(ValueError,match="active organization member"):
        natural.harvest(source.source_id,seller.organization_id,"intruder",
            sfac.facility_id,0,1,now)
    with pytest.raises(RenewableResourceError,match="Insufficient"):
        natural.harvest(source.source_id,seller.organization_id,"seller",
            sfac.facility_id,0,3,now)
    with pytest.raises(RenewableResourceError,match="co-located"):
        remote=orgs.register_facility(seller.organization_id,"seller","elsewhere",
            "Remote","mill",occurred_at=now)
        natural.harvest(source.source_id,seller.organization_id,"seller",
            remote.facility_id,0,1,now)
    assert natural.audit_source(source.source_id)["harvested_quantity"]==0
    assert natural.get_source(source.source_id).available_quantity==2
    receipt=natural.harvest(source.source_id,seller.organization_id,"seller",
        sfac.facility_id,0,2,now)
    with pytest.raises(RenewableResourceError,match="replay"):
        natural.harvest(source.source_id,seller.organization_id,"seller",
            sfac.facility_id,0,1,now)
    assert receipt.quantity==2
    assert natural.audit_source(source.source_id)["harvested_quantity"]==2


def test_bad_source_parameters_and_calendar_rejected(tmp_path):
    store,world,now,chars,econ,system,wallet,orgs,seller,buyer,sfac,bfac,goods,market=scenario(tmp_path)
    natural=RenewableResourceEngine(store)
    with pytest.raises(RenewableResourceError,match="finite"):
        natural.create_source(world.world_id,"town","grain","kg",2,3,1)
    with pytest.raises(RenewableResourceError,match="location"):
        natural.create_source(world.world_id,"unknown","grain","kg",2,1,1)
    source=natural.create_source(world.world_id,"town","grain","kg",1,1,1)
    with pytest.raises(RenewableResourceError,match="sequential"):
        natural.advance_day(source.source_id,1,now)
    assert natural.advance_day(source.source_id,0,now)==0
    with pytest.raises(RenewableResourceError,match="Day"):
        natural.advance_day(source.source_id,True,now)


def test_missing_or_corrupted_ecological_opening_is_detected(tmp_path):
    store,world,now,chars,econ,system,wallet,orgs,seller,buyer,sfac,bfac,goods,market=scenario(tmp_path)
    natural=RenewableResourceEngine(store)
    source=natural.create_source(world.world_id,"town","ore","kg",capacity=5,
        initial_quantity=2,regeneration_per_day=1)
    natural.advance_day(source.source_id,0,now)
    assert natural.audit_source(source.source_id)["opening_quantity"]==2
    with store._connect() as c:
        original=natural._source(c,source.source_id)
        forged=original.model_copy(update={"available_quantity":3})
        c.execute("UPDATE renewable_sources SET source_json=? WHERE source_id=?",
            (forged.model_dump_json(),source.source_id))
    with pytest.raises(AssertionError,match="does not reconcile"):
        natural.audit_source(source.source_id)
    with store._connect() as c:
        forged=original.model_copy(update={"opening_quantity":None})
        c.execute("UPDATE renewable_sources SET source_json=? WHERE source_id=?",
            (forged.model_dump_json(),source.source_id))
    with pytest.raises(AssertionError,match="opening provenance"):
        natural.audit_source(source.source_id)

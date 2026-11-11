from datetime import datetime, timezone

import pytest

from app.domain.models import BodyState, CharacterState, Location, WorldState
from app.domain.organization import OrganizationRole, OrganizationProductionStatus
from app.domain.production import ProductionRecipe, ResourceRequirement
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.economy import EconomicEngine
from app.simulation.organizations import OrganizationEngine, OrganizationError


def setup(tmp_path):
    store = SQLiteStore(tmp_path / "organizations.sqlite3")
    store.initialize()
    now = datetime(2032, 1, 5, 9, tzinfo=timezone.utc)
    world = WorldState(
        world_id="org-world", name="Organization world", simulation_time=now,
        locations={"factory": Location(location_id="factory", name="Factory")},
    )
    founder = CharacterState(
        character_id="founder", world_id=world.world_id, name="Founder",
        body=BodyState(location_id="factory"),
    )
    worker = CharacterState(
        character_id="worker", world_id=world.world_id, name="Worker",
        body=BodyState(location_id="factory"), skills={"milling": 0.8},
    )
    outsider = CharacterState(
        character_id="outsider", world_id=world.world_id, name="Outsider",
        body=BodyState(location_id="factory"),
    )
    store.save_world(world)
    for character in (founder, worker, outsider):
        store.save_character(character)
    economy = EconomicEngine(store)
    engine = OrganizationEngine(store)
    return store, world, founder, worker, outsider, economy, engine, now


def recipe():
    return ProductionRecipe(
        recipe_id="flour-v1", name="Mill grain into flour",
        inputs=[ResourceRequirement(resource_type="grain", quantity=10, unit="kg")],
        output_resource_type="flour", output_name="Flour",
        output_quantity=8, output_unit="kg", duration_seconds=100,
        required_facility_type="mill",
    )


def configured(engine, world, founder, worker, now):
    org = engine.create_organization(world.world_id, founder.character_id, "Mill Cooperative", "RUB", occurred_at=now)
    engine.add_member(org.organization_id, founder.character_id, worker.character_id, OrganizationRole.WORKER, now)
    facility = engine.register_facility(org.organization_id, founder.character_id, "factory", "Main mill", "mill", occurred_at=now)
    stock = engine.issue_resource(org.organization_id, founder.character_id, facility.facility_id,
                                  "grain", "Wheat", 20, "kg", "Initial scenario stock", now)
    return org, facility, stock


def test_organization_creation_creates_treasury_and_founder_membership(tmp_path):
    store, world, founder, worker, outsider, economy, engine, now = setup(tmp_path)
    org = engine.create_organization(world.world_id, founder.character_id, "Mill Cooperative", "RUB", occurred_at=now)

    account = economy.get_account(org.treasury_account_id)
    assert account.account_type.value == "organization"
    assert account.owner_id == org.organization_id
    assert account.balance_minor == 0
    assert engine.list_members(org.organization_id)[0].role == OrganizationRole.FOUNDER


def test_manager_can_add_member_and_member_can_be_readded_after_leaving(tmp_path):
    store, world, founder, worker, outsider, economy, engine, now = setup(tmp_path)
    org = engine.create_organization(world.world_id, founder.character_id, "Co-op", "RUB", occurred_at=now)
    engine.add_member(org.organization_id, founder.character_id, worker.character_id, occurred_at=now)
    removed = engine.remove_member(org.organization_id, worker.character_id, worker.character_id, now)
    assert removed.left_at == now
    rejoined = engine.add_member(org.organization_id, founder.character_id, worker.character_id, occurred_at=now)
    assert rejoined.left_at is None
    assert len(engine.list_members(org.organization_id)) == 2


def test_non_manager_cannot_register_facility_or_issue_stock(tmp_path):
    store, world, founder, worker, outsider, economy, engine, now = setup(tmp_path)
    org, facility, stock = configured(engine, world, founder, worker, now)
    with pytest.raises(OrganizationError, match="managers"):
        engine.register_facility(org.organization_id, worker.character_id, "factory", "Second mill", "mill")
    with pytest.raises(OrganizationError, match="managers"):
        engine.issue_resource(org.organization_id, worker.character_id, facility.facility_id,
                              "grain", "Wheat", 1, "kg", "not authorized")


def test_enterprise_production_requires_member_labor_and_consumes_org_stock(tmp_path):
    store, world, founder, worker, outsider, economy, engine, now = setup(tmp_path)
    org, facility, stock = configured(engine, world, founder, worker, now)
    order = engine.start_production(org.organization_id, founder.character_id, facility.facility_id,
                                    recipe(), required_skill="milling", minimum_skill_level=0.5,
                                    idempotency_key="flour-order", occurred_at=now)

    partial, contribution = engine.contribute_labor(order.order_id, worker.character_id, 40, now, "labor-1")
    assert partial.status == OrganizationProductionStatus.ACTIVE
    assert partial.completed_labor_seconds == 52
    assert engine.list_resources(org.organization_id, "factory")[0].quantity == 20

    completed, _ = engine.contribute_labor(order.order_id, worker.character_id, 40, now, "labor-2")
    assert completed.status == OrganizationProductionStatus.COMPLETED
    resources = engine.list_resources(org.organization_id, "factory")
    assert [(item.resource_type, item.quantity) for item in resources] == [("grain", 10), ("flour", 8)]


def test_production_rejects_non_member_and_worker_not_at_facility(tmp_path):
    store, world, founder, worker, outsider, economy, engine, now = setup(tmp_path)
    org, facility, stock = configured(engine, world, founder, worker, now)
    order = engine.start_production(org.organization_id, founder.character_id, facility.facility_id,
                                    recipe(), idempotency_key="order", occurred_at=now)
    with pytest.raises(OrganizationError, match="active organization member"):
        engine.contribute_labor(order.order_id, outsider.character_id, 10, now, "outsider")
    worker.body.location_id = "somewhere-else"
    store.save_character(worker)
    with pytest.raises(OrganizationError, match="physically present"):
        engine.contribute_labor(order.order_id, worker.character_id, 10, now, "away")


def test_production_reserves_inputs_and_cancel_releases_them(tmp_path):
    store, world, founder, worker, outsider, economy, engine, now = setup(tmp_path)
    org, facility, stock = configured(engine, world, founder, worker, now)
    first = engine.start_production(org.organization_id, founder.character_id, facility.facility_id,
                                    recipe(), idempotency_key="first", occurred_at=now)
    with pytest.raises(OrganizationError, match="free production capacity"):
        engine.start_production(org.organization_id, founder.character_id, facility.facility_id,
                                recipe(), idempotency_key="second", occurred_at=now)
    cancelled = engine.cancel_production(first.order_id, founder.character_id, now)
    assert cancelled.status == OrganizationProductionStatus.CANCELLED
    second = engine.start_production(org.organization_id, founder.character_id, facility.facility_id,
                                     recipe(), idempotency_key="second", occurred_at=now)
    assert second.status == OrganizationProductionStatus.ACTIVE


def test_labor_contribution_is_idempotent_and_does_not_duplicate_output(tmp_path):
    store, world, founder, worker, outsider, economy, engine, now = setup(tmp_path)
    org, facility, stock = configured(engine, world, founder, worker, now)
    order = engine.start_production(org.organization_id, founder.character_id, facility.facility_id,
                                    recipe(), idempotency_key="once", occurred_at=now)
    first = engine.contribute_labor(order.order_id, worker.character_id, 100, now, "same-labor")
    replay = engine.contribute_labor(order.order_id, worker.character_id, 100, now, "same-labor")
    assert first[1].contribution_id == replay[1].contribution_id
    assert len([s for s in engine.list_resources(org.organization_id) if s.resource_type == "flour"]) == 1


def test_insufficient_stock_does_not_create_production_order(tmp_path):
    store, world, founder, worker, outsider, economy, engine, now = setup(tmp_path)
    org = engine.create_organization(world.world_id, founder.character_id, "Co-op", "RUB", occurred_at=now)
    facility = engine.register_facility(org.organization_id, founder.character_id, "factory", "Mill", "mill", occurred_at=now)
    with pytest.raises(OrganizationError, match="Insufficient"):
        engine.start_production(org.organization_id, founder.character_id, facility.facility_id,
                                recipe(), idempotency_key="no-stock", occurred_at=now)
    assert engine.list_orders(org.organization_id) == []

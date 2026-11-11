from datetime import datetime, timezone

import pytest

from app.domain.models import BodyState, CharacterState, Location, WorldState
from app.domain.production import ProductionRecipe, ProductionStatus, ResourceRequirement
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.economy import EconomicEngine, EconomicError
from app.simulation.production import ProductionEngine, ProductionError


def setup_production(tmp_path):
    store = SQLiteStore(tmp_path / "production.sqlite3")
    store.initialize()
    world = WorldState(
        world_id="production-world", name="Production test",
        simulation_time=datetime(2030, 1, 1, tzinfo=timezone.utc),
        locations={"workshop": Location(location_id="workshop", name="Workshop")},
    )
    producer = CharacterState(
        character_id="producer", world_id=world.world_id, name="Producer",
        body=BodyState(location_id="workshop"),
    )
    other = CharacterState(
        character_id="other", world_id=world.world_id, name="Other",
        body=BodyState(location_id="workshop"),
    )
    store.save_world(world)
    store.save_character(producer)
    store.save_character(other)
    economy = EconomicEngine(store)
    production = ProductionEngine(store)
    return store, world, producer, other, economy, production


def recipe(duration=600, facility=None):
    return ProductionRecipe(
        recipe_id="flour-v1", name="Mill grain into flour",
        inputs=[ResourceRequirement(resource_type="grain", quantity=10, unit="kg")],
        output_resource_type="flour", output_name="Flour",
        output_quantity=8, output_unit="kg",
        duration_seconds=duration, required_facility_type=facility,
    )


def stock(economy, world, quantity=20):
    return economy.issue_resource(
        world.world_id, "workshop", "grain", "Wheat", quantity, "kg",
        "production test provisioning", owner_character_id="producer",
    )


def test_start_production_reserves_inputs_without_consuming_them(tmp_path):
    store, world, producer, other, economy, engine = setup_production(tmp_path)
    stack = stock(economy, world)

    order = engine.start(world.world_id, producer.character_id, recipe(), "start-1")

    assert order.status == ProductionStatus.ACTIVE
    assert order.elapsed_seconds == 0
    assert economy.get_resource_stack(stack.stack_id).quantity == 20
    assert engine.get_order(order.order_id).recipe.recipe_id == "flour-v1"


def test_production_rejects_insufficient_local_inputs(tmp_path):
    store, world, producer, other, economy, engine = setup_production(tmp_path)
    stock(economy, world, quantity=9)

    with pytest.raises(ProductionError, match="Insufficient"):
        engine.start(world.world_id, producer.character_id, recipe(), "shortage")


def test_production_reservations_prevent_transfer_and_market_offer(tmp_path):
    store, world, producer, other, economy, engine = setup_production(tmp_path)
    stack = stock(economy, world, quantity=20)
    engine.start(world.world_id, producer.character_id, recipe(), "reserve")

    with pytest.raises(EconomicError, match="reserved"):
        economy.transfer_resource(world.world_id, "producer", "other", stack.stack_id, 11)

    wallet = economy.create_wallet(world.world_id, "producer", "RUB")
    with pytest.raises(EconomicError, match="unreserved"):
        economy.create_resource_offer(
            world.world_id, "producer", wallet.account_id, stack.stack_id, 11, 100, "RUB"
        )


def test_production_does_not_create_output_before_full_duration(tmp_path):
    store, world, producer, other, economy, engine = setup_production(tmp_path)
    stack = stock(economy, world)
    order = engine.start(world.world_id, producer.character_id, recipe(), "timed")

    partial = engine.advance_world(world.world_id, 599, world.simulation_time, "tick-599")

    assert partial[0].elapsed_seconds == 599
    assert engine.get_order(order.order_id).status == ProductionStatus.ACTIVE
    assert [item for item in economy.list_local_resources(world.world_id, "workshop")
            if item.resource_type == "flour"] == []
    assert economy.get_resource_stack(stack.stack_id).quantity == 20


def test_production_completion_consumes_inputs_and_creates_output(tmp_path):
    store, world, producer, other, economy, engine = setup_production(tmp_path)
    stack = stock(economy, world)
    order = engine.start(world.world_id, producer.character_id, recipe(), "complete")

    completed = engine.advance_world(world.world_id, 600, world.simulation_time, "tick-600")

    assert completed[0].status == ProductionStatus.COMPLETED
    assert engine.get_order(order.order_id).completed_at == world.simulation_time
    assert economy.get_resource_stack(stack.stack_id).quantity == 10
    output = [item for item in economy.list_local_resources(world.world_id, "workshop")
              if item.resource_type == "flour"]
    assert len(output) == 1
    assert output[0].quantity == 8
    assert output[0].owner_character_id == "producer"
    assert output[0].is_carried is False


def test_cancel_releases_reservations_without_consuming_inputs(tmp_path):
    store, world, producer, other, economy, engine = setup_production(tmp_path)
    stack = stock(economy, world)
    order = engine.start(world.world_id, producer.character_id, recipe(), "cancel")

    cancelled = engine.cancel(order.order_id, world.simulation_time)

    assert cancelled.status == ProductionStatus.CANCELLED
    assert economy.get_resource_stack(stack.stack_id).quantity == 20
    economy.transfer_resource(world.world_id, "producer", "other", stack.stack_id, 20)


def test_production_start_and_advance_are_idempotent(tmp_path):
    store, world, producer, other, economy, engine = setup_production(tmp_path)
    stock(economy, world)
    first = engine.start(world.world_id, producer.character_id, recipe(), "same-start")
    replay = engine.start(world.world_id, producer.character_id, recipe(), "same-start")
    assert replay.order_id == first.order_id

    engine.advance_world(world.world_id, 600, world.simulation_time, "same-advance")
    replayed = engine.advance_world(world.world_id, 600, world.simulation_time, "same-advance")
    assert replayed == []
    assert len([item for item in economy.list_local_resources(world.world_id, "workshop")
                if item.resource_type == "flour"]) == 1


def test_production_requires_local_facility_when_recipe_declares_one(tmp_path):
    store, world, producer, other, economy, engine = setup_production(tmp_path)
    stock(economy, world)

    with pytest.raises(ProductionError, match="facility"):
        engine.start(world.world_id, producer.character_id, recipe(facility="mill"), "no-mill")


def test_recipe_input_types_and_units_are_explicit(tmp_path):
    store, world, producer, other, economy, engine = setup_production(tmp_path)
    economy.issue_resource(
        world.world_id, "workshop", "grain", "Wheat", 20, "pieces",
        "wrong unit test provisioning", owner_character_id="producer",
    )

    with pytest.raises(ProductionError, match="Insufficient"):
        engine.start(world.world_id, producer.character_id, recipe(), "wrong-unit")

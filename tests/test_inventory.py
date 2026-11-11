from datetime import datetime, timezone

import pytest

from app.domain.models import ActionResult, BodyState, CharacterState, Location, WorldState
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.economy import EconomicEngine, EconomicError


def setup_inventory(tmp_path):
    store = SQLiteStore(tmp_path / "inventory.sqlite3")
    store.initialize()
    world = WorldState(
        world_id="inventory-world",
        name="Inventory test",
        simulation_time=datetime(2030, 1, 1, tzinfo=timezone.utc),
        locations={
            "market": Location(location_id="market", name="Market"),
            "elsewhere": Location(location_id="elsewhere", name="Elsewhere"),
        },
    )
    seller = CharacterState(
        character_id="seller", world_id=world.world_id, name="Seller",
        body=BodyState(location_id="market"),
    )
    buyer = CharacterState(
        character_id="buyer", world_id=world.world_id, name="Buyer",
        body=BodyState(location_id="market"),
    )
    other = CharacterState(
        character_id="other", world_id=world.world_id, name="Other",
        body=BodyState(location_id="elsewhere"),
    )
    store.save_world(world)
    for character in (seller, buyer, other):
        store.save_character(character)
    engine = EconomicEngine(store)
    seller_wallet = engine.create_wallet(world.world_id, "seller", "RUB")
    buyer_wallet = engine.create_wallet(world.world_id, "buyer", "RUB")
    treasury = engine.create_system_account(world.world_id, "treasury", "RUB")
    engine.fund_wallet(treasury.account_id, buyer_wallet.account_id, 100_000, "buyer-funds", world.simulation_time)
    return store, world, seller, buyer, other, engine, seller_wallet, buyer_wallet, treasury


def issue_stock(engine, world, owner="seller", quantity=100):
    return engine.issue_resource(
        world.world_id, "market", "grain", "Wheat", quantity, "kg",
        "initial scenario provisioning", owner_character_id=owner,
    )


def test_issue_resource_is_persisted_and_audited(tmp_path):
    store, world, seller, buyer, other, engine, *_ = setup_inventory(tmp_path)

    stack = issue_stock(engine, world, quantity=25)

    loaded = engine.get_resource_stack(stack.stack_id)
    assert loaded.quantity == 25
    assert loaded.owner_character_id == "seller"
    event = next(item for item in store.list_events(world.world_id)
                 if item.event_type.value == "inventory.stack_created")
    assert event.payload["source_reason"] == "initial scenario provisioning"


def test_partial_resource_transfer_conserves_quantity(tmp_path):
    store, world, seller, buyer, other, engine, *_ = setup_inventory(tmp_path)
    stack = issue_stock(engine, world, quantity=100)

    received = engine.transfer_resource(world.world_id, "seller", "buyer", stack.stack_id, 35)

    remaining = engine.get_resource_stack(stack.stack_id)
    assert remaining.quantity == 65
    assert remaining.owner_character_id == "seller"
    assert received.quantity == 35
    assert received.owner_character_id == "buyer"
    assert sum(item.quantity for item in engine.list_inventory(world.world_id, "seller")) == 65
    assert sum(item.quantity for item in engine.list_inventory(world.world_id, "buyer")) == 35


def test_full_resource_transfer_preserves_stack_identity(tmp_path):
    store, world, seller, buyer, other, engine, *_ = setup_inventory(tmp_path)
    stack = issue_stock(engine, world, quantity=10)

    received = engine.transfer_resource(world.world_id, "seller", "buyer", stack.stack_id, 10)

    assert received.stack_id == stack.stack_id
    assert engine.get_resource_stack(stack.stack_id).owner_character_id == "buyer"
    assert engine.list_inventory(world.world_id, "seller") == []


def test_resource_transfer_requires_co_location_and_owner(tmp_path):
    store, world, seller, buyer, other, engine, *_ = setup_inventory(tmp_path)
    stack = issue_stock(engine, world, quantity=10)

    with pytest.raises(EconomicError, match="Both participants"):
        engine.transfer_resource(world.world_id, "seller", "other", stack.stack_id, 1)
    with pytest.raises(EconomicError, match="does not own"):
        engine.transfer_resource(world.world_id, "buyer", "seller", stack.stack_id, 1)


def test_active_offers_reserve_quantity_from_transfer(tmp_path):
    store, world, seller, buyer, other, engine, seller_wallet, *_ = setup_inventory(tmp_path)
    stack = issue_stock(engine, world, quantity=100)
    engine.create_resource_offer(
        world.world_id, "seller", seller_wallet.account_id, stack.stack_id, 70, 10, "RUB"
    )

    with pytest.raises(EconomicError, match="reserved"):
        engine.transfer_resource(world.world_id, "seller", "buyer", stack.stack_id, 40)


def test_resource_offer_sells_partial_quantity_atomically(tmp_path):
    store, world, seller, buyer, other, engine, seller_wallet, buyer_wallet, *_ = setup_inventory(tmp_path)
    stack = issue_stock(engine, world, quantity=100)
    offer = engine.create_resource_offer(
        world.world_id, "seller", seller_wallet.account_id, stack.stack_id, 30, 125, "RUB"
    )

    result = engine.buy_resource_offer(
        world.world_id, "buyer", buyer_wallet.account_id, offer.offer_id, "buy-wheat-1"
    )

    assert result.transaction.amount_minor == 3_750
    assert engine.get_account(buyer_wallet.account_id).balance_minor == 96_250
    assert engine.get_account(seller_wallet.account_id).balance_minor == 3_750
    assert engine.get_resource_stack(stack.stack_id).quantity == 70
    buyer_stacks = engine.list_inventory(world.world_id, "buyer")
    assert len(buyer_stacks) == 1
    assert buyer_stacks[0].quantity == 30
    assert buyer_stacks[0].resource_type == "grain"
    assert engine.list_resource_offers(world.world_id, "market") == []
    assert result.transaction.reference_id == offer.offer_id


def test_resource_purchase_idempotency_does_not_duplicate_stock_or_money(tmp_path):
    store, world, seller, buyer, other, engine, seller_wallet, buyer_wallet, *_ = setup_inventory(tmp_path)
    stack = issue_stock(engine, world, quantity=100)
    offer = engine.create_resource_offer(
        world.world_id, "seller", seller_wallet.account_id, stack.stack_id, 30, 100, "RUB"
    )

    first = engine.buy_resource_offer(
        world.world_id, "buyer", buyer_wallet.account_id, offer.offer_id, "same-resource-key"
    )
    second = engine.buy_resource_offer(
        world.world_id, "buyer", buyer_wallet.account_id, offer.offer_id, "same-resource-key"
    )

    assert second.idempotent_replay is True
    assert second.transaction.transaction_id == first.transaction.transaction_id
    assert engine.get_account(buyer_wallet.account_id).balance_minor == 97_000
    assert sum(item.quantity for item in engine.list_inventory(world.world_id, "buyer")) == 30
    assert engine.get_resource_stack(stack.stack_id).quantity == 70


def test_resource_purchase_rejects_insufficient_funds_without_partial_changes(tmp_path):
    store, world, seller, buyer, other, engine, seller_wallet, buyer_wallet, *_ = setup_inventory(tmp_path)
    stack = issue_stock(engine, world, quantity=100)
    offer = engine.create_resource_offer(
        world.world_id, "seller", seller_wallet.account_id, stack.stack_id, 30, 10_000, "RUB"
    )

    with pytest.raises(EconomicError, match="Insufficient funds"):
        engine.buy_resource_offer(
            world.world_id, "buyer", buyer_wallet.account_id, offer.offer_id, "too-expensive"
        )

    assert engine.get_account(buyer_wallet.account_id).balance_minor == 100_000
    assert engine.get_account(seller_wallet.account_id).balance_minor == 0
    assert engine.get_resource_stack(stack.stack_id).quantity == 100
    assert len(engine.list_resource_offers(world.world_id, "market")) == 1


def test_resource_offer_cannot_reserve_more_than_unreserved_quantity(tmp_path):
    store, world, seller, buyer, other, engine, seller_wallet, *_ = setup_inventory(tmp_path)
    stack = issue_stock(engine, world, quantity=100)
    engine.create_resource_offer(
        world.world_id, "seller", seller_wallet.account_id, stack.stack_id, 60, 10, "RUB"
    )

    with pytest.raises(EconomicError, match="unreserved"):
        engine.create_resource_offer(
            world.world_id, "seller", seller_wallet.account_id, stack.stack_id, 50, 10, "RUB"
        )



def test_carried_inventory_follows_character_movement_atomically(tmp_path):
    store, world, seller, buyer, other, engine, *_ = setup_inventory(tmp_path)
    stack = issue_stock(engine, world, quantity=12)

    seller.body.location_id = "elsewhere"
    world.simulation_time = world.simulation_time.replace(minute=1)
    store.commit_step(
        world, seller, [], [],
        ActionResult(action_id="move-with-inventory", accepted=True, reason="movement committed"),
    )

    moved = engine.get_resource_stack(stack.stack_id)
    assert moved.location_id == "elsewhere"
    assert moved.is_carried is True


def test_listed_resources_are_stored_at_market_not_carried_away(tmp_path):
    store, world, seller, buyer, other, engine, seller_wallet, *_ = setup_inventory(tmp_path)
    stack = issue_stock(engine, world, quantity=12)

    engine.create_resource_offer(
        world.world_id, "seller", seller_wallet.account_id, stack.stack_id, 5, 100, "RUB"
    )

    stored = engine.get_resource_stack(stack.stack_id)
    assert stored.is_carried is False
    seller.body.location_id = "elsewhere"
    world.simulation_time = world.simulation_time.replace(minute=1)
    store.commit_step(
        world, seller, [], [],
        ActionResult(action_id="leave-market", accepted=True, reason="movement committed"),
    )
    assert engine.get_resource_stack(stack.stack_id).location_id == "market"



def test_character_can_claim_unowned_resource_at_current_location(tmp_path):
    store, world, seller, buyer, other, engine, *_ = setup_inventory(tmp_path)
    stack = engine.issue_resource(
        world.world_id, "market", "stone", "Stone", 8, "pieces",
        "scenario placed loose resource",
    )

    claimed = engine.claim_resource(world.world_id, "buyer", stack.stack_id)

    assert claimed.owner_character_id == "buyer"
    assert claimed.is_carried is True
    assert engine.get_resource_stack(stack.stack_id).owner_character_id == "buyer"
    assert any(event.event_type.value == "inventory.stack_claimed" for event in store.list_events(world.world_id))


def test_character_cannot_claim_resource_from_another_location(tmp_path):
    store, world, seller, buyer, other, engine, *_ = setup_inventory(tmp_path)
    stack = engine.issue_resource(
        world.world_id, "elsewhere", "stone", "Stone", 8, "pieces",
        "scenario placed loose resource",
    )

    with pytest.raises(EconomicError, match="at the resource location"):
        engine.claim_resource(world.world_id, "buyer", stack.stack_id)

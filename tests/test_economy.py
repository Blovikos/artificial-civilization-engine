from datetime import datetime, timezone

import pytest

from app.domain.models import BodyState, CharacterState, Location, WorldObject, WorldState
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.economy import EconomicEngine, EconomicError


def setup_economy(tmp_path, buyer_location="market"):
    store = SQLiteStore(tmp_path / "economy.sqlite3")
    store.initialize()
    world = WorldState(
        world_id="economy-world",
        name="Economy test",
        simulation_time=datetime(2030, 1, 1, tzinfo=timezone.utc),
        locations={
            "market": Location(location_id="market", name="Market"),
            "elsewhere": Location(location_id="elsewhere", name="Elsewhere"),
        },
        objects={
            "lamp": WorldObject(
                object_id="lamp", name="Lamp", location_id="market",
                owner_character_id="seller",
            )
        },
    )
    seller = CharacterState(
        character_id="seller", world_id=world.world_id, name="Seller",
        body=BodyState(location_id="market"),
    )
    buyer = CharacterState(
        character_id="buyer", world_id=world.world_id, name="Buyer",
        body=BodyState(location_id=buyer_location),
    )
    store.save_world(world)
    store.save_character(seller)
    store.save_character(buyer)
    engine = EconomicEngine(store)
    seller_wallet = engine.create_wallet(world.world_id, "seller", "RUB")
    buyer_wallet = engine.create_wallet(world.world_id, "buyer", "RUB")
    treasury = engine.create_system_account(world.world_id, "treasury", "RUB")
    return store, world, seller, buyer, engine, seller_wallet, buyer_wallet, treasury


def test_market_purchase_atomically_transfers_money_and_object(tmp_path):
    store, world, seller, buyer, engine, seller_wallet, buyer_wallet, treasury = setup_economy(tmp_path)
    engine.fund_wallet(treasury.account_id, buyer_wallet.account_id, 10_000, "initial-buyer-funds", world.simulation_time)
    offer = engine.create_offer(world, "seller", seller_wallet.account_id, "lamp", 2_500, "RUB")

    result = engine.buy_offer(
        world.world_id, "buyer", buyer_wallet.account_id, offer.offer_id, "buy-lamp-1"
    )

    assert result.idempotent_replay is False
    assert result.transaction.amount_minor == 2_500
    assert result.world.objects["lamp"].owner_character_id == "buyer"
    assert engine.get_account(buyer_wallet.account_id).balance_minor == 7_500
    assert engine.get_account(seller_wallet.account_id).balance_minor == 2_500
    entries = engine.list_ledger(buyer_wallet.account_id)
    purchase_entries = [item for item in entries if item.transaction_id == result.transaction.transaction_id]
    assert [item.amount_minor for item in purchase_entries] == [-2_500]
    assert store.load_world(world.world_id).objects["lamp"].owner_character_id == "buyer"


def test_purchase_idempotency_does_not_duplicate_money_or_ownership(tmp_path):
    store, world, seller, buyer, engine, seller_wallet, buyer_wallet, treasury = setup_economy(tmp_path)
    engine.fund_wallet(treasury.account_id, buyer_wallet.account_id, 10_000, "initial-buyer-funds", world.simulation_time)
    offer = engine.create_offer(world, "seller", seller_wallet.account_id, "lamp", 2_500, "RUB")

    first = engine.buy_offer(world.world_id, "buyer", buyer_wallet.account_id, offer.offer_id, "same-key")
    second = engine.buy_offer(world.world_id, "buyer", buyer_wallet.account_id, offer.offer_id, "same-key")

    assert second.idempotent_replay is True
    assert second.transaction.transaction_id == first.transaction.transaction_id
    assert engine.get_account(buyer_wallet.account_id).balance_minor == 7_500
    assert len([entry for entry in engine.list_ledger(buyer_wallet.account_id) if entry.transaction_id == first.transaction.transaction_id]) == 1


def test_purchase_rejects_insufficient_funds_without_partial_changes(tmp_path):
    store, world, seller, buyer, engine, seller_wallet, buyer_wallet, treasury = setup_economy(tmp_path)
    engine.fund_wallet(treasury.account_id, buyer_wallet.account_id, 100, "small-funding", world.simulation_time)
    offer = engine.create_offer(world, "seller", seller_wallet.account_id, "lamp", 500, "RUB")

    with pytest.raises(EconomicError, match="Insufficient funds"):
        engine.buy_offer(world.world_id, "buyer", buyer_wallet.account_id, offer.offer_id, "cannot-buy")

    assert engine.get_account(buyer_wallet.account_id).balance_minor == 100
    assert engine.get_account(seller_wallet.account_id).balance_minor == 0
    assert store.load_world(world.world_id).objects["lamp"].owner_character_id == "seller"
    assert engine.list_local_offers(world.world_id, "market")[0].status.value == "active"


def test_purchase_requires_buyer_to_be_at_offer_location(tmp_path):
    store, world, seller, buyer, engine, seller_wallet, buyer_wallet, treasury = setup_economy(
        tmp_path, buyer_location="elsewhere"
    )
    engine.fund_wallet(treasury.account_id, buyer_wallet.account_id, 10_000, "buyer-funds", world.simulation_time)
    offer = engine.create_offer(world, "seller", seller_wallet.account_id, "lamp", 500, "RUB")

    with pytest.raises(EconomicError, match="physically present"):
        engine.buy_offer(world.world_id, "buyer", buyer_wallet.account_id, offer.offer_id, "remote-buy")


def test_account_creation_does_not_mint_money(tmp_path):
    store, world, seller, buyer, engine, seller_wallet, buyer_wallet, treasury = setup_economy(tmp_path)

    assert seller_wallet.balance_minor == 0
    assert buyer_wallet.balance_minor == 0
    assert engine.get_account(treasury.account_id).balance_minor == 0
    assert engine.list_ledger(buyer_wallet.account_id) == []

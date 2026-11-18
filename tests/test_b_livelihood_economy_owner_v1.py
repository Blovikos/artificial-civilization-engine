"""Economist #211: narrow owner-writer probes, NOT a Core #212 B dispatcher.

The synthetic active rows below exercise only the signed owner completion
boundary contract. They do not claim that the current Core admits B buy/eat.
"""
from datetime import timedelta

import pytest
import sqlite3

from app.simulation.b_livelihood_economy_v1 import (
    BUYER_ORDER_PROPERTY, B_BUY_DURATION_SECONDS, B_BUY_DURATION_CONTRACT,
    EconomyBLivelihoodOwnerV1, LivelihoodEconomicError,
    order_local_buyer_opportunities_v1,
)
from app.simulation.economy import EconomicEngine
from app.simulation.enterprise import EnterpriseEngine
from app.simulation.resident_activity_lifecycle import ActivityBoundaryV1
from test_core_economy_integration_v1 import (
    boundary, funded_world, paid_start,
)


def _active_fixture_row(c, world, actor, action_id, kind):
    """Test-only owner contract harness: Core must provide real B admission."""
    end = world.simulation_time
    start = end - timedelta(seconds=B_BUY_DURATION_SECONDS if kind == "buy" else 1)
    c.execute("""INSERT INTO core_activity_actions_v1
        (action_id,world_id,actor_id,kind,started_at,ends_at,
         phase_order,status,fingerprint,start_receipt)
        VALUES(?,?,?,?,?, ?,0,'active',?,'{}')""",
        (action_id, world.world_id, actor.character_id, kind,
         start.isoformat(), end.isoformat(), "fixture-fingerprint:" + action_id))


def _start_fixture_buy(c, world, actor, owner, offer_id, action_id):
    """Only a contract unit harness; not real Core dispatcher admission."""
    start_world = world.model_copy(deep=True)
    start_world.simulation_time -= timedelta(seconds=B_BUY_DURATION_SECONDS)
    bound = owner.authorize_purchase_start(
        c, start_world, actor, action_id=action_id,
        fingerprint="fixture-fingerprint:" + action_id, offer_id=offer_id,
        duration_seconds=B_BUY_DURATION_SECONDS)
    assert bound.duration_contract == B_BUY_DURATION_CONTRACT
    assert bound.duration_seconds == 300
    _active_fixture_row(c, world, actor, action_id, "buy")
    return bound


def _paid_opening_flour(tmp_path, *, units=1, price=10):
    data = funded_world(tmp_path, capital=100)
    (store,world,people,core,econ,orgs,org,labor,contract,
     order,worker_wallet,manager_wallet,finance,loan) = data
    worker, manager = people[1], people[0]
    core.start(paid_start(world, worker, contract, order), world, people)
    result = core.advance_to_next_boundary(boundary(world, "owner-wage"), world, people)
    assert result["elapsed_seconds"] == 100
    assert econ.get_account(worker_wallet.account_id).balance_minor == 100
    assert orgs.get_order(order.order_id).status.value == "completed"
    # Deliberately AUDITED opening stock for the commerce unit test. The
    # complete source->production->B food integration belongs to Core #212.
    flour = orgs.issue_resource(
        org.organization_id, manager.character_id, order.facility_id,
        "flour", "Verified opening flour", units, "units",
        "explicit owner test opening inventory", world.simulation_time)
    offer = EnterpriseEngine(store).post_offer(
        org.organization_id, manager.character_id, flour.stack_id,
        units, price, world.simulation_time,
        idempotency_key="b-livelihood-test-offer")
    # Owner-only completion boundary harness: begin a B buy at the real
    # listing timestamp and project its end exactly 300 seconds later.
    # This is NOT Core 12-body clock execution or an integrated witness.
    world.simulation_time += timedelta(seconds=B_BUY_DURATION_SECONDS)
    owner = EconomyBLivelihoodOwnerV1(store)
    with store._connect() as c:
        c.execute("BEGIN IMMEDIATE")
        owner.install_schema(c)
    return data, flour, offer, owner


def test_order_factor_defaults_to_manager_and_switches_only_order(tmp_path):
    (store, world, people, core, econ, orgs, org, labor, contract,
     order, wallet, mwallet, finance, loan) = funded_world(tmp_path)
    ids = (people[2].character_id, people[1].character_id,
           people[0].character_id)
    loc = people[1].body.location_id
    with store._connect() as c:
        default = order_local_buyer_opportunities_v1(c, world, loc, ids)
    assert default == (people[0].character_id, people[1].character_id,
                       people[2].character_id)
    world.properties[BUYER_ORDER_PROPERTY] = "worker_first"
    with store._connect() as c:
        experimental = order_local_buyer_opportunities_v1(c, world, loc, ids)
        assert set(experimental) == set(default)
    assert experimental == (people[1].character_id, people[0].character_id,
                            people[2].character_id)
    # Opportunity identity, stock, buyer funds and consent are never mutated.
    assert set(default) == set(ids)
    with store._connect() as c:
        assert c.execute("SELECT COUNT(*) FROM enterprise_purchases").fetchone()[0] == 0
    world.properties[BUYER_ORDER_PROPERTY] = "unknown_model"
    with store._connect() as c, pytest.raises(LivelihoodEconomicError):
        order_local_buyer_opportunities_v1(c, world, loc, ids)
    world.properties[BUYER_ORDER_PROPERTY] = "manager_first"
    with store._connect() as c, pytest.raises(LivelihoodEconomicError):
        order_local_buyer_opportunities_v1(c, world, loc, ids + ids[:1])


def test_no_purchase_without_signed_b_action(tmp_path):
    data, flour, offer, owner = _paid_opening_flour(tmp_path)
    store, world, people = data[:3]
    with store._connect() as c:
        c.execute("BEGIN IMMEDIATE")
        with pytest.raises(LivelihoodEconomicError, match="signed Core"):
            owner.complete_purchase(
                c, world, people[1], action_id="missing", offer_id=offer.offer_id)
    assert not EnterpriseEngine(store).list_offers(world.world_id)[0].status.value == "sold"


def test_paid_buy_remains_uneaten_until_separate_owned_debit(tmp_path):
    data, flour, offer, owner = _paid_opening_flour(tmp_path)
    store, world, people, core, econ, orgs, org = data[:7]
    worker = people[1]
    hunger_before = worker.body.hunger
    worker_wallet = data[10]
    # Buyer transfer and inventory transfer are one outer SQL transaction.
    with store._connect() as c:
        c.execute("BEGIN IMMEDIATE")
        _start_fixture_buy(c, world, worker, owner, offer.offer_id, "b-buy-1")
        receipt = owner.complete_purchase(
            c, world, worker, action_id="b-buy-1", offer_id=offer.offer_id)
        assert owner.complete_purchase(
            c, world, worker, action_id="b-buy-1", offer_id=offer.offer_id) == receipt
        assert c.execute("""SELECT COUNT(*) FROM enterprise_purchases
            WHERE world_id=?""", (world.world_id,)).fetchone()[0] == 1
        assert c.execute("SELECT COUNT(*) FROM economy_b_eat_debits_v1").fetchone()[0] == 0
        c.execute("UPDATE core_activity_actions_v1 SET status='completed' WHERE action_id='b-buy-1'")
        start_world = world.model_copy(deep=True)
        start_world.simulation_time -= timedelta(seconds=1)
        start_world.properties["paid_food_duration_seconds"] = 1
        owner.authorize_eat_start(
            c, start_world, worker, action_id="b-eat-1",
            fingerprint="fixture-fingerprint:b-eat-1",
            stack_id=receipt.received_stack_id, duration_seconds=1)
        _active_fixture_row(c, world, worker, "b-eat-1", "eat")
        with pytest.raises(LivelihoodEconomicError):
            owner.debit_eaten_food(
                c, world, worker, action_id="b-eat-1", stack_id=flour.stack_id)
        eaten = owner.debit_eaten_food(
            c, world, worker, action_id="b-eat-1", stack_id=receipt.received_stack_id)
        assert eaten.purchase_id == receipt.purchase_id
        assert eaten.consumed_units == 1
        assert eaten.quantity_before_units == 1
        assert eaten.quantity_after_units == 0
        assert owner.debit_eaten_food(
            c, world, worker, action_id="b-eat-1", stack_id=receipt.received_stack_id) == eaten
        assert eaten.debit_receipt_id == "economy:b-eaten:b-eat-1"
        # The signed Biology #210 type accepts this exact owner-made payload.
        assert eaten.purchase_transaction_id == receipt.transaction_id
        with pytest.raises(LivelihoodEconomicError):
            owner.debit_eaten_food(
                c, world, worker, action_id="b-eat-1", stack_id="foreign-stack")
    assert worker.body.hunger == hunger_before  # Biology #210 owns body credit.
    assert econ.get_account(worker_wallet.account_id).balance_minor == 90
    with store._connect() as c:
        assert c.execute("""SELECT COUNT(*) FROM resource_stacks
            WHERE stack_id=?""", (receipt.received_stack_id,)).fetchone()[0] == 0
        assert c.execute("SELECT COUNT(*) FROM economy_b_eat_debits_v1").fetchone()[0] == 1
        entries = c.execute("""SELECT amount_minor FROM economic_ledger_entries
            WHERE transaction_id=?""", (receipt.transaction_id,)).fetchall()
        assert sorted(row["amount_minor"] for row in entries) == [-10, 10]


def test_second_buyer_cannot_buy_already_sold_unit(tmp_path):
    data, flour, offer, owner = _paid_opening_flour(tmp_path)
    store, world, people, core, econ = data[:5]
    second = people[2]
    with store._connect() as c:
        second_account_id = c.execute("""SELECT account_id FROM economic_accounts
            WHERE world_id=? AND account_type='character' AND owner_id=?""",
            (world.world_id, second.character_id)).fetchone()["account_id"]
    account = econ.get_account(second_account_id)
    # Explicitly auditable scenario capital for a competing buyer.
    system = econ.create_system_account(world.world_id, "competing-buyer-test", "RUB")
    econ._transfer(world.world_id, system.account_id, account.account_id,
                   100, "opening-fixture", "system_funding", world.simulation_time)
    with store._connect() as c:
        c.execute("BEGIN IMMEDIATE")
        # Two independent residents accept the *same* last unit before
        # either action settles; acceptance never reserves or guarantees it.
        _start_fixture_buy(c, world, people[1], owner, offer.offer_id, "b-first")
        _start_fixture_buy(c, world, second, owner, offer.offer_id, "b-second")
        first = owner.complete_purchase(
            c, world, people[1], action_id="b-first", offer_id=offer.offer_id)
        with pytest.raises(LivelihoodEconomicError, match="unavailable"):
            owner.complete_purchase(
                c, world, second, action_id="b-second", offer_id=offer.offer_id)
    assert first.amount_minor == 10
    assert econ.get_account(account.account_id).balance_minor == 100


def test_sql_rollback_after_money_move_reverts_purchase_and_stock(tmp_path):
    data, flour, offer, owner = _paid_opening_flour(tmp_path)
    store, world, people, core, econ = data[:5]
    original_balance = econ.get_account(data[10].account_id).balance_minor
    with pytest.raises(RuntimeError, match="fault after payment"):
        with store._connect() as c:
            c.execute("BEGIN IMMEDIATE")
            _start_fixture_buy(c, world, people[1], owner, offer.offer_id, "b-fault")
            owner.complete_purchase(
                c, world, people[1], action_id="b-fault", offer_id=offer.offer_id)
            raise RuntimeError("fault after payment")
    assert econ.get_account(data[10].account_id).balance_minor == original_balance
    with store._connect() as c:
        assert c.execute("SELECT COUNT(*) FROM enterprise_purchases").fetchone()[0] == 0
        assert c.execute("SELECT COUNT(*) FROM economy_b_purchase_receipts_v1").fetchone()[0] == 0
        assert c.execute("""SELECT quantity FROM organization_resources
            WHERE stack_id=?""", (flour.stack_id,)).fetchone()["quantity"] == 1


def test_unaffordable_or_nonlisted_food_cannot_start_a_buy(tmp_path):
    data, flour, offer, owner = _paid_opening_flour(tmp_path, price=101)
    store, world, people = data[:3]
    with store._connect() as c:
        c.execute("BEGIN IMMEDIATE")
        start = world.model_copy(deep=True)
        start.simulation_time -= timedelta(seconds=B_BUY_DURATION_SECONDS)
        with pytest.raises(LivelihoodEconomicError, match="cannot afford"):
            owner.authorize_purchase_start(c, start, people[1],
                action_id="b-no-cash", fingerprint="a", offer_id=offer.offer_id,
                duration_seconds=B_BUY_DURATION_SECONDS)
        with pytest.raises(LivelihoodEconomicError, match="No listed"):
            owner.authorize_purchase_start(c, start, people[1],
                action_id="b-no-offer", fingerprint="a", offer_id="not-an-offer",
                duration_seconds=B_BUY_DURATION_SECONDS)
        assert c.execute("SELECT COUNT(*) FROM economy_b_purchase_intents_v1").fetchone()[0] == 0
        assert c.execute("SELECT COUNT(*) FROM economy_b_purchase_receipts_v1").fetchone()[0] == 0


def test_buy_duration_swapped_offer_and_forged_core_time_fail_closed(tmp_path):
    data, flour, offer, owner = _paid_opening_flour(tmp_path)
    store, world, people = data[:3]
    with store._connect() as c:
        c.execute("BEGIN IMMEDIATE")
        start = world.model_copy(deep=True)
        start.simulation_time -= timedelta(seconds=B_BUY_DURATION_SECONDS)
        for invalid in (0, -1, 1, 1800, 300.0, True):
            with pytest.raises(LivelihoodEconomicError, match="300-second"):
                owner.authorize_purchase_start(
                    c, start, people[1], action_id="duration-denied",
                    fingerprint="signed", offer_id=offer.offer_id,
                    duration_seconds=invalid)
        _active_fixture_row(c, world, people[1], "unsigned-active", "buy")
        with pytest.raises(LivelihoodEconomicError, match="signed positive-time"):
            owner.complete_purchase(
                c, world, people[1], action_id="unsigned-active", offer_id=offer.offer_id)
        c.execute("""UPDATE core_activity_actions_v1 SET status='completed'
            WHERE action_id='unsigned-active'""")
        _start_fixture_buy(c, world, people[1], owner, offer.offer_id, "signed-buy")
        with pytest.raises(LivelihoodEconomicError, match="signed positive-time"):
            owner.complete_purchase(c, world, people[1],
                action_id="signed-buy", offer_id="swapped-offer")
        c.execute("""UPDATE core_activity_actions_v1 SET fingerprint='forged'
            WHERE action_id='signed-buy'""")
        with pytest.raises(LivelihoodEconomicError, match="signed positive-time"):
            owner.complete_purchase(c, world, people[1],
                action_id="signed-buy", offer_id=offer.offer_id)
        assert c.execute("SELECT COUNT(*) FROM enterprise_purchases").fetchone()[0] == 0


def test_buy_reprice_cancel_depletion_and_buyer_refusal_produce_no_sale(tmp_path):
    from app.domain.enterprise import EnterpriseOffer, EnterpriseOfferStatus
    for change in ("reprice", "cancel", "deplete"):
        case = tmp_path / change
        case.mkdir()
        data, flour, offer, owner = _paid_opening_flour(case)
        store, world, people = data[:3]
        with store._connect() as c:
            c.execute("BEGIN IMMEDIATE")
            _start_fixture_buy(c, world, people[1], owner, offer.offer_id, "buy-" + change)
            row = c.execute("SELECT offer_json FROM enterprise_offers WHERE offer_id=?",
                            (offer.offer_id,)).fetchone()
            public = EnterpriseOffer.model_validate_json(row["offer_json"])
            if change == "reprice":
                newer = public.model_copy(update={"unit_price_minor": public.unit_price_minor + 1})
            elif change == "cancel":
                newer = public.model_copy(update={"status": EnterpriseOfferStatus.CANCELLED})
            else:
                newer = public.model_copy(update={"status": EnterpriseOfferStatus.SOLD,
                                                  "remaining_quantity": 0})
            c.execute("""UPDATE enterprise_offers SET offer_json=?,status=?
                WHERE offer_id=?""", (newer.model_dump_json(), newer.status.value, offer.offer_id))
            with pytest.raises(LivelihoodEconomicError):
                owner.complete_purchase(c, world, people[1],
                    action_id="buy-" + change, offer_id=offer.offer_id)
            assert c.execute("SELECT COUNT(*) FROM enterprise_purchases").fetchone()[0] == 0
            assert c.execute("SELECT COUNT(*) FROM economy_b_purchase_receipts_v1").fetchone()[0] == 0


def test_buy_start_rejects_forged_seller_stock_sql_identity(tmp_path):
    data, flour, offer, owner = _paid_opening_flour(tmp_path)
    store, world, people = data[:3]
    start = world.model_copy(deep=True)
    start.simulation_time -= timedelta(seconds=B_BUY_DURATION_SECONDS)
    with store._connect() as c:
        c.execute("BEGIN IMMEDIATE")
        c.execute("""UPDATE organization_resources SET location_id='forged-remote'
            WHERE stack_id=?""", (offer.stack_id,))
        with pytest.raises(LivelihoodEconomicError, match="SQL/JSON"):
            owner.authorize_purchase_start(c, start, people[1],
                action_id="buy-forged-stock", fingerprint="trusted",
                offer_id=offer.offer_id, duration_seconds=B_BUY_DURATION_SECONDS)
        assert c.execute("SELECT COUNT(*) FROM economy_b_purchase_intents_v1").fetchone()[0] == 0
        assert c.execute("SELECT COUNT(*) FROM enterprise_purchases").fetchone()[0] == 0


def test_cancel_buy_intent_never_reserves_stock_or_pays(tmp_path):
    data, flour, offer, owner = _paid_opening_flour(tmp_path)
    store, world, people = data[:3]
    with store._connect() as c:
        c.execute("BEGIN IMMEDIATE")
        _start_fixture_buy(c, world, people[1], owner, offer.offer_id, "cancel-b-buy")
        with pytest.raises(LivelihoodEconomicError):
            owner.cancel_purchase(c, world, action_id="cancel-b-buy", fingerprint="other")
        owner.cancel_purchase(c, world, action_id="cancel-b-buy",
                              fingerprint="fixture-fingerprint:cancel-b-buy")
        with pytest.raises(LivelihoodEconomicError, match="signed positive-time"):
            owner.complete_purchase(c, world, people[1],
                action_id="cancel-b-buy", offer_id=offer.offer_id)
        assert c.execute("SELECT COUNT(*) FROM enterprise_purchases").fetchone()[0] == 0
        assert c.execute("SELECT COUNT(*) FROM economy_b_purchase_receipts_v1").fetchone()[0] == 0


def test_active_food_hold_blocks_legacy_debit_and_cancel_releases_only_hold(tmp_path):
    data, flour, offer, owner = _paid_opening_flour(tmp_path)
    store, world, people = data[:3]
    actor = people[1]
    with store._connect() as c:
        c.execute("BEGIN IMMEDIATE")
        _start_fixture_buy(c, world, actor, owner, offer.offer_id, "b-before-food-hold")
        purchase = owner.complete_purchase(
            c, world, actor, action_id="b-before-food-hold", offer_id=offer.offer_id)
        start_world = world.model_copy(deep=True)
        start_world.simulation_time -= timedelta(seconds=1)
        start_world.properties["paid_food_duration_seconds"] = 1
        held = owner.authorize_eat_start(
            c, start_world, actor, action_id="b-hold-only",
            fingerprint="the-exact-core-start-fingerprint",
            stack_id=purchase.received_stack_id, duration_seconds=1)
        assert held.stack.quantity == 1 and held.purchase.purchase_id == purchase.purchase_id
        with pytest.raises(sqlite3.IntegrityError, match="reserved B food"):
            c.execute("DELETE FROM resource_stacks WHERE stack_id=?",
                      (purchase.received_stack_id,))
        with pytest.raises(LivelihoodEconomicError, match="already reserved"):
            owner.authorize_eat_start(
                c, start_world, actor, action_id="b-second-eater",
                fingerprint="second-fingerprint",
                stack_id=purchase.received_stack_id, duration_seconds=1)
        owner.cancel_eat(c, start_world, action_id="b-hold-only",
                         fingerprint="the-exact-core-start-fingerprint")
        assert c.execute("""SELECT state FROM economy_b_eat_claims_v1
            WHERE action_id='b-hold-only'""").fetchone()["state"] == "cancelled"
        assert c.execute("""SELECT quantity FROM resource_stacks
            WHERE stack_id=?""",(purchase.received_stack_id,)).fetchone()["quantity"] == 1
        with pytest.raises(LivelihoodEconomicError):
            owner.cancel_eat(c, start_world, action_id="b-hold-only",
                             fingerprint="the-exact-core-start-fingerprint")


def test_forged_paid_purchase_sql_identity_blocks_eat_before_stock_debit(tmp_path):
    data, flour, offer, owner = _paid_opening_flour(tmp_path)
    store, world, people = data[:3]
    actor = people[1]
    with store._connect() as c:
        c.execute("BEGIN IMMEDIATE")
        _start_fixture_buy(c, world, actor, owner, offer.offer_id, "b-owner-purchase")
        real = owner.complete_purchase(
            c, world, actor, action_id="b-owner-purchase", offer_id=offer.offer_id)
        # SQL/JSON registry tampering is NOT a paid provenance receipt.
        c.execute("""UPDATE enterprise_purchases SET offer_id='forged-offer'
            WHERE purchase_id=?""",(real.purchase_id,))
        before = c.execute("SELECT quantity FROM resource_stacks WHERE stack_id=?",
                           (real.received_stack_id,)).fetchone()["quantity"]
        with pytest.raises(LivelihoodEconomicError, match="SQL/JSON"):
            owner.authorize_eat_start(
                c, world, actor, action_id="b-forged-food",
                fingerprint="malicious-payload", stack_id=real.received_stack_id,
                duration_seconds=1800)
        assert c.execute("SELECT quantity FROM resource_stacks WHERE stack_id=?",
                         (real.received_stack_id,)).fetchone()["quantity"] == before
        assert c.execute("SELECT COUNT(*) FROM economy_b_eat_debits_v1").fetchone()[0] == 0

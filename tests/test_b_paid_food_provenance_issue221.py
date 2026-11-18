"""Issue #221 owner regression: paid stock identity must survive adversarial tampering.

These are owner-only in-transaction fixtures; independent Core/QA #220 is
deliberately left unchanged and must rerun against the imported owner patch.
"""
import json
import sqlite3
from datetime import timedelta

import pytest

from app.domain.enterprise import EnterprisePurchase
from app.domain.inventory import ResourceStack
from app.simulation.b_livelihood_economy_v1 import (
    EconomyBLivelihoodOwnerV1, LivelihoodEconomicError,
)
from app.simulation.enterprise import EnterpriseEngine
from app.simulation.economic_reservations import ActionReservationError
from test_b_livelihood_economy_owner_v1 import (
    _paid_opening_flour, _start_fixture_buy,
)


def _paid_b_fixture(tmp_path, *, opening_units=2):
    data, flour, offer, owner = _paid_opening_flour(
        tmp_path, units=opening_units, price=10)
    store, world, people = data[:3]
    buyer = people[1]
    with store._connect() as c:
        c.execute("BEGIN IMMEDIATE")
        _start_fixture_buy(c, world, buyer, owner, offer.offer_id, "issue221-buy")
        receipt = owner.complete_purchase(
            c, world, buyer, action_id="issue221-buy", offer_id=offer.offer_id)
        assert owner.complete_purchase(
            c, world, buyer, action_id="issue221-buy", offer_id=offer.offer_id) == receipt
        c.execute("UPDATE core_activity_actions_v1 SET status='completed' "
                  "WHERE action_id='issue221-buy'")
        assert c.execute("SELECT SUM(amount_minor) FROM economic_ledger_entries "
                         "WHERE world_id=?", (world.world_id,)).fetchone()[0] == 0
    return data, offer, owner, receipt


def _purchase(c, world):
    row = c.execute("SELECT * FROM enterprise_purchases WHERE world_id=?",
                    (world.world_id,)).fetchone()
    assert row is not None
    return EnterprisePurchase.model_validate_json(row["purchase_json"])


def _unpaid_stack(c, world, buyer):
    fake = ResourceStack(
        world_id=world.world_id, location_id=buyer.body.location_id,
        resource_type="flour", name="UNPAID issue221 SOURCE", quantity=1,
        unit="units", owner_character_id=buyer.character_id, is_carried=True,
        created_at=world.simulation_time, updated_at=world.simulation_time,
    )
    c.execute("""INSERT INTO resource_stacks
        (stack_id,world_id,location_id,owner_character_id,is_carried,
         resource_type,quantity,stack_json) VALUES(?,?,?,?,?,?,?,?)""",
        (fake.stack_id, fake.world_id, fake.location_id,
         fake.owner_character_id, 1, fake.resource_type, fake.quantity,
         fake.model_dump_json()))
    return fake


def _balance_and_stock(c, world):
    return (
        c.execute("SELECT SUM(amount_minor) FROM economic_ledger_entries "
                  "WHERE world_id=?", (world.world_id,)).fetchone()[0],
        c.execute("SELECT COUNT(*) FROM economic_ledger_entries "
                  "WHERE world_id=?", (world.world_id,)).fetchone()[0],
        c.execute("SELECT COUNT(*) FROM enterprise_purchases "
                  "WHERE world_id=?", (world.world_id,)).fetchone()[0],
        tuple(map(tuple, c.execute(
            "SELECT stack_id,quantity,stack_json FROM resource_stacks "
            "WHERE world_id=? ORDER BY stack_id", (world.world_id,)).fetchall())),
    )


def test_issue221_legitimate_paid_b_source_after_reprice_and_replay(tmp_path):
    data, offer, owner, receipt = _paid_b_fixture(tmp_path)
    store, world, people = data[:3]
    # One original seller unit remains; a historical purchase does not
    # become unpaid when the seller later changes its *current* asking price.
    EnterpriseEngine(store).reprice_offer(
        offer.offer_id, people[0].character_id, 19, world.simulation_time)
    with store._connect() as c:
        c.execute("BEGIN IMMEDIATE")
        stack, purchase = owner._paid_food_source(
            c, world, people[1], receipt.received_stack_id)
        assert stack.stack_id == receipt.received_stack_id
        assert purchase.purchase_id == receipt.purchase_id
        assert purchase.amount_minor == 10
        before = _balance_and_stock(c, world)
        assert owner._paid_food_source(
            c, world, people[1], receipt.received_stack_id)[1] == purchase
        assert _balance_and_stock(c, world) == before


def test_issue221_unpaid_flour_cannot_borrow_paid_purchase_json(tmp_path):
    """Same minimal mutation as unmodified QA #219/#220 negative assertion."""
    data, offer, owner, receipt = _paid_b_fixture(tmp_path)
    store, world, people = data[:3]
    with store._connect() as c:
        c.execute("BEGIN IMMEDIATE")
        paid = _purchase(c, world)
        assert paid.received_stack_id == receipt.received_stack_id
        fake = _unpaid_stack(c, world, people[1])
        forged = paid.model_copy(update={"received_stack_id": fake.stack_id})
        c.execute("UPDATE enterprise_purchases SET purchase_json=? "
                  "WHERE purchase_id=?", (forged.model_dump_json(), paid.purchase_id))
        before = _balance_and_stock(c, world)
        with pytest.raises(LivelihoodEconomicError):
            owner._paid_food_source(c, world, people[1], fake.stack_id)
        assert _balance_and_stock(c, world) == before
        # Forging the purchase JSON must not make the *real* stock ambiguous
        # enough to permit a second paid-origin claim either.
        with pytest.raises(LivelihoodEconomicError):
            owner._paid_food_source(c, world, people[1], paid.received_stack_id)
        assert _balance_and_stock(c, world) == before
        c.rollback()


@pytest.mark.parametrize("change", [
    "receipt_missing", "receipt_duplicate", "receipt_stack",
    "receipt_purchase", "receipt_transaction", "receipt_amount",
    "receipt_action", "receipt_sql_actor", "receipt_sql_offer",
    "receipt_sql_world", "purchase_sql_id", "purchase_sql_offer",
    "purchase_sql_world", "purchase_sql_key", "purchase_json_actor",
    "intent_actor", "intent_offer", "intent_fingerprint",
    "action_actor", "action_kind", "action_fingerprint",
    "action_duration", "ledger_amount", "stock_sql_owner",
])
def test_issue221_bad_joins_and_forged_receipts_fail_closed(tmp_path, change):
    data, offer, owner, receipt = _paid_b_fixture(tmp_path)
    store, world, people = data[:3]
    with store._connect() as c:
        c.execute("BEGIN IMMEDIATE")
        p = _purchase(c, world)
        a = "issue221-buy"
        if change == "receipt_missing":
            c.execute("DELETE FROM economy_b_purchase_receipts_v1 WHERE action_id=?", (a,))
        elif change == "receipt_duplicate":
            original = c.execute(
                "SELECT * FROM economy_b_purchase_receipts_v1 WHERE action_id=?",
                (a,)).fetchone()
            c.execute("INSERT INTO economy_b_purchase_receipts_v1 VALUES(?,?,?,?,?)",
                      (world.world_id, "duplicated-paid-proof", original["actor_id"],
                       original["offer_id"], original["receipt_json"]))
        elif change in ("receipt_stack", "receipt_purchase", "receipt_transaction",
                        "receipt_amount", "receipt_action"):
            raw = c.execute(
                "SELECT receipt_json FROM economy_b_purchase_receipts_v1 "
                "WHERE action_id=?", (a,)).fetchone()[0]
            mutated = json.loads(raw)
            key = {
                "receipt_stack": "received_stack_id",
                "receipt_purchase": "purchase_id",
                "receipt_transaction": "transaction_id",
                "receipt_amount": "amount_minor",
                "receipt_action": "receipt_id",
            }[change]
            mutated[key] = 11 if key == "amount_minor" else "forged-" + key
            c.execute("UPDATE economy_b_purchase_receipts_v1 SET receipt_json=? "
                      "WHERE action_id=?", (json.dumps(mutated), a))
        elif change.startswith("receipt_sql_"):
            col = {"receipt_sql_actor": "actor_id",
                   "receipt_sql_offer": "offer_id",
                   "receipt_sql_world": "world_id"}[change]
            c.execute("UPDATE economy_b_purchase_receipts_v1 SET " + col + "=? "
                      "WHERE action_id=?", ("foreign-" + col, a))
        elif change.startswith("purchase_sql_"):
            col = {"purchase_sql_id": "purchase_id",
                   "purchase_sql_offer": "offer_id",
                   "purchase_sql_world": "world_id",
                   "purchase_sql_key": "idempotency_key"}[change]
            c.execute("UPDATE enterprise_purchases SET " + col + "=? "
                      "WHERE purchase_id=?", ("forged-" + col, p.purchase_id))
        elif change == "purchase_json_actor":
            changed = p.model_copy(update={"buyer_character_id": people[0].character_id})
            c.execute("UPDATE enterprise_purchases SET purchase_json=? "
                      "WHERE purchase_id=?", (changed.model_dump_json(), p.purchase_id))
        elif change.startswith("intent_"):
            col = {"intent_actor": "actor_id", "intent_offer": "offer_id",
                   "intent_fingerprint": "fingerprint"}[change]
            c.execute("UPDATE economy_b_purchase_intents_v1 SET " + col + "=? "
                      "WHERE action_id=?", ("forged-" + col, a))
        elif change.startswith("action_"):
            col = {"action_actor": "actor_id", "action_kind": "kind",
                   "action_fingerprint": "fingerprint",
                   "action_duration": "duration"}[change]
            if col == "duration":
                c.execute("UPDATE core_activity_actions_v1 "
                          "SET ends_at=? WHERE action_id=?",
                          ((world.simulation_time + timedelta(seconds=1)).isoformat(), a))
            else:
                c.execute("UPDATE core_activity_actions_v1 SET " + col + "=? "
                          "WHERE action_id=?", ("forged-" + col, a))
        elif change == "ledger_amount":
            c.execute("UPDATE economic_ledger_entries SET amount_minor=amount_minor+1 "
                      "WHERE transaction_id=? AND amount_minor>0", (p.transaction_id,))
        elif change == "stock_sql_owner":
            c.execute("UPDATE resource_stacks SET owner_character_id=? "
                      "WHERE stack_id=?", (people[0].character_id, p.received_stack_id))
        before = _balance_and_stock(c, world)
        # Ledger tampering is caught *earlier* by authoritative account
        # reconciliation; both denial types mean no edible paid source.
        expected = (LivelihoodEconomicError, ActionReservationError) if change == "ledger_amount" else LivelihoodEconomicError
        with pytest.raises(expected):
            owner._paid_food_source(c, world, people[1], p.received_stack_id)
        assert _balance_and_stock(c, world) == before
        c.rollback()


def test_issue221_corrupt_schema_is_not_hidden_as_legacy_food(tmp_path):
    data, offer, owner, receipt = _paid_b_fixture(tmp_path)
    store, world, people = data[:3]
    with store._connect() as c:
        c.execute("BEGIN IMMEDIATE")
        c.execute("DROP TABLE economy_b_purchase_receipts_v1")
        with pytest.raises(sqlite3.OperationalError):
            owner._paid_food_source(c, world, people[1], receipt.received_stack_id)
        c.rollback()


def test_issue221_legacy_non_b_paid_unit_purchase_still_works(tmp_path):
    # Existing food source rule accepted one purchased portion only. Do not
    # expand it to two portions as a side effect of the B security patch.
    data, flour, offer, owner = _paid_opening_flour(tmp_path, units=1)
    store, world, people = data[:3]
    purchase = EnterpriseEngine(store).purchase(
        offer.offer_id, people[1].character_id, 1, world.simulation_time,
        "issue221-legitimate-legacy-commerce")
    with store._connect() as c:
        c.execute("BEGIN IMMEDIATE")
        stack, source = owner._paid_food_source(
            c, world, people[1], purchase.received_stack_id)
        assert stack.quantity == 1
        assert source.purchase_id == purchase.purchase_id
        assert c.execute("SELECT COUNT(*) FROM economy_b_purchase_receipts_v1").fetchone()[0] == 0
        assert c.execute("SELECT SUM(amount_minor) FROM economic_ledger_entries").fetchone()[0] == 0

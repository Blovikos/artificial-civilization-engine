"""Issue #210: Biology-owned food completion and B livelihood negatives.

The SQLite fixture below models Core's REQUIRED atomic callback order. It is
not a substitute for the Economist/Central Core production integration.
"""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import json
import sqlite3

import pytest

from app.domain.enterprise import EnterprisePurchase
from app.domain.inventory import ResourceStack
from app.domain.models import BodyState, CharacterState, Location, WorldState
from app.simulation.owned_food_eat_v1 import (
    OWNED_FOOD_EAT_CONTRACT_V1, OwnedFoodDenied, TrustedOwnedFoodDebitV1,
    authorize_owned_food, cancel_owned_food, complete_owned_food,
)
from app.simulation.physical_time_v1 import PhysicalTimeCarryV1, PhysicalTimeEngineV1


def case(quantity=2):
    world = WorldState(
        world_id="w", name="Paid food physical contract",
        simulation_time=datetime(2035, 1, 1, 6, tzinfo=timezone.utc),
        locations={"room": Location(location_id="room", name="Room"),
                   "other": Location(location_id="other", name="Other")},
        properties={"biology_owned_food_contract": OWNED_FOOD_EAT_CONTRACT_V1},
    )
    actor = CharacterState(
        world_id="w", character_id="alice", name="Alice",
        body=BodyState(location_id="room", hunger=0.8, energy=0.8, thirst=0.1),
    )
    stack = ResourceStack(
        stack_id="paid-stack", world_id="w", name="Real paid flour",
        resource_type="flour", unit="units", quantity=quantity,
        owner_character_id="alice", location_id="room", is_carried=True,
    )
    purchase = EnterprisePurchase(
        purchase_id="purchase-1", world_id="w", offer_id="offer-1",
        buyer_character_id="alice", buyer_organization_id=None,
        quantity=quantity, amount_minor=100, transaction_id="money-1",
        received_stack_id=stack.stack_id, idempotency_key="owner-paid-1",
    )
    return world, actor, stack, purchase


def debit(r, *, before=2, after=1, **overrides):
    args = dict(
        world_id=r.world_id, action_id=r.action_id, actor_id=r.actor_id,
        location_id=r.location_id, stack_id=r.stack_id,
        purchase_id=r.purchase_id, purchase_transaction_id=r.purchase_transaction_id,
        debit_receipt_id="economy:debit:" + r.action_id,
        quantity_before_units=before, quantity_after_units=after,
        completed_at=r.due_at,
    )
    args.update(overrides)
    return TrustedOwnedFoodDebitV1(**args)


def assert_denied(code, world, actor, stack, purchase, active=()):
    with pytest.raises(OwnedFoodDenied) as exc:
        authorize_owned_food(world, actor, "eat-1", stack, purchase, active)
    assert exc.value.failure_code == code


def test_real_duration_passive_time_then_one_debit_and_nutrition_only_at_completion():
    world, actor, stack, purchase = case()
    r = authorize_owned_food(world, actor, "eat-1", stack, purchase)
    assert r.duration_seconds == 1800
    assert r.portion_units == 1 and r.hunger_relief == 0.55
    assert actor.body.hunger == 0.8 and stack.quantity == 2
    new_world, new_actor = deepcopy(world), deepcopy(actor)
    new_world.simulation_time = r.due_at
    PhysicalTimeEngineV1().advance(new_actor.body, PhysicalTimeCarryV1(), 1800)
    result = complete_owned_food(new_world, new_actor, r, debit(r), [r])
    assert result.debit_receipt_id == "economy:debit:eat-1"
    assert result.quantity_before_units - result.quantity_after_units == 1
    assert result.hunger_after == pytest.approx(0.8 + 0.03 * 0.5 - 0.55)
    assert new_actor.body.hunger == result.hunger_after
    assert actor.body.hunger == 0.8 and stack.quantity == 2
    assert r.model_validate_json(r.model_dump_json()) == r


@pytest.mark.parametrize("change,reason", [
    ("opt_out", "owned_food_opt_in_required"),
    ("foreign_world", "food_not_owned_paid_local"),
    ("different_owner", "food_not_owned_paid_local"),
    ("foreign_buyer", "food_not_owned_paid_local"),
    ("organization_buyer", "food_not_owned_paid_local"),
    ("wrong_purchase_stack", "food_not_owned_paid_local"),
    ("remote_stack", "food_not_owned_paid_local"),
    ("not_carried", "food_not_owned_paid_local"),
    ("wrong_material", "food_not_owned_paid_local"),
    ("wrong_unit", "food_not_owned_paid_local"),
    ("not_hungry", "food_not_hungry"),
    ("no_stock_record", "untrusted_food_records"),
    ("no_purchase_record", "untrusted_food_records"),
    ("duration_zero", "invalid_food_duration"),
    ("duration_bool", "invalid_food_duration"),
    ("bad_nutrition", "invalid_food_nutrition"),
    ("nutrition_bool", "invalid_food_nutrition"),
])
def test_unlawful_or_invalid_food_never_authenticates(change, reason):
    world, actor, stack, purchase = case()
    if change == "opt_out":
        world.properties.clear()
    elif change == "foreign_world":
        stack = stack.model_copy(update={"world_id": "foreign"})
    elif change == "different_owner":
        stack = stack.model_copy(update={"owner_character_id": "bob"})
    elif change == "foreign_buyer":
        purchase = purchase.model_copy(update={"buyer_character_id": "bob"})
    elif change == "organization_buyer":
        purchase = purchase.model_copy(update={"buyer_organization_id": "firm"})
    elif change == "wrong_purchase_stack":
        purchase = purchase.model_copy(update={"received_stack_id": "other"})
    elif change == "remote_stack":
        stack = stack.model_copy(update={"location_id": "other"})
    elif change == "not_carried":
        stack = stack.model_copy(update={"is_carried": False})
    elif change == "wrong_material":
        stack = stack.model_copy(update={"resource_type": "stone"})
    elif change == "wrong_unit":
        stack = stack.model_copy(update={"unit": "kg"})
    elif change == "not_hungry":
        actor.body.hunger = 0.1
    elif change == "no_stock_record":
        stack = None
    elif change == "no_purchase_record":
        purchase = None
    elif change == "duration_zero":
        world.properties["paid_food_duration_seconds"] = 0
    elif change == "duration_bool":
        world.properties["paid_food_duration_seconds"] = True
    elif change == "bad_nutrition":
        world.properties["paid_flour_hunger_relief"] = float("nan")
    elif change == "nutrition_bool":
        world.properties["paid_flour_hunger_relief"] = True
    assert_denied(reason, world, actor, stack, purchase)
    assert actor.body.hunger in (0.8, 0.1)


def test_reservation_contention_duplicate_decline_and_time_expiry_no_credit():
    world, actor, stack, purchase = case(1)
    r = authorize_owned_food(world, actor, "eat-1", stack, purchase)
    assert_denied("duplicate_food_action", world, actor, stack, purchase, [r])
    with pytest.raises(OwnedFoodDenied, match="actor_already_eating"):
        authorize_owned_food(world, actor, "eat-2", stack, purchase, [r])
    # Refusing is a voluntary terminal event; does not eat or advance time.
    receipt = cancel_owned_food(r, [r])
    assert receipt["debited_units"] == 0 and receipt["hunger_relief"] == 0
    assert stack.quantity == 1 and actor.body.hunger == 0.8
    world.simulation_time = r.due_at
    with pytest.raises(OwnedFoodDenied, match="food_reservation_missing_or_changed"):
        complete_owned_food(world, actor, r, debit(r, before=1, after=0), [])
    world.simulation_time += timedelta(seconds=1)
    with pytest.raises(OwnedFoodDenied, match="food_not_completed"):
        complete_owned_food(world, actor, r, debit(r, before=1, after=0), [r])


@pytest.mark.parametrize("change,reason", [
    ("early", "food_not_completed"),
    ("late", "food_not_completed"),
    ("wrong_actor", "food_actor_moved_or_changed"),
    ("moved", "food_actor_moved_or_changed"),
    ("different_purchase", "food_debit_provenance_mismatch"),
    ("different_transaction", "food_debit_provenance_mismatch"),
    ("wrong_action", "food_debit_provenance_mismatch"),
    ("wrong_stack", "food_debit_provenance_mismatch"),
    ("wrong_delta", "food_debit_provenance_mismatch"),
    ("lost_reservation", "food_reservation_missing_or_changed"),
    ("missing_debit", "missing_trusted_food_debit"),
])
def test_completion_rejects_missing_changed_or_incomplete_owner_debit(change, reason):
    world, actor, stack, purchase = case()
    r = authorize_owned_food(world, actor, "eat-1", stack, purchase)
    world.simulation_time = r.due_at
    ev = debit(r)
    active = [r]
    if change == "early":
        world.simulation_time -= timedelta(seconds=1)
    elif change == "late":
        world.simulation_time += timedelta(seconds=1)
    elif change == "wrong_actor":
        actor.character_id = "bob"
    elif change == "moved":
        actor.body.location_id = "other"
    elif change == "different_purchase":
        ev = debit(r, purchase_id="made-up")
    elif change == "different_transaction":
        ev = debit(r, purchase_transaction_id="foreign")
    elif change == "wrong_action":
        ev = debit(r, action_id="other")
    elif change == "wrong_stack":
        ev = debit(r, stack_id="other")
    elif change == "wrong_delta":
        ev = debit(r, before=4, after=1)
    elif change == "lost_reservation":
        active = []
    elif change == "missing_debit":
        ev = None
    before = actor.body.hunger
    with pytest.raises(OwnedFoodDenied) as exc:
        complete_owned_food(world, actor, r, ev, active)
    assert exc.value.failure_code == reason
    assert actor.body.hunger == before
    assert stack.quantity == 2


def test_negative_scars_other_holds_are_never_consumed():
    world, actor, stack, purchase = case(2)
    r = authorize_owned_food(world, actor, "eat-1", stack, purchase)
    # Only a trusted Core ledger may contain multiple holds of one stack.
    second = r.model_copy(update={"action_id": "eat-2", "actor_id": "bob"})
    world.simulation_time = r.due_at
    with pytest.raises(OwnedFoodDenied, match="other_food_reservations_unbacked"):
        complete_owned_food(world, actor, r, debit(r, before=1, after=0), [r, second])
    assert actor.body.hunger == 0.8


def test_sql_fixture_owner_debit_body_rollback_restart_and_idempotent_receipt(tmp_path):
    """Simulate owner callback in one transaction; B writer integration pending."""
    path = tmp_path / "food-authority-fixture.db"
    world, actor, stack, purchase = case()
    r = authorize_owned_food(world, actor, "eat-1", stack, purchase)
    world.simulation_time = r.due_at
    with sqlite3.connect(path) as c:
        c.execute("CREATE TABLE food (stack_id TEXT PRIMARY KEY, units INTEGER NOT NULL)")
        c.execute("CREATE TABLE body (actor_id TEXT PRIMARY KEY, state_json TEXT NOT NULL)")
        c.execute("CREATE TABLE receipt (action_id TEXT PRIMARY KEY, payload TEXT NOT NULL)")
        c.execute("INSERT INTO food VALUES (?,?)", (stack.stack_id, 2))
        c.execute("INSERT INTO body VALUES (?,?)", (actor.character_id, actor.model_dump_json()))

    def run(*, fault=False):
        with sqlite3.connect(path) as c:
            c.execute("BEGIN IMMEDIATE")
            prior = c.execute("SELECT payload FROM receipt WHERE action_id=?", (r.action_id,)).fetchone()
            if prior:
                return json.loads(prior[0])
            start = c.execute("SELECT units FROM food WHERE stack_id=?", (r.stack_id,)).fetchone()[0]
            assert start >= 1
            c.execute("UPDATE food SET units=units-1 WHERE stack_id=?", (r.stack_id,))
            candidate = CharacterState.model_validate_json(
                c.execute("SELECT state_json FROM body WHERE actor_id=?", (r.actor_id,)).fetchone()[0])
            PhysicalTimeEngineV1().advance(candidate.body, PhysicalTimeCarryV1(), r.duration_seconds)
            result = complete_owned_food(world, candidate, r, debit(r, before=start, after=start-1), [r])
            c.execute("UPDATE body SET state_json=? WHERE actor_id=?",
                      (candidate.model_dump_json(), r.actor_id))
            payload = result.model_dump(mode="json")
            c.execute("INSERT INTO receipt VALUES(?,?)", (r.action_id, json.dumps(payload)))
            if fault:
                raise sqlite3.IntegrityError("injected-after-food-body-and-receipt")
            return payload

    with pytest.raises(sqlite3.IntegrityError, match="injected"):
        run(fault=True)
    with sqlite3.connect(path) as c:
        assert c.execute("SELECT units FROM food").fetchone()[0] == 2
        assert c.execute("SELECT COUNT(*) FROM receipt").fetchone()[0] == 0
        saved = CharacterState.model_validate_json(c.execute("SELECT state_json FROM body").fetchone()[0])
        assert saved.body.hunger == 0.8
    committed = run()
    replay = run()
    assert replay == committed
    with sqlite3.connect(path) as c:
        assert c.execute("SELECT units FROM food").fetchone()[0] == 1
        assert c.execute("SELECT COUNT(*) FROM receipt").fetchone()[0] == 1
        saved = CharacterState.model_validate_json(c.execute("SELECT state_json FROM body").fetchone()[0])
        assert saved.body.hunger == pytest.approx(0.8 + 0.015 - 0.55)
    assert actor.body.hunger == 0.8 and stack.quantity == 2


def test_core_production_b_still_blocks_unsigned_eat(tmp_path):
    """Do not enable Core's eat gate before Economist owner callback exists."""
    from app.simulation.resident_activity_lifecycle import (
        ActivityStartV1, ActivityBlocked,
    )
    from test_core_biology_integration_v1 import integration
    store, world, people, core = integration(tmp_path)
    person = people[0]
    with pytest.raises(ActivityBlocked, match="Unsupported paid or physical"):
        core.start(ActivityStartV1(
            world.world_id, "unsourced:eat", person.character_id, "eat",
            world.simulation_time, 1800), world, people)
    assert store.load_character(person.character_id) == person

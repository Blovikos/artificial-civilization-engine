"""Independent Issue #219 re-gate: a reserved meal cannot trust corrupted paid origin.

Threat: SQL writer/corruption after a real paid food claim starts, but before
its authoritative 1800s debit. This is NOT a resident-provider SQL capability.
Owner law is not monkeypatched; only the external test fault hook is used.
"""
import json

import pytest

from app.domain.enterprise import EnterprisePurchase
from app.domain.inventory import ResourceStack
from app.simulation.b_livelihood_economy_v1 import LivelihoodEconomicError
from app.simulation.resident_activity_lifecycle import ResidentActivityLifecycleV1
from app.simulation.resident_activity_biology_v1 import BiologyPhysicalTimeAdapterV1
from app.simulation.resident_livelihood_binding_v1 import (
    BiologyLivelihoodCompletionV1, BiologyLivelihoodResourcesV1,
)
from app.simulation.resident_livelihood_dispatcher_v1 import (
    ExplicitOfflineLivelihoodFixtureV1,
)
from app.simulation.resident_activity_economy_v1 import EconomyDueV1
from app.persistence.sqlite_store import SQLiteStore
from test_qa_issue219_adversarial_gate import _facts
from test_resident_livelihood_dispatcher_v1 import (
    boundary, sourced_funded_world, upgraded,
)


@pytest.mark.parametrize("attack", (
    "purchase_json_borrows_unpaid_stack",
    "original_receipt_amount_is_forged",
    "fault_after_food_completion_sql",
))
def test_qa219_reserved_paid_meal_fails_closed_then_retries_once_after_restart(
    tmp_path, attack,
):
    """Whole-DB rollback at eat due, not just a standalone owner-source helper."""
    original, _, _ = sourced_funded_world(
        tmp_path, capital=100, competition=True)
    data, core, gateway = upgraded(tmp_path, preinstalled_data=original)
    store, world, people = data[:3]
    worker = people[1]
    policy = ExplicitOfflineLivelihoodFixtureV1

    gateway.invite(
        world, people, worker.character_id, policy(preference=("work",)))
    first = core.advance_to_next_boundary(
        boundary(world, "qa219-regate-paid-shift", 1000), world, people)
    assert first["elapsed_seconds"] == 100
    bought = gateway.invite(
        world, people, worker.character_id, policy(preference=("buy",)))
    assert bought["status"] == "active"
    sale = core.advance_to_next_boundary(
        boundary(world, "qa219-regate-real-buy", 1000), world, people)
    assert sale["elapsed_seconds"] == 300
    for i in range(2):
        core.advance_to_next_boundary(
            boundary(world, "qa219-regate-passive-" + str(i), 8 * 3600),
            world, people)
    assert worker.body.hunger >= 0.4
    started = gateway.invite(
        world, people, worker.character_id, policy(preference=("eat",)))
    assert started["status"] == "active"
    before_hunger = worker.body.hunger

    restore = None
    fake_id = None
    with store._connect() as c:
        purchase_row = c.execute(
            "SELECT purchase_id,purchase_json FROM enterprise_purchases "
            "WHERE world_id=?", (world.world_id,)).fetchone()
        assert purchase_row is not None
        purchase = EnterprisePurchase.model_validate_json(
            purchase_row["purchase_json"])
        if attack == "purchase_json_borrows_unpaid_stack":
            fake = ResourceStack(
                world_id=world.world_id,
                location_id=worker.body.location_id,
                resource_type="flour",
                name="unpaid post-reservation QA219 stock",
                quantity=1, unit="units",
                owner_character_id=worker.character_id, is_carried=True,
                created_at=world.simulation_time,
                updated_at=world.simulation_time,
            )
            fake_id = fake.stack_id
            c.execute(
                "INSERT INTO resource_stacks "
                "(stack_id,world_id,location_id,owner_character_id,is_carried,"
                "resource_type,quantity,stack_json) VALUES(?,?,?,?,?,?,?,?)",
                (fake.stack_id, fake.world_id, fake.location_id,
                 fake.owner_character_id, 1, fake.resource_type,
                 fake.quantity, fake.model_dump_json()))
            c.execute(
                "UPDATE enterprise_purchases SET purchase_json=? "
                "WHERE purchase_id=?",
                (purchase.model_copy(update={
                    "received_stack_id": fake.stack_id,
                }).model_dump_json(), purchase.purchase_id))
            restore = (
                "UPDATE enterprise_purchases SET purchase_json=? "
                "WHERE purchase_id=?",
                (purchase_row["purchase_json"], purchase.purchase_id),
            )
        elif attack == "original_receipt_amount_is_forged":
            row = c.execute(
                "SELECT receipt_json FROM economy_b_purchase_receipts_v1 "
                "WHERE world_id=? AND action_id=?",
                (world.world_id, bought["action_id"])).fetchone()
            assert row is not None
            modified = json.loads(row["receipt_json"])
            modified["amount_minor"] += 1
            c.execute(
                "UPDATE economy_b_purchase_receipts_v1 SET receipt_json=? "
                "WHERE world_id=? AND action_id=?",
                (json.dumps(modified), world.world_id, bought["action_id"]))
            restore = (
                "UPDATE economy_b_purchase_receipts_v1 SET receipt_json=? "
                "WHERE world_id=? AND action_id=?",
                (row["receipt_json"], world.world_id, bought["action_id"]),
            )

    def inject(at):
        if at == "after_biology_completion_sql":
            raise RuntimeError("qa219-regate-injected-after-food-debit")

    if attack == "fault_after_food_completion_sql":
        core.fault = inject
    before_failed_due = _facts(store, world, people)
    due = boundary(world, "qa219-regate-eat-due-" + attack, 3600)
    expected = (
        RuntimeError if attack == "fault_after_food_completion_sql"
        else LivelihoodEconomicError
    )
    with pytest.raises(expected):
        core.advance_to_next_boundary(due, world, people)
    assert _facts(store, world, people) == before_failed_due
    assert worker.body.hunger == before_hunger

    core.fault = None
    if restore is not None:
        with store._connect() as c:
            c.execute(*restore)
            if fake_id is not None:
                c.execute("DELETE FROM resource_stacks WHERE stack_id=?",
                          (fake_id,))

    recovered = core.advance_to_next_boundary(due, world, people)
    assert recovered["elapsed_seconds"] == 1800
    assert len(recovered["physical_receipt_ids"]) == 12
    assert worker.body.hunger < before_hunger
    with store._connect() as c:
        assert c.execute("SELECT COUNT(*) FROM enterprise_purchases").fetchone()[0] == 1
        assert c.execute("SELECT COUNT(*) FROM economy_b_eat_debits_v1").fetchone()[0] == 1
        assert c.execute("SELECT COALESCE(SUM(amount_minor),0) "
                         "FROM economic_ledger_entries").fetchone()[0] == 0
        assert c.execute("SELECT COUNT(*) FROM resource_stacks WHERE stack_id=?",
                         (purchase.received_stack_id,)).fetchone()[0] == 0

    finished = _facts(store, world, people)
    assert core.advance_to_next_boundary(due, world, people) == recovered
    assert _facts(store, world, people) == finished

    # Cross-process semantics: reload every real resident before replay.
    reopened = SQLiteStore(store.database_path)
    loaded_world = reopened.load_world(world.world_id)
    loaded_people = [reopened.load_character(p.character_id) for p in people]
    restarted = ResidentActivityLifecycleV1(
        reopened, BiologyLivelihoodResourcesV1(),
        BiologyPhysicalTimeAdapterV1(), EconomyDueV1(reopened),
        BiologyLivelihoodCompletionV1(reopened, manager_fee_minor=100),
    )
    assert restarted.advance_to_next_boundary(
        due, loaded_world, loaded_people) == recovered
    assert _facts(reopened, loaded_world, loaded_people) == finished

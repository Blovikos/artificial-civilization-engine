"""Independent QA #189: event-provenance tamper must not redirect manager pay.

Regression runs on Core #192 @ a6b43670206a5859b32f4ceab5af3ba17452fdd7.
Only the JSON actor on an existing persisted production-start event is forged;
the event's SQL identity, order, genuine work, 12 bodies, balances and
two-legged payroll are otherwise left to the actual one-writer lifecycle.
No domain code or existing tests are changed.
"""
import json

from app.domain.models import WorldEvent, EventType
from app.domain.organization import OrganizationRole
from test_core_economy_integration_v1 import funded_world, paid_start, boundary


def test_forged_production_starter_json_cannot_redirect_real_manager_fee(tmp_path):
    (store, world, people, core, econ, orgs, org, labor, contract,
     order, worker_wallet, founder_wallet, finance, loan) = funded_world(
        tmp_path, capital=200, manager_fee=20)
    founder, worker, outsider = people[:3]
    # A second *legitimate* manager must not be able to claim the founder's
    # actual production-start decision solely through a corrupted event JSON.
    orgs.add_member(
        org.organization_id, founder.character_id, outsider.character_id,
        OrganizationRole.MANAGER, world.simulation_time)
    with store._connect() as c:
        c.execute("BEGIN IMMEDIATE")
        rows = c.execute(
            """SELECT event_id,world_id,occurred_at,event_type,event_json
               FROM world_events WHERE world_id=? AND event_type=?""",
            (world.world_id, EventType.ORGANIZATION_PRODUCTION_STARTED.value),
        ).fetchall()
        matching = [
            row for row in rows if
            WorldEvent.model_validate_json(row["event_json"]).payload.get("order_id")
            == order.order_id
        ]
        assert len(matching) == 1
        event_row = matching[0]
        original = WorldEvent.model_validate_json(event_row["event_json"])
        assert original.actor_character_id == founder.character_id
        forged = original.model_copy(update={"actor_character_id": outsider.character_id})
        assert forged.event_id == event_row["event_id"]
        assert forged.event_type == EventType.ORGANIZATION_PRODUCTION_STARTED
        assert forged.world_id == world.world_id
        assert forged.payload == original.payload
        # Deliberately change only the JSON actor: no valid action or management
        # decision and no SQL order/contract/wage/treasury manipulation.
        c.execute(
            "UPDATE world_events SET event_json=? WHERE event_id=?",
            (forged.model_dump_json(), event_row["event_id"]))
    core.start(paid_start(world, worker, contract, order), world, people)
    receipt = core.advance_to_next_boundary(
        boundary(world, "qa-tampered-starter"), world, people)
    assert receipt["elapsed_seconds"] == 100
    assert len(receipt["physical_receipt_ids"]) == 12
    with store._connect() as c:
        fee_row = c.execute(
            "SELECT manager_id, outcome_json FROM verified_manager_fee_results_v1 WHERE order_id=?",
            (order.order_id,)).fetchone()
        assert fee_row is not None
        fee = json.loads(fee_row["outcome_json"])
        outsider_balance = c.execute(
            """SELECT balance_minor FROM economic_accounts
               WHERE world_id=? AND account_type='character' AND owner_id=? AND currency='RUB'""",
            (world.world_id, outsider.character_id)).fetchone()[0]
        real_founder_balance = c.execute(
            "SELECT balance_minor FROM economic_accounts WHERE account_id=?",
            (founder_wallet.account_id,)).fetchone()[0]
        work_count = c.execute(
            "SELECT COUNT(*) FROM work_records WHERE idempotency_key='real-work'",
        ).fetchone()[0]
        paid_receipt = json.loads(c.execute(
            "SELECT receipt_json FROM core_activity_paid_receipts_v1 WHERE action_id='real-work'",
        ).fetchone()[0])
        wage_legs = c.execute(
            "SELECT COUNT(*) FROM economic_ledger_entries WHERE transaction_id=?",
            (paid_receipt["transaction_id"],),
        ).fetchone()[0]
    assert work_count == 1 and wage_legs == 2
    assert econ.get_account(worker_wallet.account_id).balance_minor == 100
    assert outsider_balance == 0, (
        "P1 manager-fee recipient hijacked via event_json alone: "
        f"forged manager={fee_row['manager_id']}, paid={fee['paid']}, "
        f"outsider wallet={outsider_balance}, original starter wallet={real_founder_balance}"
    )
    assert fee_row["manager_id"] == founder.character_id

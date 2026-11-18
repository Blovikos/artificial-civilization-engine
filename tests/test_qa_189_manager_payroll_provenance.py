"""Issue #189 independent QA negative: manager fee needs real signed paid work.

A bare payroll-attribution row must not impersonate a real paid work record or
balanced payroll ledger, even if actual production completed. No xfail/skip.
"""
import pytest

from app.simulation.manager_writer import settle_verified_manager_service_in_transaction
from test_organization_employment import enterprise


def test_manager_fee_rejects_forged_payroll_attribution_without_paid_work(tmp_path):
    (store, world, manager, worker, outsider, econ, orgs, org, employment,
     contract, order, wallet) = enterprise(tmp_path, funded=100)
    manager_wallet = econ.create_wallet(world.world_id, manager.character_id, "RUB")
    with store._connect() as c:
        c.execute("BEGIN IMMEDIATE")
        completed, contribution = orgs.contribute_labor_in_transaction(
            c, order.order_id, worker.character_id, 100, world.simulation_time,
            "qa-real-unpaid-contribution", paid_wage_minor=0,
        )
        assert completed.status.value == "completed"
        # Corrupt only the bookkeeping attribution, not the contract, work
        # record, ledger or actual balances. This row is NOT a payroll receipt.
        c.execute(
            """INSERT INTO production_payroll_attributions
               (work_record_id,world_id,organization_id,order_id,contribution_id,paid_minor)
               VALUES(?,?,?,?,?,?)""",
            ("qa-nonexistent-payroll", world.world_id, org.organization_id,
             order.order_id, contribution.contribution_id, 100),
        )
        assert c.execute(
            "SELECT COUNT(*) FROM work_records WHERE work_record_id='qa-nonexistent-payroll'"
        ).fetchone()[0] == 0
        before_treasury = c.execute(
            "SELECT balance_minor FROM economic_accounts WHERE account_id=?",
            (org.treasury_account_id,),
        ).fetchone()[0]
        result = settle_verified_manager_service_in_transaction(
            store, c, order_id=order.order_id,
            manager_id=manager.character_id,
            occurred_at=world.simulation_time, fee_minor=20,
        )
        after_treasury = c.execute(
            "SELECT balance_minor FROM economic_accounts WHERE account_id=?",
            (org.treasury_account_id,),
        ).fetchone()[0]
        if result.paid:
            assert before_treasury - after_treasury == 20
            assert c.execute(
                "SELECT COUNT(*) FROM economic_ledger_entries WHERE transaction_id=?",
                (result.transaction_id,),
            ).fetchone()[0] == 2
            pytest.fail(
                "manager fee paid from real treasury using only forged "
                "production_payroll_attributions with no work record"
            )
        assert result.reason == "unverified_paid_labor"
        assert before_treasury == after_treasury

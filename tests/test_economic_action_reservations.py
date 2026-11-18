"""#186: owner cash/stock claims and one-writer settlement negatives."""
from datetime import timedelta
import sqlite3

import pytest

from app.domain.organization import OrganizationRole
from app.domain.finance import LoanStatus
from app.simulation.economic_reservations import (
    ActionReservationError, MaterialClaim, available_cash_in_transaction,
    release_action_claim_in_transaction, reserve_paid_action_in_transaction,
    reserve_paid_actions_batch_in_transaction,
)
from app.simulation.employment import record_work_in_transaction
from app.simulation.enterprise import EnterpriseEngine, EnterpriseError
from app.simulation.finance import EnterpriseFinanceEngine
from app.simulation.manager_writer import settle_verified_manager_service_in_transaction
from test_organization_employment import enterprise
from test_employment import setup_labor


def _params(world, contract, *, action="a1", fingerprint="fp", materials=()):
    return dict(world_id=world.world_id,action_id=action,
                fingerprint=fingerprint,contract_id=contract.contract_id,
                worker_id=contract.worker_character_id,
                starts_at=world.simulation_time,duration_seconds=100,
                materials=materials)


def test_reserved_work_cash_survives_restart_and_blocks_every_debit(tmp_path):
    store,world,manager,worker,outsider,econ,orgs,org,employment,contract,order,wallet=enterprise(tmp_path,funded=100)
    with store._connect() as c:
        c.execute("BEGIN IMMEDIATE")
        first=reserve_paid_action_in_transaction(c,**_params(world,contract))
        assert first.amount_minor==100
        assert available_cash_in_transaction(c,world.world_id,org.treasury_account_id)==0
        assert reserve_paid_action_in_transaction(c,**_params(world,contract))==first
        with pytest.raises(ActionReservationError,match="changed"):
            reserve_paid_action_in_transaction(c,**_params(world,contract,fingerprint="forged"))
    # Another SQLite connection/process cannot spend the encumbered wage.
    system=econ.create_system_account(world.world_id,"expense","RUB")
    with pytest.raises(Exception,match="reserved|Insufficient"):
        econ._transfer(world.world_id,org.treasury_account_id,system.account_id,
            1,"expense-a","enterprise_operating_expense",world.simulation_time)
    with pytest.raises(EnterpriseError,match="unreserved"):
        EnterpriseEngine(store).pay_expense(org.organization_id,manager.character_id,
            system.account_id,1,"expense",world.simulation_time,"expense-one")
    with store._connect() as c:
        c.execute("BEGIN IMMEDIATE")
        assert available_cash_in_transaction(c,world.world_id,org.treasury_account_id)==0
        with pytest.raises(ActionReservationError,match="Insufficient"):
            reserve_paid_action_in_transaction(c,**_params(world,contract,action="a2"))
        release_action_claim_in_transaction(c,world_id=world.world_id,action_id="a1",
            fingerprint="fp",outcome="cancel",at=world.simulation_time)
        assert available_cash_in_transaction(c,world.world_id,org.treasury_account_id)==100
    assert econ.get_account(org.treasury_account_id).balance_minor==100
    with store._connect() as c:
        assert c.execute("SELECT COUNT(*) FROM economic_transactions WHERE idempotency_key='payroll:a1'").fetchone()[0]==0


def test_paid_work_manager_and_exact_time_loan_due_are_one_writer(tmp_path):
    (store,world,manager,worker,outsider,econ,orgs,org,employment,
     contract,order,wallet)=enterprise(tmp_path,funded=0)
    end=world.simulation_time+timedelta(seconds=100)
    # Exact 100 available comes from an actual third-party loan, not new cash.
    lender=orgs.create_organization(world.world_id,"outsider","Lender","RUB",
                                    occurred_at=world.simulation_time)
    system=econ.create_system_account(world.world_id,"loan-capital","RUB")
    econ._transfer(world.world_id,system.account_id,lender.treasury_account_id,
        100,"lender-capital","system_funding",world.simulation_time)
    finance=EnterpriseFinanceEngine(store,EnterpriseEngine(store))
    loan=finance.offer(lender.organization_id,"outsider",org.organization_id,
        100,100,100,86400,1,end-timedelta(seconds=1),end,world.simulation_time,"tied-loan")
    finance.accept(loan.loan_id,"manager",world.simulation_time)
    manager_wallet=econ.create_wallet(world.world_id,"manager","RUB")
    with store._connect() as c:
        c.execute("BEGIN IMMEDIATE")
        reserve_paid_action_in_transaction(c,**_params(world,contract))
    # In Core B, clock/body CAS precedes completion; simulate only the *economic*
    # writer order here, do not claim a full 12-body Core integration.
    world.simulation_time=end
    store.save_world(world)
    with store._connect() as c:
        c.execute("BEGIN IMMEDIATE")
        record=record_work_in_transaction(
            store,c,contract.contract_id,worker.character_id,100,end,"a1",
            reservation_action_id="a1",reservation_fingerprint="fp")
        produced,contribution=orgs.contribute_labor_in_transaction(
            c,order.order_id,worker.character_id,100,end,"physical:a1",
            paid_wage_minor=record.wage_paid_minor)
        c.execute("""INSERT INTO production_payroll_attributions
            VALUES(?,?,?,?,?,?)""",
            (record.work_record_id,world.world_id,org.organization_id,
             order.order_id,contribution.contribution_id,record.wage_paid_minor))
        manager_receipt=settle_verified_manager_service_in_transaction(
            store,c,order_id=order.order_id,manager_id=manager.character_id,
            occurred_at=end,fee_minor=100)
        assert not manager_receipt.paid
        assert manager_receipt.reason=="insufficient_unreserved_cash"
        due=finance.advance_world(world.world_id,end,_connection=c)
        assert due[0].status==LoanStatus.DEFAULTED
        release_action_claim_in_transaction(c,world_id=world.world_id,action_id="a1",
            fingerprint="fp",outcome="complete",at=end)
    assert econ.get_account(org.treasury_account_id).balance_minor==0
    assert econ.get_account(wallet.account_id).balance_minor==100
    assert econ.get_account(lender.treasury_account_id).balance_minor==0
    assert econ.get_account(manager_wallet.account_id).balance_minor==0
    assert finance.get(loan.loan_id).outstanding_minor==100
    assert orgs.get_order(order.order_id).status.value=="completed"
    assert sum(s.quantity for s in orgs.list_resources(org.organization_id)
               if s.resource_type=="flour")==8
    with store._connect() as c:
        legs=c.execute("""SELECT amount_minor FROM economic_ledger_entries
            WHERE transaction_id=?""",(record.transaction_id,)).fetchall()
        assert sorted(x["amount_minor"] for x in legs)==[-100,100]
        assert c.execute("SELECT COUNT(*) FROM work_records WHERE idempotency_key='a1'").fetchone()[0]==1
        assert c.execute("SELECT COUNT(*) FROM verified_manager_fee_results_v1 WHERE order_id=?",
                         (order.order_id,)).fetchone()[0]==1
        replay=settle_verified_manager_service_in_transaction(
            store,c,order_id=order.order_id,manager_id=manager.character_id,
            occurred_at=end,fee_minor=100)
        assert replay==manager_receipt


def test_one_start_per_100_deterministic_batch_and_changed_fingerprint(tmp_path):
    (store,world,manager,worker,unskilled,econ,employment,
     employer_wallet,worker_wallet,unskilled_wallet,now)=setup_labor(tmp_path)
    system=econ.create_system_account(world.world_id,"reserve-rest","RUB")
    econ._transfer(world.world_id,employer_wallet.account_id,system.account_id,
        99900,"funds-spent","enterprise_operating_expense",now)
    job=employment.post_job(world,manager.character_id,employer_wallet.account_id,
        "Two workers",3600,"RUB",positions=2)
    contracts=[]
    for w in (worker,unskilled):
        application=employment.apply(world.world_id,w.character_id,job.job_id,now)
        contracts.append(employment.decide_application(
            application.application_id,manager.character_id,True,now))
    requests=tuple(_params(world,c,action="a-"+c.worker_character_id) for c in contracts)
    with store._connect() as c:
        c.execute("BEGIN IMMEDIATE")
        assigned=reserve_paid_actions_batch_in_transaction(
            c,starts=(requests[0],requests[1]))
        assert [x is not None for x in assigned]==[False,True]
        assert available_cash_in_transaction(c,world.world_id,employer_wallet.account_id)==0
        with pytest.raises(ActionReservationError,match="changed"):
            reserve_paid_action_in_transaction(c,**{**requests[1],"fingerprint":"new"})
        assert reserve_paid_action_in_transaction(c,**requests[1])==assigned[1]
    with store._connect() as c:
        c.execute("BEGIN IMMEDIATE")
        release_action_claim_in_transaction(c,world_id=world.world_id,
            action_id="a-unskilled",fingerprint="fp",outcome="cancel",at=now)
        assert available_cash_in_transaction(c,world.world_id,employer_wallet.account_id)==100


def test_material_claim_prevents_double_offer_sale_mutation_and_provenance(tmp_path):
    (store,world,manager,worker,outsider,econ,orgs,org,employment,
     contract,order,wallet)=enterprise(tmp_path,funded=200)
    stack=orgs.issue_resource(org.organization_id,manager.character_id,
        order.facility_id,"grain","Grain",5,"kg","extra input",world.simulation_time)
    claim=MaterialClaim("organization",stack.stack_id,4)
    with store._connect() as c:
        c.execute("BEGIN IMMEDIATE")
        reserve_paid_action_in_transaction(c,**_params(
            world,contract,materials=(claim,)))
    market=EnterpriseEngine(store)
    with pytest.raises(EnterpriseError,match="unreserved"):
        market.post_offer(org.organization_id,manager.character_id,
                          stack.stack_id,2,1,world.simulation_time)
    with store._connect() as c:
        with pytest.raises(sqlite3.IntegrityError,match="reserved material"):
            c.execute("DELETE FROM organization_resources WHERE stack_id=?",
                      (stack.stack_id,))
        with pytest.raises(sqlite3.IntegrityError,match="reserved material"):
            c.execute("UPDATE organization_resources SET quantity=3 WHERE stack_id=?",
                      (stack.stack_id,))
        with pytest.raises(sqlite3.IntegrityError,match="reserved material"):
            c.execute("UPDATE organization_resources SET organization_id='stolen' WHERE stack_id=?",
                      (stack.stack_id,))
    with store._connect() as c:
        c.execute("BEGIN IMMEDIATE")
        release_action_claim_in_transaction(c,world_id=world.world_id,
            action_id="a1",fingerprint="fp",outcome="cancel",at=world.simulation_time)
    assert market.post_offer(org.organization_id,manager.character_id,
                             stack.stack_id,5,1,world.simulation_time).quantity==5


def test_sql_failure_rolls_back_claim_consumption_payroll_and_events(tmp_path):
    (store,world,manager,worker,outsider,econ,orgs,org,employment,
     contract,order,wallet)=enterprise(tmp_path,funded=100)
    with store._connect() as c:
        c.execute("BEGIN IMMEDIATE")
        reserve_paid_action_in_transaction(c,**_params(world,contract))
    end=world.simulation_time+timedelta(seconds=100)
    with pytest.raises(RuntimeError,match="fault after payroll"):
        with store._connect() as c:
            c.execute("BEGIN IMMEDIATE")
            rec=record_work_in_transaction(
                store,c,contract.contract_id,worker.character_id,100,end,"a1",
                reservation_action_id="a1",reservation_fingerprint="fp")
            assert rec.wage_paid_minor==100
            raise RuntimeError("fault after payroll")
    assert econ.get_account(org.treasury_account_id).balance_minor==100
    assert econ.get_account(wallet.account_id).balance_minor==0
    assert employment.get_contract(contract.contract_id).accrued_work_seconds==0
    with store._connect() as c:
        assert c.execute("""SELECT state FROM economic_action_claims_v1
            WHERE action_id='a1'""").fetchone()["state"]=="active"
        assert c.execute("SELECT COUNT(*) FROM work_records WHERE idempotency_key='a1'").fetchone()[0]==0
    with store._connect() as c:
        c.execute("BEGIN IMMEDIATE")
        rec=record_work_in_transaction(
            store,c,contract.contract_id,worker.character_id,100,end,"a1",
            reservation_action_id="a1",reservation_fingerprint="fp")
    assert rec.wage_paid_minor==100
    assert econ.get_account(wallet.account_id).balance_minor==100


def test_foreign_account_registry_and_forged_material_rejected(tmp_path):
    (store,world,manager,worker,outsider,econ,orgs,org,employment,
     contract,order,wallet)=enterprise(tmp_path,funded=100)
    with store._connect() as c:
        c.execute("BEGIN IMMEDIATE")
        with pytest.raises(ActionReservationError,match="Foreign|No signed"):
            reserve_paid_action_in_transaction(c,**{**_params(world,contract),
                 "world_id":"alien"})
        with pytest.raises(ActionReservationError,match="stock"):
            reserve_paid_action_in_transaction(c,**_params(
                world,contract,materials=(MaterialClaim("organization","fake",1),)))
    with store._connect() as c:
        assert c.execute("SELECT COUNT(*) FROM economic_action_claims_v1").fetchone()[0]==0


def test_200_treasury_pays_worker_and_verified_manager_once_in_same_writer(tmp_path):
    (store,world,manager,worker,outsider,econ,orgs,org,employment,
     contract,order,wallet)=enterprise(tmp_path,funded=200)
    manager_wallet=econ.create_wallet(world.world_id,manager.character_id,"RUB")
    end=world.simulation_time+timedelta(seconds=100)
    with store._connect() as c:
        c.execute("BEGIN IMMEDIATE")
        reserved=reserve_paid_action_in_transaction(c,**_params(world,contract))
        assert reserved.amount_minor==100
    with store._connect() as c:
        c.execute("BEGIN IMMEDIATE")
        work=record_work_in_transaction(
            store,c,contract.contract_id,worker.character_id,100,end,"a1",
            reservation_action_id="a1",reservation_fingerprint="fp")
        completed,contribution=orgs.contribute_labor_in_transaction(
            c,order.order_id,worker.character_id,100,end,"physical:a1",
            paid_wage_minor=work.wage_paid_minor)
        c.execute("""INSERT INTO production_payroll_attributions VALUES(?,?,?,?,?,?)""",
            (work.work_record_id,world.world_id,org.organization_id,
             order.order_id,contribution.contribution_id,work.wage_paid_minor))
        fee=settle_verified_manager_service_in_transaction(
            store,c,order_id=order.order_id,manager_id=manager.character_id,
            occurred_at=end,fee_minor=100)
        assert fee.paid and fee.transaction_id and fee.reason is None
        release_action_claim_in_transaction(c,world_id=world.world_id,action_id="a1",
            fingerprint="fp",outcome="complete",at=end)
    assert econ.get_account(org.treasury_account_id).balance_minor==0
    assert econ.get_account(wallet.account_id).balance_minor==100
    assert econ.get_account(manager_wallet.account_id).balance_minor==100
    assert orgs.get_order(order.order_id).status.value=="completed"
    with store._connect() as c:
        a=settle_verified_manager_service_in_transaction(
            store,c,order_id=order.order_id,manager_id=manager.character_id,
            occurred_at=end,fee_minor=100)
        assert a==fee
        assert c.execute("SELECT COUNT(*) FROM economic_ledger_entries WHERE transaction_id=?",
                         (fee.transaction_id,)).fetchone()[0]==2
        assert c.execute("SELECT COUNT(*) FROM economic_ledger_entries WHERE transaction_id=?",
                         (work.transaction_id,)).fetchone()[0]==2
        assert c.execute("""SELECT COALESCE(SUM(amount_minor),0) FROM economic_ledger_entries
                            WHERE transaction_id IN (?,?)""",
                         (fee.transaction_id,work.transaction_id)).fetchone()[0]==0

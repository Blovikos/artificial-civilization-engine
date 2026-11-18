"""Economist #186: signed payroll/contract/local material admission negatives."""
from datetime import timedelta
import sqlite3

import pytest

from app.domain.models import Location
from app.domain.inventory import ResourceStack
from app.simulation.economic_reservations import (
    ActionReservationError, MaterialClaim, reserve_paid_action_in_transaction,
)
from app.simulation.employment import record_work_in_transaction
from app.simulation.manager_writer import settle_verified_manager_service_in_transaction
from test_organization_employment import enterprise


def _params(world, contract, **extra):
    return dict(world_id=world.world_id,action_id="action",fingerprint="f",
                contract_id=contract.contract_id,
                worker_id=contract.worker_character_id,
                starts_at=world.simulation_time,duration_seconds=100,**extra)


@pytest.mark.parametrize("field,value", [
    ("worker_character_id","outsider"),
    ("status","terminated"),
    ("world_id","another-world"),
    ("employer_character_id","outsider"),
    ("job_id","forged-job"),
])
def test_paid_start_denies_sql_json_contract_forgery(tmp_path, field, value):
    (store,world,manager,worker,outsider,econ,orgs,org,employment,
     contract,order,wallet)=enterprise(tmp_path,funded=200)
    with store._connect() as c:
        c.execute("BEGIN IMMEDIATE")
        c.execute(f"UPDATE employment_contracts SET {field}=? WHERE contract_id=?",
                  (value,contract.contract_id))
        with pytest.raises(ActionReservationError,match="SQL/JSON|No signed contract"):
            reserve_paid_action_in_transaction(c,**_params(world,contract))
        assert c.execute("SELECT COUNT(*) FROM economic_action_claims_v1").fetchone()[0]==0
    assert econ.get_account(org.treasury_account_id).balance_minor==200


@pytest.mark.parametrize("field,value", [
    ("location_id","remote"),
    ("world_id","another-world"),
    ("status","open"),
])
def test_paid_start_denies_job_provenance_forgery(tmp_path,field,value):
    (store,world,manager,worker,outsider,econ,orgs,org,employment,
     contract,order,wallet)=enterprise(tmp_path,funded=200)
    with store._connect() as c:
        c.execute("BEGIN IMMEDIATE")
        c.execute(f"UPDATE job_postings SET {field}=? WHERE job_id=?",
                  (value,contract.job_id))
        with pytest.raises(ActionReservationError,match="job/contract|SQL/JSON"):
            reserve_paid_action_in_transaction(c,**_params(world,contract))
        assert c.execute("SELECT COUNT(*) FROM economic_action_claims_v1").fetchone()[0]==0


def test_reserved_settlement_rechecks_contract_registry(tmp_path):
    (store,world,manager,worker,outsider,econ,orgs,org,employment,
     contract,order,wallet)=enterprise(tmp_path,funded=100)
    with store._connect() as c:
        c.execute("BEGIN IMMEDIATE")
        reserve_paid_action_in_transaction(c,**_params(world,contract))
    end=world.simulation_time+timedelta(seconds=100)
    with store._connect() as c:
        c.execute("BEGIN IMMEDIATE")
        c.execute("UPDATE employment_contracts SET status='terminated' WHERE contract_id=?",
                  (contract.contract_id,))
        with pytest.raises(ActionReservationError,match="SQL/JSON"):
            record_work_in_transaction(store,c,contract.contract_id,worker.character_id,
                100,end,"action",reservation_action_id="action",reservation_fingerprint="f")
        assert c.execute("SELECT COUNT(*) FROM work_records").fetchone()[0]==0
        assert c.execute("SELECT state FROM economic_action_claims_v1 WHERE action_id='action'").fetchone()[0]=="active"
    assert econ.get_account(wallet.account_id).balance_minor==0


def test_local_material_and_immutable_claim_replay(tmp_path):
    (store,world,manager,worker,outsider,econ,orgs,org,employment,
     contract,order,wallet)=enterprise(tmp_path,funded=200)
    world.locations["remote"]=Location(location_id="remote",name="Remote")
    store.save_world(world)
    distant=orgs.register_facility(org.organization_id,manager.character_id,
        "remote","Remote shed","storage",occurred_at=world.simulation_time)
    remote=orgs.issue_resource(org.organization_id,manager.character_id,
        distant.facility_id,"grain","Grain",5,"kg","Remote stock",world.simulation_time)
    local=orgs.issue_resource(org.organization_id,manager.character_id,
        order.facility_id,"grain","Grain",5,"kg","Local unencumbered stock",world.simulation_time)
    with store._connect() as c:
        c.execute("BEGIN IMMEDIATE")
        with pytest.raises(ActionReservationError,match="workplace"):
            reserve_paid_action_in_transaction(c,**_params(world,contract,
                materials=(MaterialClaim("organization",remote.stack_id,1),)))
        reserved=reserve_paid_action_in_transaction(c,**_params(world,contract,
            materials=(MaterialClaim("organization",local.stack_id,2),)))
        assert reserved.amount_minor==100
        with pytest.raises(ActionReservationError,match="material terms"):
            reserve_paid_action_in_transaction(c,**_params(world,contract,
                materials=(MaterialClaim("organization",local.stack_id,1),)))
        assert c.execute("SELECT COUNT(*) FROM economic_action_materials_v1").fetchone()[0]==1
    with store._connect() as c:
        assert c.execute("SELECT state FROM economic_action_claims_v1 WHERE action_id='action'").fetchone()[0]=="active"


def test_manager_fee_denies_attribution_without_balanced_payroll(tmp_path):
    (store,world,manager,worker,outsider,econ,orgs,org,employment,
     contract,order,wallet)=enterprise(tmp_path,funded=200)
    manager_wallet=econ.create_wallet(world.world_id,manager.character_id,"RUB")
    end=world.simulation_time+timedelta(seconds=100)
    with pytest.raises(RuntimeError,match="rollback intentional ledger corruption"):
        with store._connect() as c:
            c.execute("BEGIN IMMEDIATE")
            work=record_work_in_transaction(store,c,contract.contract_id,
                worker.character_id,100,end,"actual-work")
            completed,contribution=orgs.contribute_labor_in_transaction(
                c,order.order_id,worker.character_id,100,end,"production:actual-work",
                paid_wage_minor=work.wage_paid_minor)
            c.execute("""INSERT INTO production_payroll_attributions
                VALUES(?,?,?,?,?,?)""",(work.work_record_id,world.world_id,
                org.organization_id,order.order_id,contribution.contribution_id,
                work.wage_paid_minor))
            c.execute("DELETE FROM economic_ledger_entries WHERE transaction_id=? AND amount_minor>0",
                      (work.transaction_id,))
            result=settle_verified_manager_service_in_transaction(store,c,
                order_id=order.order_id,manager_id=manager.character_id,
                occurred_at=end,fee_minor=20)
            assert not result.paid and result.reason=="unverified_paid_labor"
            assert c.execute("SELECT COUNT(*) FROM verified_manager_fee_results_v1").fetchone()[0]==1
            raise RuntimeError("rollback intentional ledger corruption")
    assert econ.get_account(org.treasury_account_id).balance_minor==200
    assert econ.get_account(wallet.account_id).balance_minor==0
    assert econ.get_account(manager_wallet.account_id).balance_minor==0
    with store._connect() as c:
        # The fee-results table itself was created under BEGIN IMMEDIATE.
        # SQLite rolls its DDL back too, so an absent table is the strongest
        # possible rollback evidence; an older installed table must be empty.
        fee_table=c.execute("""SELECT 1 FROM sqlite_master
            WHERE type='table' AND name='verified_manager_fee_results_v1'""").fetchone()
        if fee_table is not None:
            assert c.execute("SELECT COUNT(*) FROM verified_manager_fee_results_v1").fetchone()[0]==0
        assert c.execute("SELECT COUNT(*) FROM work_records").fetchone()[0]==0


def test_personal_stock_locality_sql_json_and_foreign_world(tmp_path):
    (store,world,manager,worker,outsider,econ,orgs,org,employment,
     contract,order,wallet)=enterprise(tmp_path,funded=200)
    world.locations["remote"]=Location(location_id="remote",name="Remote")
    store.save_world(world)
    remote=ResourceStack(world_id=world.world_id,location_id="remote",
        owner_character_id=worker.character_id,resource_type="grain",
        name="Worker grain",quantity=5,unit="kg")
    foreign=ResourceStack(world_id="foreign-world",location_id="mill",
        owner_character_id=worker.character_id,resource_type="grain",
        name="Foreign grain",quantity=5,unit="kg")
    with store._connect() as c:
        c.execute("BEGIN IMMEDIATE")
        for item in (remote,foreign):
            c.execute("""INSERT INTO resource_stacks
                (stack_id,world_id,location_id,owner_character_id,is_carried,
                 resource_type,quantity,stack_json) VALUES(?,?,?,?,?,?,?,?)""",
                (item.stack_id,item.world_id,item.location_id,
                 item.owner_character_id,int(item.is_carried),
                 item.resource_type,item.quantity,item.model_dump_json()))
        with pytest.raises(ActionReservationError,match="workplace"):
            reserve_paid_action_in_transaction(c,**_params(world,contract,
                materials=(MaterialClaim("personal",remote.stack_id,2),)))
        with pytest.raises(ActionReservationError,match="stock"):
            reserve_paid_action_in_transaction(c,**_params(world,contract,
                materials=(MaterialClaim("personal",foreign.stack_id,2),)))
        c.execute("UPDATE resource_stacks SET location_id='mill' WHERE stack_id=?",
                  (remote.stack_id,))
        with pytest.raises(ActionReservationError,match="SQL/JSON"):
            reserve_paid_action_in_transaction(c,**_params(world,contract,
                materials=(MaterialClaim("personal",remote.stack_id,2),)))
        valid=remote.model_copy(update={"location_id":"mill"})
        c.execute("UPDATE resource_stacks SET stack_json=? WHERE stack_id=?",
                  (valid.model_dump_json(),remote.stack_id))
        receipt=reserve_paid_action_in_transaction(c,**_params(world,contract,
            materials=(MaterialClaim("personal",remote.stack_id,2),)))
        assert receipt.amount_minor==100
        assert c.execute("SELECT state FROM economic_action_claims_v1 WHERE action_id='action'").fetchone()[0]=="active"

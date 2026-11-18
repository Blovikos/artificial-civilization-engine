"""#178: real Core + Biology #183 + Economist #188 one-writer negative probes.

All work is signed and paid, all physical time affects twelve persisted actors.
No fake wage/output, no extra supply, no RC3 cohort.
"""
from dataclasses import replace
from datetime import timedelta

import pytest

from app.domain.production import ProductionRecipe, ResourceRequirement
from app.domain.finance import LoanStatus
from app.domain.organization import OrganizationRole, OrganizationProductionStatus
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.economy import EconomicEngine
from app.simulation.enterprise import EnterpriseEngine
from app.simulation.employment import EmploymentEngine
from app.simulation.finance import EnterpriseFinanceEngine
from app.simulation.organizations import OrganizationEngine
from app.simulation.resident_activity_biology_v1 import BiologyPhysicalTimeAdapterV1
from app.simulation.resident_activity_economy_v1 import (
    BiologyEconomyCompletionV1, BiologyEconomyResourcesV1, EconomyDueV1,
)
from app.simulation.resident_activity_lifecycle import (
    ActivityStartV1, ActivityBoundaryV1, ActivityTerminalV1, ActivityBlocked,
    PaidWorkTermsV1, ResidentActivityLifecycleV1,
    LIFECYCLE_PROPERTY, PHYSICAL_PROPERTY, RESOURCE_PROPERTY, DUE_PROPERTY,
)
from test_strict_study_clock import _case
from test_resident_activity_lifecycle import bodies


def funded_world(tmp_path, *, capital=100, credit_due=False, manager_fee=100, fault=None):
    store, world, people, _ = _case(tmp_path)
    world.simulation_time = world.simulation_time.replace(hour=6)
    manager, worker, outsider = people[:3]
    worker.skills["milling"] = 0.8
    store.save_character(worker)
    store.save_world(world)
    econ = EconomicEngine(store)
    orgs = OrganizationEngine(store)
    mwallet = econ.create_wallet(world.world_id, manager.character_id, "RUB")
    worker_wallet = econ.create_wallet(world.world_id, worker.character_id, "RUB")
    econ.create_wallet(world.world_id, outsider.character_id, "RUB")
    org = orgs.create_organization(
        world.world_id, manager.character_id, "Mill", "RUB",
        occurred_at=world.simulation_time)
    orgs.add_member(org.organization_id, manager.character_id,
                    worker.character_id, OrganizationRole.WORKER,
                    world.simulation_time)
    facility = orgs.register_facility(
        org.organization_id, manager.character_id, worker.body.location_id,
        "Actual mill", "mill", occurred_at=world.simulation_time)
    orgs.issue_resource(org.organization_id, manager.character_id,
                        facility.facility_id, "grain", "Grain", 10, "kg",
                        "opening material", world.simulation_time)
    system = econ.create_system_account(world.world_id, "real-source", "RUB")
    if capital:
        econ._transfer(world.world_id, system.account_id,
                       org.treasury_account_id, capital,
                       "capital", "system_funding", world.simulation_time)
    labor = EmploymentEngine(store, econ)
    job = labor.post_job(
        world, manager.character_id, org.treasury_account_id,
        "Miller", 3600, "RUB", required_skills={"milling": 0.5},
        employer_organization_id=org.organization_id,
        workplace_location_id=worker.body.location_id)
    application = labor.apply(world.world_id, worker.character_id,
                              job.job_id, world.simulation_time)
    contract = labor.decide_application(
        application.application_id, manager.character_id, True,
        world.simulation_time)
    recipe = ProductionRecipe(
        recipe_id="flour", name="Flour",
        inputs=[ResourceRequirement(resource_type="grain", quantity=10, unit="kg")],
        output_resource_type="flour", output_name="Flour",
        output_quantity=8, output_unit="kg",
        duration_seconds=100, required_facility_type="mill")
    order = orgs.start_production(
        org.organization_id, manager.character_id, facility.facility_id,
        recipe, required_labor_seconds=100,
        idempotency_key="b-order", occurred_at=world.simulation_time)
    finance = EnterpriseFinanceEngine(store, EnterpriseEngine(store))
    loan = None
    if credit_due:
        # Capital already present in the employer treasury must be a genuine
        # disbursed loan, NOT a second fictitious funding transfer.
        if capital:
            raise ValueError("credit fixture takes capital=0")
        lender = orgs.create_organization(
            world.world_id, outsider.character_id, "Lender", "RUB",
            occurred_at=world.simulation_time)
        econ._transfer(world.world_id, system.account_id,
                       lender.treasury_account_id, 100,
                       "lender-funded", "system_funding", world.simulation_time)
        end = world.simulation_time + timedelta(seconds=100)
        loan = finance.offer(
            lender.organization_id, outsider.character_id,
            org.organization_id, 100, 100, 100, 86400, 1,
            end-timedelta(seconds=1), end, world.simulation_time,
            "one-boundary-loan")
        finance.accept(loan.loan_id, manager.character_id, world.simulation_time)
    physics = BiologyPhysicalTimeAdapterV1()
    resources = BiologyEconomyResourcesV1()
    due = EconomyDueV1(store)
    complete = BiologyEconomyCompletionV1(
        store, manager_fee_minor=manager_fee)
    world.properties.update({
        LIFECYCLE_PROPERTY: 1,
        PHYSICAL_PROPERTY: physics.contract_version,
        RESOURCE_PROPERTY: resources.contract_version,
        DUE_PROPERTY: due.contract_version,
        "biology_finite_drink_contract": "biology.finite_drink.v1",
    })
    store.save_world(world)
    core = ResidentActivityLifecycleV1(
        store, resources, physics, due, complete,
        fixture_mode=False, fault=fault)
    core.install_schema(world)
    return (store, world, people, core, econ, orgs, org, labor, contract,
            order, worker_wallet, mwallet, finance, loan)


def paid_start(world, worker, contract, order, *, action="real-work"):
    return ActivityStartV1(
        world.world_id, action, worker.character_id, "work",
        world.simulation_time, 100,
        paid_work=PaidWorkTermsV1(contract.contract_id, order.order_id))


def boundary(world, bid):
    return ActivityBoundaryV1(
        world.world_id, bid, world.simulation_time, world.simulation_tick,
        world.simulation_time + timedelta(hours=1))


def test_real_wage_real_material_and_same_head_loan_default(tmp_path):
    (store,world,people,core,econ,orgs,org,labor,contract,
     order,wallet,manager_wallet,finance,loan) = funded_world(
         tmp_path, capital=0, credit_due=True)
    initial = [p.body.age_days for p in people]
    req = paid_start(world,people[1],contract,order)
    started = core.start(req,world,people)
    assert core.start(req,world,people) == started
    assert econ.get_account(org.treasury_account_id).balance_minor == 100
    tick = boundary(world,"wage-before-loan")
    receipt = core.advance_to_next_boundary(tick,world,people)
    assert core.advance_to_next_boundary(tick,world,people) == receipt
    assert receipt["elapsed_seconds"] == 100
    assert len(receipt["physical_receipt_ids"]) == 12
    assert receipt["completion_receipt_ids"] == ["economy:paid-work:real-work"]
    assert any("loan:" in r and "defaulted" in r for r in receipt["due_receipt_ids"])
    assert all(p.body.age_days == pytest.approx(before+100/86400)
               for p,before in zip(people,initial))
    assert all(store.load_character(p.character_id) == p for p in people)
    assert econ.get_account(org.treasury_account_id).balance_minor == 0
    assert econ.get_account(wallet.account_id).balance_minor == 100
    assert econ.get_account(manager_wallet.account_id).balance_minor == 0
    assert finance.get(loan.loan_id).status == LoanStatus.DEFAULTED
    assert finance.get(loan.loan_id).outstanding_minor == 100
    assert orgs.get_order(order.order_id).status == OrganizationProductionStatus.COMPLETED
    assert sorted((r.resource_type,r.quantity)
                  for r in orgs.list_resources(org.organization_id)) == [("flour",8)]
    with store._connect() as c:
        result = c.execute("SELECT receipt_json FROM core_activity_paid_receipts_v1").fetchone()
        assert result is not None
        import json
        data=json.loads(result["receipt_json"])
        assert data["paid_minor"] == 100
        assert data["manager_paid"] is False
        assert data["manager_reason"] == "insufficient_unreserved_cash"
        assert c.execute("SELECT COUNT(*) FROM work_records WHERE idempotency_key='real-work'").fetchone()[0] == 1
        assert c.execute("""SELECT COUNT(*) FROM economic_ledger_entries
            WHERE transaction_id=?""",(data["transaction_id"],)).fetchone()[0] == 2
    resumed=SQLiteStore(store.database_path)
    w=resumed.load_world(world.world_id)
    people_again=[resumed.load_character(p.character_id) for p in people]
    restarted=ResidentActivityLifecycleV1(
        resumed,BiologyEconomyResourcesV1(),BiologyPhysicalTimeAdapterV1(),
        EconomyDueV1(resumed),BiologyEconomyCompletionV1(
            resumed,manager_fee_minor=100), fixture_mode=False)
    assert restarted.start(req,w,people_again) == started
    assert restarted.advance_to_next_boundary(tick,w,people_again) == receipt
    with pytest.raises(ActivityBlocked,match="changed"):
        restarted.start(replace(req, duration_seconds=101),w,people_again)


def test_real_manager_compensation_paid_only_from_free_treasury(tmp_path):
    (store,world,people,core,econ,orgs,org,labor,contract,
     order,wallet,manager_wallet,finance,loan)=funded_world(tmp_path,capital=200)
    core.start(paid_start(world,people[1],contract,order),world,people)
    core.advance_to_next_boundary(boundary(world,"funded-manager"),world,people)
    assert econ.get_account(org.treasury_account_id).balance_minor==0
    assert econ.get_account(wallet.account_id).balance_minor==100
    assert econ.get_account(manager_wallet.account_id).balance_minor==100
    with store._connect() as c:
        import json
        d=json.loads(c.execute("SELECT receipt_json FROM core_activity_paid_receipts_v1").fetchone()[0])
        assert d["manager_paid"] is True and d["manager_transaction_id"]
        assert c.execute("SELECT COUNT(*) FROM verified_manager_fee_results_v1").fetchone()[0]==1


def test_cancel_after_partial_elapsed_releases_real_cash_without_wage_or_output(tmp_path):
    (store,world,people,core,econ,orgs,org,labor,contract,
     order,wallet,manager_wallet,finance,loan)=funded_world(tmp_path,capital=100)
    req=paid_start(world,people[1],contract,order)
    core.start(req,world,people)
    short=ActivityBoundaryV1(world.world_id,"half",world.simulation_time,
                              world.simulation_tick,world.simulation_time+timedelta(seconds=50))
    assert core.advance_to_next_boundary(short,world,people)["elapsed_seconds"]==50
    cancelled=ActivityTerminalV1(world.world_id,req.action_id,
                                  "cancel-real-work",world.simulation_time,"cancel")
    assert core.complete_or_cancel(cancelled,world,people)["status"]=="cancelled"
    assert core.complete_or_cancel(cancelled,world,people)["status"]=="cancelled"
    assert econ.get_account(org.treasury_account_id).balance_minor==100
    assert econ.get_account(wallet.account_id).balance_minor==0
    assert orgs.get_order(order.order_id).status==OrganizationProductionStatus.ACTIVE
    with store._connect() as c:
        assert c.execute("SELECT state FROM economic_action_claims_v1 WHERE action_id=?",
                         (req.action_id,)).fetchone()[0]=="cancelled"
        assert c.execute("SELECT COUNT(*) FROM work_records").fetchone()[0]==0
        assert c.execute("SELECT COUNT(*) FROM core_activity_paid_receipts_v1").fetchone()[0]==0


def test_fault_after_real_payroll_rolls_back_clock_bodies_stock_and_debt(tmp_path):
    def fault(stage):
        if stage=="after_biology_completion_sql":
            raise RuntimeError("after-payroll")
    (store,world,people,core,econ,orgs,org,labor,contract,
     order,wallet,manager_wallet,finance,loan)=funded_world(
         tmp_path,capital=0,credit_due=True,fault=fault)
    req=paid_start(world,people[1],contract,order)
    core.start(req,world,people)
    before_world=store.load_world(world.world_id)
    before_bodies=bodies(store,people)
    step=boundary(world,"retry-real-payroll")
    with pytest.raises(RuntimeError,match="after-payroll"):
        core.advance_to_next_boundary(step,world,people)
    assert store.load_world(world.world_id)==before_world
    assert bodies(store,people)==before_bodies
    assert econ.get_account(org.treasury_account_id).balance_minor==100
    assert econ.get_account(wallet.account_id).balance_minor==0
    assert finance.get(loan.loan_id).status==LoanStatus.ACTIVE
    assert sorted((s.resource_type,s.quantity) for s in orgs.list_resources(
        org.organization_id))==[("grain",10)]
    with store._connect() as c:
        assert c.execute("SELECT state FROM economic_action_claims_v1 WHERE action_id=?",
                         (req.action_id,)).fetchone()[0]=="active"
        assert c.execute("SELECT COUNT(*) FROM work_records").fetchone()[0]==0
        # The first manager receipt creates its table inside the same writer:
        # rollback may also remove the table, which is a *stronger* atomicity proof.
        exists = c.execute("""SELECT 1 FROM sqlite_master WHERE type='table'
            AND name='verified_manager_fee_results_v1'""").fetchone()
        if exists is not None:
            assert c.execute("SELECT COUNT(*) FROM verified_manager_fee_results_v1").fetchone()[0]==0
    restarted=ResidentActivityLifecycleV1(
        store,BiologyEconomyResourcesV1(),BiologyPhysicalTimeAdapterV1(),
        EconomyDueV1(store),BiologyEconomyCompletionV1(store,manager_fee_minor=100))
    assert restarted.advance_to_next_boundary(step,world,people)["elapsed_seconds"]==100
    assert finance.get(loan.loan_id).status==LoanStatus.DEFAULTED


def test_forged_contract_and_stale_population_fail_before_cash_escrow(tmp_path):
    (store,world,people,core,econ,orgs,org,labor,contract,
     order,wallet,manager_wallet,finance,loan)=funded_world(tmp_path,capital=100)
    wrong=replace(paid_start(world,people[1],contract,order),
                  paid_work=PaidWorkTermsV1("foreign-contract",order.order_id))
    with pytest.raises(ValueError,match="contract"):
        core.start(wrong,world,people)
    stale=list(people)
    stale[-1]=stale[-1].model_copy(deep=True)
    stale[-1].body.hunger=.6
    with pytest.raises(ActivityBlocked,match="Stale"):
        core.start(paid_start(world,people[1],contract,order),world,stale)
    with store._connect() as c:
        assert c.execute("SELECT COUNT(*) FROM economic_action_claims_v1").fetchone()[0]==0
        assert c.execute("SELECT COUNT(*) FROM core_activity_actions_v1").fetchone()[0]==0


def test_core_cash_hold_rejects_other_real_economic_debit(tmp_path):
    (store,world,people,core,econ,orgs,org,labor,contract,
     order,wallet,manager_wallet,finance,loan)=funded_world(tmp_path,capital=100)
    core.start(paid_start(world,people[1],contract,order),world,people)
    system=econ.create_system_account(world.world_id,"external-expense","RUB")
    with pytest.raises(Exception,match="reserved|Insufficient"):
        econ._transfer(world.world_id,org.treasury_account_id,system.account_id,
                       1,"double-spend","enterprise_operating_expense",world.simulation_time)
    assert econ.get_account(org.treasury_account_id).balance_minor==100
    assert econ.get_account(wallet.account_id).balance_minor==0
    with store._connect() as c:
        assert c.execute("SELECT COUNT(*) FROM economic_ledger_entries WHERE amount_minor=-1").fetchone()[0]==0


def test_restart_changed_manager_fee_fails_closed_without_pay_or_time(tmp_path):
    (store,world,people,core,econ,orgs,org,labor,contract,
     order,wallet,manager_wallet,finance,loan)=funded_world(tmp_path,capital=200,manager_fee=100)
    core.start(paid_start(world,people[1],contract,order),world,people)
    untrusted=ResidentActivityLifecycleV1(
        store,BiologyEconomyResourcesV1(),BiologyPhysicalTimeAdapterV1(),
        EconomyDueV1(store),BiologyEconomyCompletionV1(store,manager_fee_minor=20))
    before_world=store.load_world(world.world_id)
    before_bodies=bodies(store,people)
    with pytest.raises(ValueError,match="fee configuration"):
        untrusted.advance_to_next_boundary(boundary(world,"changed-owner-fee"),world,people)
    assert store.load_world(world.world_id)==before_world
    assert bodies(store,people)==before_bodies
    assert econ.get_account(wallet.account_id).balance_minor==0
    assert orgs.get_order(order.order_id).status==OrganizationProductionStatus.ACTIVE

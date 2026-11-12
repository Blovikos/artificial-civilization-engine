"""A manager's real earned funds, local consent and conservative crisis audit."""
from datetime import timedelta
import pytest

from app.simulation.manager_service_pay import VerifiedManagerServicePay,ManagerServiceError
from app.simulation.local_vacancy_response import LocalVacancyResponse
from app.simulation.labor_discipline import LaborDiscipline
from app.domain.labor import EmploymentStatus, JobStatus
from app.experiments.economic_activity import EnterpriseWorkplace
from app.experiments.renewable_economy import renewable_trial
from test_organization_employment import enterprise,work


def test_completed_order_only_and_exactly_one_real_manager_fee(tmp_path):
    store,world,manager,worker,outsider,econ,orgs,org,employment,contract,order,wallet=enterprise(tmp_path)
    personal=econ.create_wallet(world.world_id,manager.character_id,"RUB")
    salary=VerifiedManagerServicePay(store)
    with pytest.raises(ManagerServiceError,match="completed"):
        salary.pay_completed_order(order.order_id,manager.character_id,world.simulation_time)
    assert work(store,world,manager,worker,contract,order).result.accepted
    with pytest.raises(ValueError):
        salary.pay_completed_order(order.order_id,outsider.character_id,world.simulation_time)
    treasury_before=econ.get_account(org.treasury_account_id).balance_minor
    paid=salary.pay_completed_order(order.order_id,manager.character_id,world.simulation_time)
    assert paid.amount_minor==20 and paid.kind=="enterprise_operating_expense"
    assert econ.get_account(org.treasury_account_id).balance_minor==treasury_before-20
    assert econ.get_account(personal.account_id).balance_minor==20
    replay=salary.pay_completed_order(order.order_id,manager.character_id,world.simulation_time)
    assert replay.transaction_id==paid.transaction_id
    assert econ.get_account(personal.account_id).balance_minor==20
    assert econ.get_account(wallet.account_id).balance_minor==100


def test_third_strike_vacancy_can_be_filled_by_separately_volunteering_local_actor(tmp_path):
    store,world,manager,worker,outsider,econ,orgs,org,employment,contract,order,wallet=enterprise(tmp_path)
    outsider.skills["milling"]=0.8
    store.save_character(outsider)
    law=LaborDiscipline(store)
    law.schedule(contract.contract_id,manager.character_id,[0,1,2],world.simulation_time)
    for day in range(3):
        law.record_absence(contract.contract_id,worker.character_id,day,
            world.simulation_time+timedelta(days=day+1))
    assert employment.get_contract(contract.contract_id).status==EmploymentStatus.TERMINATED
    job=employment.get_job(contract.job_id)
    assert job.status==JobStatus.OPEN
    workplace=EnterpriseWorkplace(org.organization_id,manager.character_id,
        worker.character_id,order.facility_id,contract.contract_id,order.recipe)
    world.simulation_time+=timedelta(days=4)
    store.save_world(world)
    result=LocalVacancyResponse(store).run_day(world,[manager,worker,outsider],[workplace])
    assert result.applications==1 and result.hires==1
    new=result.workplaces[0]
    assert new.worker_id==outsider.character_id and new.contract_id!=contract.contract_id
    assert employment.get_contract(new.contract_id).status==EmploymentStatus.ACTIVE
    assert employment.get_job(contract.job_id).status==JobStatus.CLOSED
    assert econ.get_account(wallet.account_id).balance_minor==0


def test_coordinated_30day_has_only_earned_manager_income(tmp_path):
    result=renewable_trial(output=tmp_path/"coordinated",seed=77,days=30,
        adaptive=True,regeneration_per_day=1,individual_households=True,
        individual_work_and_harvest=True,coordinated_labor_market=True)
    assert len(result["daily"])==30 and result["money_conserved"]
    assert sum(d["paid_manager_services"] for d in result["daily"])>0
    assert sum(d["paid_manager_services"] for d in result["daily"])<=sum(
        d["work_completed"] for d in result["daily"])
    assert all(b["reconciles"] for b in result["enterprise_cash_bridges"])


def test_completed_but_unpaid_manual_labor_cannot_create_manager_income(tmp_path):
    from datetime import datetime,timezone
    store,world,manager,worker,outsider,econ,orgs,org,employment,contract,order,wallet=enterprise(tmp_path)
    personal=econ.create_wallet(world.world_id,manager.character_id,"RUB")
    orgs.contribute_labor(order.order_id,worker.character_id,100,
        world.simulation_time,"unpaid-direct-labor")
    from app.domain.organization import OrganizationProductionStatus
    assert orgs.get_order(order.order_id).status==OrganizationProductionStatus.COMPLETED
    with pytest.raises(ManagerServiceError,match="verified paid labor"):
        VerifiedManagerServicePay(store).pay_completed_order(
            order.order_id,manager.character_id,world.simulation_time)
    assert econ.get_account(personal.account_id).balance_minor==0

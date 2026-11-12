"""Dismissals open real slots; local applicants and employer independently decide."""
import pytest
from datetime import timedelta

from app.domain.labor import JobStatus, EmploymentStatus
from app.simulation.labor_discipline import LaborDiscipline
from app.simulation.local_reemployment import LocalReemployment, LocalVoluntaryReplacementPolicy
from app.simulation.employment import LaborError
from test_organization_employment import enterprise


def _dismiss(tmp_path):
    store,world,manager,worker,outsider,econ,orgs,org,employment,contract,order,wallet=enterprise(tmp_path)
    d=LaborDiscipline(store)
    d.schedule(contract.contract_id,manager.character_id,[0,1,2],world.simulation_time)
    for day in range(3):
        d.record_absence(contract.contract_id,worker.character_id,day,
                         world.simulation_time+timedelta(days=day+1))
    return store,world,manager,worker,outsider,econ,orgs,org,employment,contract,order,wallet


def test_dismissal_releases_public_slot_without_fabricating_wages(tmp_path):
    store,world,manager,worker,outsider,econ,orgs,org,employment,contract,order,wallet=_dismiss(tmp_path)
    j=employment.get_job(contract.job_id)
    assert j.status==JobStatus.OPEN and j.hired_count==0
    assert employment.get_contract(contract.contract_id).status==EmploymentStatus.TERMINATED
    assert employment.list_open_jobs(world.world_id,"mill")[0].job_id==j.job_id
    assert econ.get_account(wallet.account_id).balance_minor==0
    with pytest.raises(LaborError,match="inactive contract"):
        d=LaborDiscipline(store)
        d.record_absence(contract.contract_id,worker.character_id,9,
                         world.simulation_time+timedelta(days=10))
    assert employment.get_job(j.job_id).hired_count==0


def test_local_applicant_and_employer_can_fill_released_slot(tmp_path):
    store,world,manager,worker,outsider,econ,orgs,org,employment,contract,order,wallet=_dismiss(tmp_path)
    outsider.skills["milling"]=0.8
    store.save_character(outsider)
    hiring=LocalReemployment(store)
    result=hiring.recruit(world.world_id,manager.character_id,contract.job_id,
                          world.simulation_time+timedelta(days=4),[outsider.character_id])
    assert result.applications==1 and result.hired_worker_id==outsider.character_id
    assert result.contract_id!=contract.contract_id
    assert employment.get_job(contract.job_id).hired_count==1
    assert employment.get_job(contract.job_id).status==JobStatus.CLOSED
    assert employment.get_contract(result.contract_id).status==EmploymentStatus.ACTIVE
    # Acceptance automatically and atomically grants production membership.
    assert any(m.character_id==outsider.character_id for m in
               orgs.list_members(org.organization_id))
    assert econ.get_account(wallet.account_id).balance_minor==0
    # No synthetic wage or output: replacement must perform genuine work.
    from test_organization_employment import work
    world.simulation_time+=timedelta(days=4)
    store.save_world(world)
    step=work(store,world,manager,outsider,
        employment.get_contract(result.contract_id),order)
    assert step.result.accepted
    assert econ.get_account(org.treasury_account_id).balance_minor==900


def test_unauthorized_employer_cannot_recruit_and_remote_candidate_is_invisible(tmp_path):
    store,world,manager,worker,outsider,econ,orgs,org,employment,contract,order,wallet=_dismiss(tmp_path)
    hiring=LocalReemployment(store)
    with pytest.raises(LaborError,match="manager"):
        hiring.recruit(world.world_id,outsider.character_id,contract.job_id,
                       world.simulation_time+timedelta(days=4),[outsider.character_id])
    outsider.body.location_id="elsewhere"
    store.save_character(outsider)
    result=hiring.recruit(world.world_id,manager.character_id,contract.job_id,
                          world.simulation_time+timedelta(days=4),[outsider.character_id])
    assert result.applications==0 and result.hired_worker_id is None
    assert employment.get_job(contract.job_id).hired_count==0


def test_worker_quit_also_releases_slot(tmp_path):
    store,world,manager,worker,outsider,econ,orgs,org,employment,contract,order,wallet=enterprise(tmp_path)
    employment.terminate(contract.contract_id,worker.character_id,world.simulation_time)
    assert employment.get_job(contract.job_id).status==JobStatus.OPEN
    assert employment.get_job(contract.job_id).hired_count==0
    with pytest.raises(LaborError,match="not active"):
        employment.terminate(contract.contract_id,worker.character_id,world.simulation_time)


def test_own_replacement_policy_decline_and_employer_defer_are_allowed(tmp_path):
    store,world,manager,worker,outsider,econ,orgs,org,employment,contract,order,wallet=_dismiss(tmp_path)
    class NoHire(LocalVoluntaryReplacementPolicy):
        def candidate(self,request):
            assert "employer_account_id" not in request.model_dump_json()
            assert "worker_account_id" not in request.model_dump_json()
            return super().candidate(request)
        def employer(self,request):
            assert "employer_account_id" not in request.model_dump_json()
            from app.simulation.local_reemployment import EmployerDecision
            return EmployerDecision(action="defer")
    outsider.skills["milling"]=0.8
    store.save_character(outsider)
    outcome=LocalReemployment(store,NoHire()).recruit(
        world.world_id,manager.character_id,contract.job_id,
        world.simulation_time+timedelta(days=4),[outsider.character_id])
    assert outcome.applications==1 and outcome.hired_worker_id is None
    assert employment.get_job(contract.job_id).status==JobStatus.OPEN


def test_replacement_obligations_begin_only_after_real_hire(tmp_path):
    from app.simulation.local_vacancy_response import LocalVacancyResponse
    from app.experiments.economic_activity import EnterpriseWorkplace
    store,world,manager,worker,outsider,econ,orgs,org,employment,contract,order,wallet=_dismiss(tmp_path)
    outsider.skills['milling']=0.8
    store.save_character(outsider)
    workplace=EnterpriseWorkplace(org.organization_id,manager.character_id,
        worker.character_id,order.facility_id,contract.contract_id,order.recipe)
    world.simulation_time+=timedelta(days=4)
    store.save_world(world)
    law=LaborDiscipline(store)
    outcome=LocalVacancyResponse(store).run_day(world,[manager,worker,outsider],
        [workplace],discipline=law,day=4,horizon=8)
    assert outcome.hires==1
    new=outcome.workplaces[0]
    assert new.worker_id==outsider.character_id
    with pytest.raises(LaborError,match='pre-committed'):
        law.record_absence(new.contract_id,outsider.character_id,4,
            world.simulation_time+timedelta(days=1))
    assert law.record_absence(new.contract_id,outsider.character_id,5,
        world.simulation_time).status=='not_due'
    later=world.simulation_time+timedelta(days=2)
    assert law.record_absence(new.contract_id,outsider.character_id,5,later).status=='warning'
    assert law.record_absence(new.contract_id,outsider.character_id,5,later).status=='warning'
    assert law.history(new.contract_id)==[(5,'warning')]
    assert LocalVacancyResponse(store).run_day(world,[manager,worker,outsider],
        outcome.workplaces,discipline=law,day=4,horizon=8).hires==0


def test_declared_workforce_shock_has_conserved_cash_and_real_vacancy(tmp_path):
    from app.experiments.renewable_economy import renewable_trial
    common=dict(seed=77,days=12,adaptive=True,regeneration_per_day=1,
        individual_households=True,individual_work_and_harvest=True,
        coordinated_labor_market=True,enforce_attendance=True)
    baseline=renewable_trial(output=tmp_path/'baseline',**common)
    shocked=renewable_trial(output=tmp_path/'shocked',workforce_departure_day=3,**common)
    assert baseline['money_conserved'] and shocked['money_conserved']
    assert sum(d['voluntary_departures'] for d in baseline['daily'])==0
    assert sum(d['voluntary_departures'] for d in shocked['daily'])==1
    assert all(b['reconciles'] for b in shocked['enterprise_cash_bridges'])
    assert shocked['funding_during_run_minor']==0

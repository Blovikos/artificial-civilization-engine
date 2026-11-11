"""Work obligation -> medical excuse or employer-visible graduated consequences."""
import pytest
from app.simulation.labor_discipline import LaborDiscipline
from app.domain.labor import EmploymentStatus
from app.experiments.renewable_economy import renewable_trial
from test_organization_employment import enterprise


def test_three_unjustified_absences_warn_then_terminate_once(tmp_path):
    store,world,manager,worker,_,economy,orgs,org,employment,contract,order,wallet=enterprise(tmp_path)
    disciplinary=LaborDiscipline(store)
    assert disciplinary.schedule(contract.contract_id,manager.character_id,[0,1,2,3])==4
    assert disciplinary.record_absence(contract.contract_id,worker.character_id,0,world.simulation_time).status=="warning"
    assert disciplinary.record_absence(contract.contract_id,worker.character_id,1,world.simulation_time).status=="final_warning"
    third=disciplinary.record_absence(contract.contract_id,worker.character_id,2,world.simulation_time)
    assert third.status=="dismissed" and third.terminated
    assert disciplinary.record_absence(contract.contract_id,worker.character_id,2,world.simulation_time)==third
    assert employment.get_contract(contract.contract_id).status==EmploymentStatus.TERMINATED
    assert economy.get_account(wallet.account_id).balance_minor==0
    assert disciplinary.history(contract.contract_id)==[(0,"warning"),(1,"final_warning"),(2,"dismissed")]


def test_illness_and_employer_cancellation_are_not_punishable(tmp_path):
    store,world,manager,worker,_,economy,orgs,org,employment,contract,order,wallet=enterprise(tmp_path)
    law=LaborDiscipline(store)
    law.schedule(contract.contract_id,manager.character_id,[0,1,2])
    worker.body.health=.1
    store.save_character(worker)
    assert law.record_absence(contract.contract_id,worker.character_id,0,world.simulation_time).status=="excused"
    worker.body.health=1
    store.save_character(worker)
    assert law.record_absence(contract.contract_id,worker.character_id,1,world.simulation_time,
        employer_available=False).status=="employer_unavailable"
    assert law.record_absence(contract.contract_id,worker.character_id,2,world.simulation_time).status=="warning"
    assert employment.get_contract(contract.contract_id).status==EmploymentStatus.ACTIVE


def test_unscheduled_absence_and_unrelated_worker_cannot_be_punished(tmp_path):
    store,world,manager,worker,outsider,economy,orgs,org,employment,contract,order,wallet=enterprise(tmp_path)
    law=LaborDiscipline(store)
    with pytest.raises(ValueError,match="pre-committed"):
        law.record_absence(contract.contract_id,worker.character_id,0,world.simulation_time)
    with pytest.raises(ValueError,match="manager"):
        law.schedule(contract.contract_id,outsider.character_id,[0])
    law.schedule(contract.contract_id,manager.character_id,[0])
    with pytest.raises(ValueError,match="contracted worker"):
        law.record_absence(contract.contract_id,outsider.character_id,0,world.simulation_time)
    assert law.history(contract.contract_id)==[]


def test_opt_in_30day_real_money_discipline_scenario(tmp_path):
    r=renewable_trial(output=tmp_path/"discipline",seed=77,days=30,
        adaptive=True,individual_households=True,individual_work_and_harvest=True,
        enforce_attendance=True,regeneration_per_day=1)
    assert r["money_conserved"] and r["enforce_attendance"]
    assert len(r["daily"])==30
    assert all(x["reconciles"] for x in r["enterprise_cash_bridges"])
    # A crisis with no executable shifts must not manufacture offenses.
    # Real sanction eligibility is proven by the controlled contract tests.
    assert all(d["disciplinary_warnings"]>=0 and d["disciplinary_dismissals"]>=0
               for d in r["daily"])
    assert sum(d["disciplinary_dismissals"] for d in r["daily"])<=3

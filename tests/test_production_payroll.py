"""Real work-to-production wage provenance in a single action transaction."""
import pytest
from app.domain.models import ActionProposal
from app.simulation.engine import SimulationEngine
from app.simulation.production_payroll import production_payroll_report
from test_organization_employment import enterprise, work


def test_paid_productive_work_is_attributed_once_and_survives_restart(tmp_path):
    store,world,manager,worker,_,economy,orgs,org,employment,contract,order,wallet=enterprise(tmp_path)
    initial=production_payroll_report(store,org.organization_id)
    assert initial.production_paid_minor==0
    assert work(store,world,manager,worker,contract,order).result.accepted
    report=production_payroll_report(store,org.organization_id)
    assert report.treasury_payroll_minor==100
    assert report.production_paid_minor==100
    assert report.other_paid_minor==0
    assert report.attributed_sessions==1
    assert report.unattributed_production_contributions==0
    assert [(o.order_id,o.paid_minor,o.paid_sessions) for o in report.orders]==[(order.order_id,100,1)]
    with pytest.raises(Exception):
        work(store,world,manager,worker,contract,order)
    assert production_payroll_report(store,org.organization_id)==report


def test_unpaid_manual_labor_is_not_fictionally_accounted_as_wages(tmp_path):
    store,world,manager,worker,_,economy,orgs,org,employment,contract,order,wallet=enterprise(tmp_path)
    orgs.contribute_labor(order.order_id,worker.character_id,100,world.simulation_time,"manual-unpaid")
    report=production_payroll_report(store,org.organization_id)
    assert report.treasury_payroll_minor==0
    assert report.production_paid_minor==0
    assert report.unattributed_production_contributions==1
    assert report.orders==[]


def test_nonproductive_wages_are_not_misattributed_to_a_production_order(tmp_path):
    store,world,manager,worker,_,economy,orgs,org,employment,contract,order,wallet=enterprise(tmp_path)
    step=SimulationEngine(store,employment_engine=employment)
    proposal=ActionProposal(world_id=world.world_id,actor_character_id=worker.character_id,
        action_type="work",parameters={"contract_id":contract.contract_id,
            "duration_seconds":100},proposed_at=world.simulation_time)
    assert step.step(world,worker,proposal=proposal,world_characters=[manager,worker]).result.accepted
    report=production_payroll_report(store,org.organization_id)
    assert report.treasury_payroll_minor==100
    assert report.other_paid_minor==100
    assert report.production_paid_minor==0
    assert report.orders==[]


def test_rejected_productive_work_creates_no_payroll_attribution(tmp_path):
    store,world,manager,worker,_,economy,orgs,org,employment,contract,order,wallet=enterprise(tmp_path)
    step=SimulationEngine(store,employment_engine=employment)
    proposal=ActionProposal(world_id=world.world_id,actor_character_id=worker.character_id,
        action_type="work",parameters={"contract_id":contract.contract_id,
            "duration_seconds":100,"production_order_id":"missing-order"},
        proposed_at=world.simulation_time)
    with pytest.raises(ValueError,match="Production order"):
        step.step(world,worker,proposal=proposal,world_characters=[manager,worker])
    report=production_payroll_report(store,org.organization_id)
    assert report.treasury_payroll_minor==0
    assert report.attributed_sessions==0
    with store._connect() as c:
        assert c.execute("SELECT COUNT(*) n FROM production_payroll_attributions").fetchone()["n"]==0

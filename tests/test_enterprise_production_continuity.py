"""Financial contraction cannot erase ongoing work or fabricate recovery."""
from datetime import timedelta
import pytest

from app.domain.enterprise import EnterpriseDecision
from app.domain.finance import LoanStatus
from app.domain.production import ProductionRecipe, ResourceRequirement
from app.simulation.enterprise_production_continuity import ProductionContinuityEngine
from app.simulation.organizations import OrganizationEngine, OrganizationError
from test_enterprise_operations import scenario
from test_enterprise_finance_strategy import loan_fixture, move_clock


def _recipe():
    return ProductionRecipe(recipe_id="contraction-mill",name="Mill grain",
        inputs=[ResourceRequirement(resource_type="grain",quantity=2,unit="kg")],
        output_resource_type="flour",output_name="Flour",output_quantity=1,
        output_unit="kg",duration_seconds=100,required_facility_type="mill")


def test_manager_pauses_only_new_orders_with_replay_and_real_resume(tmp_path):
    (store,world,now,people,econ,system,wallet,orgs,seller,buyer,sfac,bfac,goods,
     market)=scenario(tmp_path)
    control=ProductionContinuityEngine(store)
    before=control.status(world.world_id,seller.organization_id,now)
    assert before.new_orders_allowed and before.revision==0
    existing=orgs.start_production(seller.organization_id,"seller",sfac.facility_id,
        _recipe(),idempotency_key="existing-work",occurred_at=now)
    amount_before=econ.get_account(seller.treasury_account_id).balance_minor
    paused=control.set_paused(world.world_id,seller.organization_id,"seller",
        True,"Preserve finite stock for contractual commitments.",now,"pause-once")
    assert paused.manager_paused and not paused.new_orders_allowed
    assert paused.revision==1
    assert control.set_paused(world.world_id,seller.organization_id,"seller",
        True,"Preserve finite stock for contractual commitments.",now,"pause-once")==paused
    with pytest.raises(ValueError,match="different terms"):
        control.set_paused(world.world_id,seller.organization_id,"seller",
            False,"Preserve finite stock for contractual commitments.",now,"pause-once")
    assert orgs.start_production(seller.organization_id,"seller",sfac.facility_id,
        _recipe(),idempotency_key="existing-work",occurred_at=now).order_id==existing.order_id
    with pytest.raises(OrganizationError,match="New production blocked"):
        orgs.start_production(seller.organization_id,"seller",sfac.facility_id,
            _recipe(),idempotency_key="blocked-work",occurred_at=now)
    # Stopping *new* production does not confiscate materials or cancel work.
    assert orgs.cancel_production(existing.order_id,"seller",now).status.value=="cancelled"
    assert econ.get_account(seller.treasury_account_id).balance_minor==amount_before
    resumed=control.set_paused(world.world_id,seller.organization_id,"seller",
        False,"Sales allow resuming new production.",now,"resume-once")
    assert resumed.new_orders_allowed and resumed.revision==2
    restored=orgs.start_production(seller.organization_id,"seller",sfac.facility_id,
        _recipe(),idempotency_key="fresh-work",occurred_at=now)
    assert restored.order_id!=existing.order_id
    assert ProductionContinuityEngine(store).status(world.world_id,seller.organization_id,now)==resumed
    with pytest.raises(ValueError,match="world"):
        control.status("foreign-world",seller.organization_id,now)
    with pytest.raises(Exception):
        control.set_paused(world.world_id,seller.organization_id,"intruder",
            True,"unauthorized",now,"intrusion")


def test_provider_pause_and_resume_actions_expose_only_own_policy(tmp_path):
    store,world,now,people,econ,system,wallet,orgs,seller,buyer,sfac,bfac,goods,market=scenario(tmp_path)
    class Policy:
        def __init__(self, action):
            self.action=action
            self.observed=None
        def decide(self,request):
            self.observed=request
            return EnterpriseDecision(action=self.action,
                production_policy_reason="Own operating cash is constrained.")
    pause=Policy("pause_production")
    result=market.decide(seller.organization_id,"seller","town",now,pause,"pause-by-manager")
    assert result.manager_paused and not result.new_orders_allowed
    assert pause.observed.own_production_continuity["revision"]==0
    assert pause.observed.own_debt_exposure["total_unpaid_minor"]==0
    assert "other_treasury" not in str(pause.observed.model_dump())
    resume=Policy("resume_production")
    result=market.decide(seller.organization_id,"seller","town",now,resume,"resume-by-manager")
    assert result.new_orders_allowed and result.revision==2


def test_default_stops_new_orders_but_real_trades_and_repayments_restore_capacity(tmp_path):
    f=loan_fixture(tmp_path,principal=200,total=900,installment=300)
    seller=f["seller"]
    buyer=f["buyer"]
    orgs=f["orgs"]
    market=f["enterprise"]
    store=f["store"]
    now=f["now"]
    finance=f["finance"]
    finance.accept(f["loan"].loan_id,"seller",now)
    old=orgs.start_production(seller.organization_id,"seller",f["sfac"].facility_id,
        _recipe(),idempotency_key="started-before-default",occurred_at=now)
    at=move_clock(f,1)
    transition=finance.advance_world(f["world"].world_id,at)
    assert transition[0].status==LoanStatus.DEFAULTED
    policy=ProductionContinuityEngine(store)
    defaulted=policy.status(f["world"].world_id,seller.organization_id,at)
    assert defaulted.blocked_by_default and not defaulted.new_orders_allowed
    assert not defaulted.manager_paused
    assert orgs.start_production(seller.organization_id,"seller",f["sfac"].facility_id,
        _recipe(),idempotency_key="started-before-default",occurred_at=now).order_id==old.order_id
    with pytest.raises(OrganizationError,match="New production blocked"):
        orgs.start_production(seller.organization_id,"seller",f["sfac"].facility_id,
            _recipe(),idempotency_key="illegal-during-default",occurred_at=at)
    # Real buyer funds are transferred for real existing seller-owned grain.
    offer=market.post_offer(seller.organization_id,"seller",f["goods"].stack_id,3,300,at)
    settlement=market.purchase(offer.offer_id,"buyer",3,at,"actual-revenue",
        buyer.organization_id,f["bfac"].facility_id)
    assert settlement.amount_minor==900
    assert finance.get(f["loan"].loan_id).outstanding_minor==900
    for i in range(3):
        settled=finance.repay(f["loan"].loan_id,"seller",at)
        assert settled.paid_minor==300*(i+1)
        if i<2:
            assert policy.status(f["world"].world_id,seller.organization_id,at).blocked_by_default
    assert settled.status==LoanStatus.REPAID
    assert policy.status(f["world"].world_id,seller.organization_id,at).new_orders_allowed
    assert orgs.cancel_production(old.order_id,"seller",at).status.value=="cancelled"
    reopened=orgs.start_production(seller.organization_id,"seller",f["sfac"].facility_id,
        _recipe(),idempotency_key="recovered-real-work",occurred_at=at)
    assert reopened.order_id!=old.order_id
    assert market.cash_flow(seller.organization_id).treasury_balance_minor==(
        f["econ"].get_account(seller.treasury_account_id).balance_minor)


def test_manager_resume_cannot_override_real_unpaid_default(tmp_path):
    f=loan_fixture(tmp_path,principal=200,total=900,installment=300)
    f["finance"].accept(f["loan"].loan_id,"seller",f["now"])
    at=move_clock(f,1)
    f["finance"].advance_world(f["world"].world_id,at)
    policy=ProductionContinuityEngine(f["store"])
    control=policy.set_paused(f["world"].world_id,f["seller"].organization_id,
        "seller",True,"voluntary pause",at,"manual-stop")
    assert control.manager_paused and control.blocked_by_default
    resumed=policy.set_paused(f["world"].world_id,f["seller"].organization_id,
        "seller",False,"try restart",at,"manual-resume")
    assert not resumed.manager_paused
    assert resumed.blocked_by_default and not resumed.new_orders_allowed

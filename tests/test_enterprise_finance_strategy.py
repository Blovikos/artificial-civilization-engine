"""Enterprise credit, scheduled obligations and bounded strategy integration."""
from datetime import timedelta
import pytest

from app.domain.finance import LoanStatus
from app.domain.enterprise import EnterpriseRequest
from app.simulation.finance import EnterpriseFinanceEngine, FinanceError
from app.simulation.enterprise import EnterpriseEngine, EnterpriseError
from app.simulation.enterprise_strategy import RuleBasedEnterpriseProvider, StrategyPolicy
from app.simulation.world_scheduler import WorldSimulationScheduler
from app.simulation.engine import SimulationEngine
from test_enterprise_operations import scenario


def loan_fixture(tmp_path,principal=600,total=900,installment=300,installments=3):
    f=list(scenario(tmp_path))
    store,world,now,people,econ,system,wallet,orgs,seller,buyer,sfac,bfac,goods,enterprise=f
    finance=EnterpriseFinanceEngine(store,enterprise)
    loan=finance.offer(buyer.organization_id,"buyer",seller.organization_id,
        principal,total,installment,86400,installments,now+timedelta(hours=1),
        now+timedelta(days=1),now,"loan-v1")
    return locals()


def move_clock(f,days):
    f["world"].simulation_time=f["now"]+timedelta(days=days)
    f["store"].save_world(f["world"])
    return f["world"].simulation_time


def test_credit_is_actual_balanced_transfer_and_replay_is_idempotent(tmp_path):
    f=loan_fixture(tmp_path)
    a=f["loan"]
    assert f["finance"].offer(f["buyer"].organization_id,"buyer",
        f["seller"].organization_id,600,900,300,86400,3,
        f["now"]+timedelta(hours=1),f["now"]+timedelta(days=1),
        f["now"],"loan-v1").loan_id==a.loan_id
    with pytest.raises(FinanceError,match="different terms"):
        f["finance"].offer(f["buyer"].organization_id,"buyer",
            f["seller"].organization_id,601,900,300,86400,3,
            f["now"]+timedelta(hours=1),f["now"]+timedelta(days=1),
            f["now"],"loan-v1")
    activated=f["finance"].accept(a.loan_id,"seller",f["now"])
    assert activated.status==LoanStatus.ACTIVE
    assert f["finance"].accept(a.loan_id,"seller",f["now"]).loan_id==a.loan_id
    assert f["econ"].get_account(f["buyer"].treasury_account_id).balance_minor==4400
    assert f["econ"].get_account(f["seller"].treasury_account_id).balance_minor==600
    assert f["finance"].advance_world(f["world"].world_id,f["now"])==[]
    assert sum(x.amount_minor for x in f["econ"].list_ledger(f["seller"].treasury_account_id))==600


def test_scheduled_installments_repay_without_double_charging(tmp_path):
    f=loan_fixture(tmp_path,principal=300,total=600,installment=200)
    f["finance"].accept(f["loan"].loan_id,"seller",f["now"])
    # The borrower has 300, so a matching commercial receipt explicitly supplies cash.
    f["econ"]._transfer(f["world"].world_id,f["system"].account_id,
        f["seller"].treasury_account_id,300,"external-receipt","system_funding",f["now"])
    for i in range(1,4):
        at=move_clock(f,i)
        r=f["finance"].advance_world(f["world"].world_id,at)
        assert len(r)==1
        assert r[0].paid_minor==200*i
        assert f["finance"].advance_world(f["world"].world_id,at)==[]
    assert f["finance"].get(f["loan"].loan_id).status==LoanStatus.REPAID
    assert f["econ"].get_account(f["seller"].treasury_account_id).balance_minor==0
    assert f["econ"].get_account(f["buyer"].treasury_account_id).balance_minor==5300
    assert f["finance"].get(f["loan"].loan_id).outstanding_minor==0


def test_missed_due_defaults_without_minting_and_can_recover(tmp_path):
    f=loan_fixture(tmp_path)
    f["finance"].accept(f["loan"].loan_id,"seller",f["now"])
    at=move_clock(f,1)
    f["finance"].advance_world(f["world"].world_id,at)
    assert f["finance"].get(f["loan"].loan_id).paid_minor==300
    at=move_clock(f,2)
    f["finance"].advance_world(f["world"].world_id,at)
    assert f["finance"].get(f["loan"].loan_id).status==LoanStatus.DEFAULTED
    assert f["finance"].get(f["loan"].loan_id).outstanding_minor==600
    assert f["finance"].advance_world(f["world"].world_id,at)==[]
    f["econ"]._transfer(f["world"].world_id,f["system"].account_id,
        f["seller"].treasury_account_id,600,"explicit-revenue","system_funding",at)
    f["finance"].repay(f["loan"].loan_id,"seller",at)
    f["finance"].repay(f["loan"].loan_id,"seller",at)
    assert f["finance"].get(f["loan"].loan_id).status==LoanStatus.REPAID
    assert f["finance"].get(f["loan"].loan_id).outstanding_minor==0


def test_insufficient_lender_funds_reject_activation_atomically(tmp_path):
    f=loan_fixture(tmp_path,principal=6000,total=6300,installment=2100)
    with pytest.raises(EnterpriseError,match="Insufficient"):
        f["finance"].accept(f["loan"].loan_id,"seller",f["now"])
    assert f["finance"].get(f["loan"].loan_id).status==LoanStatus.OFFERED
    assert f["econ"].get_account(f["seller"].treasury_account_id).balance_minor==0
    assert f["econ"].get_account(f["buyer"].treasury_account_id).balance_minor==5000


def test_offer_expires_and_loan_scheduler_runs_on_world_tick(tmp_path):
    f=loan_fixture(tmp_path)
    move_clock(f,1)
    scheduler=WorldSimulationScheduler(SimulationEngine(f["store"]),finance_engine=f["finance"])
    tick=scheduler.run_tick(f["world"],f["people"])
    assert len(tick.loan_results)==1
    assert tick.loan_results[0].status==LoanStatus.CANCELLED
    assert f["finance"].advance_world(f["world"].world_id,f["world"].simulation_time)==[]


def test_rule_strategy_buys_only_known_local_offers_and_respects_reserve(tmp_path):
    store,world,now,people,econ,system,wallet,orgs,seller,buyer,sfac,bfac,goods,market=scenario(tmp_path)
    offer=market.post_offer(seller.organization_id,"seller",goods.stack_id,8,100,now)
    policy=StrategyPolicy(target_resources={"grain":5},reserve_minor=4600,
        purchase_limit_minor=10000,max_purchase_quantity=10)
    provider=RuleBasedEnterpriseProvider({buyer.organization_id:policy})
    decision=market.decide(buyer.organization_id,"buyer","town",now,provider,"strategy-one")
    assert decision.quantity==4
    assert econ.get_account(buyer.treasury_account_id).balance_minor==4600
    assert provider.decide(EnterpriseRequest(
        organization_id=buyer.organization_id,manager_character_id="buyer",location_id="town",
        simulation_time=now,currency="RUB",treasury_balance_minor=4600,
        organization_status="active",resources=[],local_offers=[],active_orders=[],facility_ids=[]
    )).action=="no_action"
    assert market.get_offer(offer.offer_id).remaining_quantity==4


def test_rule_strategy_lists_surplus_without_private_information(tmp_path):
    store,world,now,people,econ,system,wallet,orgs,seller,buyer,sfac,bfac,goods,market=scenario(tmp_path)
    provider=RuleBasedEnterpriseProvider({seller.organization_id:StrategyPolicy(
        target_resources={"grain":10},sale_prices_minor={"grain":55},max_offer_quantity=6)})
    listed=market.decide(seller.organization_id,"seller","town",now,provider,"surplus")
    assert listed.quantity==6
    assert listed.unit_price_minor==55
    assert "recent_memories" not in EnterpriseRequest.model_fields
    assert "relationships" not in EnterpriseRequest.model_fields

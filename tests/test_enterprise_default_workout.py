"""Unpaid enterprise obligations constrain only real new firm spending and credit.

All recovery cash comes from genuine third-party trades, never generated credit.
"""
from datetime import timedelta

import pytest

from app.domain.enterprise import EnterpriseDecision
from app.domain.finance import LoanStatus
from app.simulation.enterprise import EnterpriseError
from app.simulation.finance import FinanceError
from app.simulation.enterprise_debt_exposure import own_debt_exposure
from test_enterprise_finance_strategy import loan_fixture, move_clock


def _distressed_firm(tmp_path):
    f=loan_fixture(tmp_path,principal=200,total=900,installment=300)
    loan=f["loan"]
    market=f["enterprise"]
    seller=f["seller"]  # borrower: owns physical goods, no initial cash
    buyer=f["buyer"]    # lender: owns initial cash
    # Keep a second lawful offer unaccepted so credit-activation freeze has
    # an actual outstanding prior offer to reject after a default.
    second=f["finance"].offer(buyer.organization_id,"buyer",
        seller.organization_id,100,150,150,86400,1,
        f["now"]+timedelta(hours=1),f["now"]+timedelta(days=1),
        f["now"],"loan-second-offer")
    f["finance"].accept(loan.loan_id,"seller",f["now"])
    primary_offer=market.post_offer(seller.organization_id,"seller",
        f["goods"].stack_id,3,50,f["now"])
    first=market.purchase(primary_offer.offer_id,"buyer",2,
        f["now"],"pre-default-stock-transfer",
        buyer.organization_id,f["bfac"].facility_id)
    assert first.amount_minor==100
    # Actual operating expense, not invented loss of treasury funds.
    f["econ"]._transfer(f["world"].world_id,seller.treasury_account_id,
        f["system"].account_id,250,"real-business-expense",
        "enterprise_operating_expense",f["now"])
    assert f["econ"].get_account(seller.treasury_account_id).balance_minor==50
    at=move_clock(f,1)
    assert f["finance"].advance_world(f["world"].world_id,at)[0].status==LoanStatus.DEFAULTED
    f.update(second=second,first=first,primary_offer=primary_offer,at=at)
    return f


def test_default_exposure_is_private_and_has_genuine_due_dates(tmp_path):
    f=loan_fixture(tmp_path,principal=200,total=900,installment=300)
    finance=f["finance"]
    a=finance.borrower_exposure(f["world"].world_id,f["seller"].organization_id,f["now"])
    assert a.active_loan_count==0 and a.total_unpaid_minor==0
    finance.accept(f["loan"].loan_id,"seller",f["now"])
    a=finance.borrower_exposure(f["world"].world_id,f["seller"].organization_id,f["now"])
    assert a.active_loan_count==1
    assert a.total_unpaid_minor==900 and a.scheduled_due_minor==0
    assert not a.credit_frozen
    borrower_at_due=finance.borrower_exposure(
        f["world"].world_id,f["seller"].organization_id,
        f["now"]+timedelta(days=1))
    assert borrower_at_due.scheduled_due_minor==300
    lender=finance.borrower_exposure(f["world"].world_id,f["buyer"].organization_id,f["now"])
    assert lender.total_unpaid_minor==0 and lender.defaulted_loan_count==0
    with f["store"]._connect() as c:
        with pytest.raises(ValueError,match="existing world firm"):
            own_debt_exposure(c,"other-world",f["seller"].organization_id,f["now"])


def test_default_blocks_new_credit_and_procurement_but_allows_sales_and_cure(tmp_path):
    f=_distressed_firm(tmp_path)
    finance=f["finance"]
    market=f["enterprise"]
    seller=f["seller"]
    buyer=f["buyer"]
    world=f["world"].world_id
    at=f["at"]
    before=finance.borrower_exposure(world,seller.organization_id,at)
    assert before.defaulted_loan_count==1
    assert before.defaulted_unpaid_minor==900
    assert before.credit_frozen and before.discretionary_procurement_frozen
    with pytest.raises(FinanceError,match="defaulted"):
        finance.offer(buyer.organization_id,"buyer",seller.organization_id,
            90,120,120,86400,1,at+timedelta(hours=1),
            at+timedelta(days=1),at,"new-credit-while-defaulted")
    with pytest.raises(FinanceError,match="defaulted"):
        finance.accept(f["second"].loan_id,"seller",at)
    assert finance.get(f["second"].loan_id).status==LoanStatus.OFFERED
    buyer_owned=f["orgs"].list_resources(buyer.organization_id)[0]
    offer=market.post_offer(buyer.organization_id,"buyer",buyer_owned.stack_id,
        2,50,at)
    treasury=f["econ"].get_account(seller.treasury_account_id).balance_minor
    with pytest.raises(EnterpriseError,match="Defaulted firm"):
        market.purchase(offer.offer_id,"seller",1,at,"defaulted-procurement",
            seller.organization_id,f["sfac"].facility_id)
    assert f["econ"].get_account(seller.treasury_account_id).balance_minor==treasury
    assert market.get_offer(offer.offer_id).remaining_quantity==2
    # The original pre-default transaction remains replayable with no second charge.
    replay=market.purchase(f["primary_offer"].offer_id,"buyer",2,f["now"],
        "pre-default-stock-transfer",buyer.organization_id,f["bfac"].facility_id)
    assert replay.purchase_id==f["first"].purchase_id

    class Probe:
        captured=None
        def decide(self, request):
            self.captured=request
            return EnterpriseDecision(action="no_action",rationale="Protect the cash reserve.")

    probe=Probe()
    assert market.decide(seller.organization_id,"seller","town",at,probe,"default-observe") is None
    assert probe.captured.own_debt_exposure["defaulted_unpaid_minor"]==900
    assert probe.captured.own_debt_exposure["credit_frozen"]
    assert "lender_treasury" not in str(probe.captured.model_dump())
    # The debtor may *sell* its own stock for real receipts and service debt.
    sale=market.post_offer(seller.organization_id,"seller",
        f["goods"].stack_id,2,500,at)
    market.purchase(sale.offer_id,"buyer",2,at,"real-workout-sales",
        buyer.organization_id,f["bfac"].facility_id)
    assert f["econ"].get_account(seller.treasury_account_id).balance_minor==1050
    for i in range(3):
        repaid=finance.repay(f["loan"].loan_id,"seller",at)
        assert repaid.paid_minor==300*(i+1)
    assert repaid.status==LoanStatus.REPAID and repaid.outstanding_minor==0
    after=finance.borrower_exposure(world,seller.organization_id,at)
    assert not after.credit_frozen and after.defaulted_unpaid_minor==0
    assert finance.accept(f["second"].loan_id,"seller",at).status==LoanStatus.ACTIVE
    # With no default remaining, discretionary local procurement is again legal.
    purchased=market.purchase(offer.offer_id,"seller",1,at,"post-cure-procurement",
        seller.organization_id,f["sfac"].facility_id)
    assert purchased.amount_minor==50
    assert market.get_offer(offer.offer_id).remaining_quantity==1
    assert f["finance"].advance_world(world,at)==[]
    assert market.cash_flow(seller.organization_id).treasury_balance_minor==(
        f["econ"].get_account(seller.treasury_account_id).balance_minor)


def test_defaulted_debt_does_not_hide_existing_obligation_after_partial_cure(tmp_path):
    f=_distressed_firm(tmp_path)
    seller=f["seller"]
    finance=f["finance"]
    world=f["world"].world_id
    at=f["at"]
    # Real third-party sales replenish the treasury enough for exactly one installment.
    market=f["enterprise"]
    sale=market.post_offer(seller.organization_id,"seller",f["goods"].stack_id,1,300,at)
    market.purchase(sale.offer_id,"buyer",1,at,"partial-workout",
                    f["buyer"].organization_id,f["bfac"].facility_id)
    first=finance.repay(f["loan"].loan_id,"seller",at)
    assert first.status==LoanStatus.DEFAULTED
    assert first.outstanding_minor==600
    snapshot=finance.borrower_exposure(world,seller.organization_id,at)
    assert snapshot.defaulted_unpaid_minor==600 and snapshot.credit_frozen

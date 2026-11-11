"""Ledger-derived operating/financing cash bridge; no synthetic profit."""
from app.simulation.enterprise_cash_bridge import enterprise_cash_bridge
from test_enterprise_operations import scenario


def test_seed_financing_is_not_operating_revenue(tmp_path):
    store,world,now,people,econ,system,wallet,orgs,seller,buyer,sfac,bfac,goods,market=scenario(tmp_path)
    report=enterprise_cash_bridge(market,buyer.organization_id)
    assert report.financing_net_minor==5000
    assert report.operating_net_minor==0
    assert report.unclassified_net_minor==0
    assert report.treasury_balance_minor==5000
    assert report.net_flow_minor==5000
    assert report.reconciles is True
    assert report.accounting_net_profit_minor is None


def test_sales_procurement_and_payroll_like_expenses_are_not_financing(tmp_path):
    store,world,now,people,econ,system,wallet,orgs,seller,buyer,sfac,bfac,goods,market=scenario(tmp_path)
    offer=market.post_offer(seller.organization_id,"seller",goods.stack_id,10,10,now)
    market.purchase(offer.offer_id,"buyer",10,now,"supply",buyer.organization_id,bfac.facility_id)
    buyer_stock=orgs.list_resources(buyer.organization_id)[0]
    listing=market.post_offer(buyer.organization_id,"buyer",buyer_stock.stack_id,6,20,now)
    market.purchase(listing.offer_id,"customer",6,now,"sale")
    market.pay_expense(buyer.organization_id,"buyer",system.account_id,30,"rent",now,"rent")
    report=enterprise_cash_bridge(market,buyer.organization_id)
    assert report.financing_net_minor==5000
    assert report.operating_net_minor==(-100+120-30)
    assert report.treasury_balance_minor==4990
    assert report.unclassified_net_minor==0
    assert report.inventory_cost_coverage_complete is True
    assert report.covered_sales_gross_margin_minor==60
    assert report.accounting_net_profit_minor is None
    assert enterprise_cash_bridge(market,buyer.organization_id)==report


def test_uncosted_sale_remains_uncosted_even_with_positive_cash(tmp_path):
    store,world,now,people,econ,system,wallet,orgs,seller,buyer,sfac,bfac,goods,market=scenario(tmp_path)
    offer=market.post_offer(seller.organization_id,"seller",goods.stack_id,3,80,now)
    market.purchase(offer.offer_id,"customer",3,now,"seeded-sale")
    report=enterprise_cash_bridge(market,seller.organization_id)
    assert report.operating_net_minor==240
    assert report.financing_net_minor==0
    assert report.uncosted_sale_count==1
    assert report.inventory_cost_coverage_complete is False
    assert report.accounting_net_profit_minor is None


def test_unclassified_ledger_kind_is_not_forced_into_operations(tmp_path):
    store,world,now,people,econ,system,wallet,orgs,seller,buyer,sfac,bfac,goods,market=scenario(tmp_path)
    econ._transfer(world.world_id,system.account_id,buyer.treasury_account_id,
        125,"unknown-flow","manual_adjustment",now)
    report=enterprise_cash_bridge(market,buyer.organization_id)
    assert report.unclassified_transaction_count==1
    assert report.unclassified_net_minor==125
    assert report.financing_net_minor==5000
    assert report.operating_net_minor==0
    assert report.treasury_balance_minor==5125
    assert report.reconciles

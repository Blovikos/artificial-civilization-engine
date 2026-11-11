"""Audited firm cash bridge: operating versus financing, without invented profits.

Classifies only real transfers involving this organization's treasury. A report is
observational, does not change the ledger, and cannot authorize transactions.
"""
from pydantic import Field

from app.domain.models import ACEModel
from app.domain.economy import EconomicTransaction
from app.simulation.enterprise import EnterpriseEngine


class EnterpriseCashBridge(ACEModel):
    organization_id: str
    currency: str
    treasury_balance_minor: int
    operating_net_minor: int
    financing_net_minor: int
    unclassified_net_minor: int
    net_flow_minor: int
    reconciles: bool
    unclassified_transaction_count: int = Field(ge=0)
    inventory_cost_coverage_complete: bool
    covered_sales_gross_margin_minor: int
    uncosted_sale_count: int = Field(ge=0)
    # Distinguish operational cash from accounting profitability.
    accounting_net_profit_minor: None = None


OPERATING_KINDS = frozenset({
    "enterprise_sale", "enterprise_operating_expense", "wage_payment",
    "freight_escrow", "freight_goods", "freight_service", "freight_refund",
})
FINANCING_KINDS = frozenset({
    "system_funding", "enterprise_loan_disbursement", "enterprise_loan_repayment",
})


def enterprise_cash_bridge(engine: EnterpriseEngine, organization_id: str) -> EnterpriseCashBridge:
    """Reconcile actual treasury ledger against balance, preserving unknown flows."""
    with engine.store._connect() as c:
        org=engine._org(c,organization_id)
        account=engine._account(c,org.treasury_account_id)
        rows=c.execute("""SELECT t.transaction_json FROM economic_ledger_entries e
            JOIN economic_transactions t ON t.transaction_id=e.transaction_id
            WHERE e.account_id=? ORDER BY t.created_at,t.transaction_id""",
            (account.account_id,)).fetchall()

    operating=financing=other=unknown_count=0
    for row in rows:
        tx=EconomicTransaction.model_validate_json(row["transaction_json"])
        if tx.currency != org.currency or tx.world_id != org.world_id:
            raise ValueError("Treasury ledger contains a foreign currency or world.")
        if tx.debit_account_id==account.account_id:
            amount=-tx.amount_minor
        elif tx.credit_account_id==account.account_id:
            amount=tx.amount_minor
        else:
            raise ValueError("Treasury entry is unrelated to account.")
        if tx.kind in OPERATING_KINDS:
            operating+=amount
        elif tx.kind in FINANCING_KINDS:
            financing+=amount
        else:
            other+=amount
            unknown_count+=1

    flow=engine.cash_flow(organization_id)
    costs=engine.inventory_cost_report(organization_id)
    net=operating+financing+other
    reconciles=(net==flow.net_flow_minor==account.balance_minor
        and flow.treasury_balance_minor==account.balance_minor)
    if not reconciles:
        raise ValueError("Enterprise treasury ledger does not reconcile.")
    return EnterpriseCashBridge(
        organization_id=organization_id,currency=org.currency,
        treasury_balance_minor=account.balance_minor,operating_net_minor=operating,
        financing_net_minor=financing,unclassified_net_minor=other,
        unclassified_transaction_count=unknown_count,net_flow_minor=net,reconciles=True,
        inventory_cost_coverage_complete=costs.complete_inventory_cost_coverage,
        covered_sales_gross_margin_minor=costs.known_gross_margin_minor,
        uncosted_sale_count=costs.uncosted_sale_count,
    )

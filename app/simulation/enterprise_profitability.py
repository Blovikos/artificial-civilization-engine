"""Conservative realized operating contribution; never misstate net profit."""
from pydantic import Field
from app.domain.models import ACEModel
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.enterprise import EnterpriseEngine
from app.simulation.production_payroll import production_payroll_report


class ProductionCostClose(ACEModel):
    order_id: str
    output_stack_id: str
    material_cost_minor: int | None = Field(default=None,ge=0)
    direct_labor_cost_minor: int | None = Field(default=None,ge=0)
    total_cost_minor: int | None = Field(default=None,ge=0)


class EnterpriseOperatingContribution(ACEModel):
    organization_id: str
    currency: str
    sales_minor: int = Field(ge=0)
    costed_sales_minor: int = Field(ge=0)
    known_cost_of_goods_sold_minor: int = Field(ge=0)
    uncosted_sale_count: int = Field(ge=0)
    other_payroll_minor: int = Field(ge=0)
    operating_expense_minor: int = Field(ge=0)
    limited_operating_contribution_minor: int | None = None
    accounting_net_profit_minor: None = None
    exclusions: list[str]


def production_cost_closures(store: SQLiteStore, organization_id: str) -> list[ProductionCostClose]:
    """Completed orders only; historical closings without provenance remain unknown."""
    with store._connect() as c:
        rows=c.execute("""SELECT order_id,output_stack_id,material_cost_minor,labor_cost_minor
            FROM organization_production_costs WHERE organization_id=? ORDER BY order_id""",
            (organization_id,)).fetchall()
    return [ProductionCostClose(order_id=r["order_id"],output_stack_id=r["output_stack_id"],
        material_cost_minor=r["material_cost_minor"],direct_labor_cost_minor=r["labor_cost_minor"],
        total_cost_minor=(r["material_cost_minor"]+r["labor_cost_minor"]
            if r["material_cost_minor"] is not None and r["labor_cost_minor"] is not None else None))
        for r in rows]


def enterprise_operating_contribution(store: SQLiteStore, organization_id: str) -> EnterpriseOperatingContribution:
    """All-time, local retail P&L bridge; explicitly limited to covered costs.

    Realized inventory COGS already incorporates direct production wages for
    *known* cost-basis output; subtract only other (non-production) paid wages.
    Productive wages on open/unsold orders remain capital/WIP, not period costs.
    No financing, tax, depreciation, freight or accrual assumptions are invented.
    """
    engine=EnterpriseEngine(store)
    cost=engine.inventory_cost_report(organization_id)
    cash=engine.cash_flow(organization_id)
    payroll=production_payroll_report(store,organization_id)
    exclusions=["freight_cost_recognition","loan_interest_allocation",
                "tax_and_depreciation","opening_inventory_valuation"]
    if payroll.unattributed_production_contributions:
        exclusions.append("historical_unattributed_labor")
    if not cost.complete_inventory_cost_coverage:
        exclusions.append("unknown_inventory_cost")
    # Historical unknown-cost sales MUST make the result unknown.
    covered=cost.complete_inventory_cost_coverage
    margin=(cost.total_sale_revenue_minor-cost.known_inventory_cost_minor
            -payroll.other_paid_minor-cash.operating_cost_minor) if covered else None
    return EnterpriseOperatingContribution(
        organization_id=organization_id,currency=cost.currency,
        sales_minor=cost.total_sale_revenue_minor,
        costed_sales_minor=cost.costed_sale_revenue_minor,
        known_cost_of_goods_sold_minor=cost.known_inventory_cost_minor,
        uncosted_sale_count=cost.uncosted_sale_count,
        other_payroll_minor=payroll.other_paid_minor,
        operating_expense_minor=cash.operating_cost_minor,
        limited_operating_contribution_minor=margin,
        accounting_net_profit_minor=None,exclusions=exclusions)

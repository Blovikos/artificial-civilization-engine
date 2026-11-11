"""Actual cash payroll attribution to authoritative production work records.

This does NOT capitalize wages into stock or assert accounting profit.
"""
from pydantic import Field
from app.domain.models import ACEModel
from app.domain.labor import WorkRecord
from app.domain.organization import OrganizationLaborContribution
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.enterprise import EnterpriseEngine


class ProductionOrderPaidWages(ACEModel):
    order_id: str
    paid_minor: int = Field(ge=0)
    paid_sessions: int = Field(ge=0)


class ProductionPayrollReport(ACEModel):
    organization_id: str
    currency: str
    treasury_payroll_minor: int = Field(ge=0)
    production_paid_minor: int = Field(ge=0)
    other_paid_minor: int = Field(ge=0)
    attributed_sessions: int = Field(ge=0)
    unattributed_production_contributions: int = Field(ge=0)
    orders: list[ProductionOrderPaidWages]


def production_payroll_report(store: SQLiteStore, organization_id: str) -> ProductionPayrollReport:
    """Check append-only attribution against genuine paid work and ledger totals."""
    enterprise=EnterpriseEngine(store)
    with store._connect() as c:
        org=enterprise._org(c,organization_id)
        # EmploymentEngine initializes work_records lazily. A business that
        # has never hired anyone legitimately has no such table and no payroll.
        # Reporting must not mutate the database simply to observe zero wages.
        has_work_records=c.execute("""SELECT 1 FROM sqlite_master
            WHERE type='table' AND name='work_records'""").fetchone() is not None
        if has_work_records:
            rows=c.execute("""SELECT a.work_record_id,a.world_id,a.organization_id,
                    a.order_id,a.contribution_id,a.paid_minor,
                    w.record_json,l.contribution_json
                FROM production_payroll_attributions a
                JOIN work_records w ON w.work_record_id=a.work_record_id
                JOIN organization_labor_contributions l ON l.contribution_id=a.contribution_id
                WHERE a.organization_id=? ORDER BY a.order_id,a.work_record_id""",
                (organization_id,)).fetchall()
        else:
            rows=[]
            if c.execute("""SELECT 1 FROM production_payroll_attributions
                WHERE organization_id=? LIMIT 1""",(organization_id,)).fetchone():
                raise ValueError("Production wage attribution exists without payroll records.")
        all_contributions=c.execute("""SELECT l.contribution_id
            FROM organization_labor_contributions l
            JOIN organization_production_orders o ON o.order_id=l.order_id
            WHERE o.organization_id=?""",(organization_id,)).fetchall()
    totals={}
    paid_ids=set()
    for row in rows:
        work=WorkRecord.model_validate_json(row["record_json"])
        contribution=OrganizationLaborContribution.model_validate_json(row["contribution_json"])
        if (row["world_id"]!=org.world_id or work.world_id!=org.world_id or
                contribution.world_id!=org.world_id or
                row["organization_id"]!=org.organization_id or
                row["work_record_id"]!=work.work_record_id or
                row["contribution_id"]!=contribution.contribution_id or
                row["order_id"]!=contribution.order_id or
                row["paid_minor"]!=work.wage_paid_minor or
                work.worker_character_id!=contribution.character_id):
            raise ValueError("Production payroll attribution disagrees with authoritative work.")
        paid_ids.add(contribution.contribution_id)
        amount,sessions=totals.get(row["order_id"],(0,0))
        totals[row["order_id"]]=(amount+row["paid_minor"],sessions+1)
    cash_payroll=enterprise.cash_flow(organization_id).payroll_minor
    assigned=sum(item[0] for item in totals.values())
    if assigned>cash_payroll:
        raise ValueError("Production wage attribution exceeds paid treasury payroll.")
    return ProductionPayrollReport(
        organization_id=organization_id,currency=org.currency,
        treasury_payroll_minor=cash_payroll,production_paid_minor=assigned,
        other_paid_minor=cash_payroll-assigned,attributed_sessions=len(rows),
        unattributed_production_contributions=sum(
            r["contribution_id"] not in paid_ids for r in all_contributions),
        orders=[ProductionOrderPaidWages(order_id=k,paid_minor=v[0],paid_sessions=v[1])
                for k,v in sorted(totals.items())],
    )

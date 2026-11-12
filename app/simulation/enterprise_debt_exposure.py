"""Own-firm debt exposure from committed loan contracts, without world omniscience.

Credit default is not bankruptcy or a claim on another firm's cash.
This module only inspects the borrower's own contractual obligations.
"""
from __future__ import annotations

from datetime import datetime, timedelta

from pydantic import BaseModel, ConfigDict, Field

from app.domain.finance import EnterpriseLoan, LoanStatus


class PrivateDebtExposure(BaseModel):
    model_config=ConfigDict(extra="forbid")
    world_id: str
    organization_id: str
    currency: str
    active_loan_count: int = Field(ge=0)
    defaulted_loan_count: int = Field(ge=0)
    total_unpaid_minor: int = Field(ge=0)
    defaulted_unpaid_minor: int = Field(ge=0)
    scheduled_due_minor: int = Field(ge=0)
    credit_frozen: bool
    discretionary_procurement_frozen: bool


def own_debt_exposure(c, world_id: str, organization_id: str, at: datetime) -> PrivateDebtExposure:
    """Read-only own-borrower exposure at a *known* virtual instant.

    Defaulted principal plus contractual premium is preserved in the original
    outstanding total. Scheduled due is only the next active installment, never
    an invented acceleration or a compound-interest projection.
    """
    if not world_id or not organization_id or not isinstance(at,datetime):
        raise ValueError("Debt exposure requires an organization, world and virtual time.")
    row=c.execute("SELECT organization_json FROM organizations WHERE organization_id=? AND world_id=?",
                  (organization_id,world_id)).fetchone()
    if row is None:
        raise ValueError("Debt exposure is restricted to an existing world firm.")
    from app.domain.organization import Organization
    org=Organization.model_validate_json(row["organization_json"])
    if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='enterprise_loans'").fetchone():
        records=c.execute("""SELECT loan_json FROM enterprise_loans
            WHERE world_id=? AND borrower_organization_id=? ORDER BY loan_id""",
            (world_id,organization_id)).fetchall()
    else:
        records=[]
    active=defaulted=unpaid=defaulted_unpaid=due=0
    for record in records:
        loan=EnterpriseLoan.model_validate_json(record["loan_json"])
        if loan.borrower_organization_id!=organization_id or loan.world_id!=world_id:
            raise ValueError("Loan journal does not match borrower identity.")
        if loan.status not in (LoanStatus.ACTIVE,LoanStatus.DEFAULTED):
            continue
        if loan.status==LoanStatus.ACTIVE:
            active+=1
            next_due_at=loan.first_due_at+timedelta(
                seconds=loan.interval_seconds*loan.installment_index)
            if at>=next_due_at and loan.installment_index<loan.installment_count:
                installment=(loan.outstanding_minor if loan.installment_index==loan.installment_count-1
                             else min(loan.installment_minor,loan.outstanding_minor))
                due+=installment
        else:
            defaulted+=1
            defaulted_unpaid+=loan.outstanding_minor
        unpaid+=loan.outstanding_minor
    frozen=defaulted>0
    return PrivateDebtExposure(
        world_id=world_id,organization_id=organization_id,currency=org.currency,
        active_loan_count=active,defaulted_loan_count=defaulted,
        total_unpaid_minor=unpaid,defaulted_unpaid_minor=defaulted_unpaid,
        scheduled_due_minor=due,credit_frozen=frozen,
        discretionary_procurement_frozen=frozen,
    )

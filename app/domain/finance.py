"""Explicit, pre-funded enterprise loans and ledger-backed installments."""
from datetime import datetime
from enum import Enum
from pydantic import Field, model_validator
from app.domain.models import ACEModel, new_id, utc_now


class LoanStatus(str, Enum):
    OFFERED = "offered"
    ACTIVE = "active"
    DEFAULTED = "defaulted"
    REPAID = "repaid"
    CANCELLED = "cancelled"


class EnterpriseLoan(ACEModel):
    loan_id: str = Field(default_factory=new_id)
    world_id: str
    lender_organization_id: str
    borrower_organization_id: str
    principal_minor: int = Field(gt=0)
    total_due_minor: int = Field(gt=0)
    installment_minor: int = Field(gt=0)
    interval_seconds: int = Field(gt=0, le=365*86400)
    installment_count: int = Field(gt=0, le=120)
    paid_minor: int = Field(default=0, ge=0)
    installment_index: int = Field(default=0, ge=0)
    status: LoanStatus = LoanStatus.OFFERED
    offered_at: datetime = Field(default_factory=utc_now)
    acceptance_deadline: datetime
    first_due_at: datetime
    accepted_at: datetime | None = None
    last_paid_at: datetime | None = None
    defaulted_at: datetime | None = None
    settled_at: datetime | None = None
    idempotency_key: str = Field(min_length=1, max_length=180)

    @model_validator(mode="after")
    def valid_loan(self):
        if self.lender_organization_id == self.borrower_organization_id:
            raise ValueError("Loan counterparties must differ.")
        if self.total_due_minor < self.principal_minor:
            raise ValueError("Loan cannot owe less than principal.")
        if self.installment_minor * (self.installment_count - 1) >= self.total_due_minor:
            raise ValueError("Installment schedule must have positive final installment.")
        if self.paid_minor > self.total_due_minor or self.installment_index > self.installment_count:
            raise ValueError("Loan payment progress exceeds obligation.")
        if not self.offered_at < self.acceptance_deadline < self.first_due_at:
            raise ValueError("Loan deadlines must increase.")
        if self.status != LoanStatus.OFFERED and self.status != LoanStatus.CANCELLED and self.accepted_at is None:
            raise ValueError("Activated loan needs acceptance timestamp.")
        if self.status == LoanStatus.REPAID and (self.paid_minor != self.total_due_minor or self.settled_at is None):
            raise ValueError("Repaid loan must be paid in full.")
        if self.status == LoanStatus.DEFAULTED and self.defaulted_at is None:
            raise ValueError("Default needs timestamp.")
        return self

    @property
    def outstanding_minor(self) -> int:
        return self.total_due_minor - self.paid_minor

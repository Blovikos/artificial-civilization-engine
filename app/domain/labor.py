"""Employment, job application, and work-session records."""
from datetime import datetime
from enum import Enum

from pydantic import Field, model_validator

from app.domain.models import ACEModel, new_id, utc_now


class JobStatus(str, Enum):
    OPEN = "open"
    CLOSED = "closed"


class ApplicationStatus(str, Enum):
    PENDING = "pending"
    ACCEPTED = "accepted"
    DECLINED = "declined"
    WITHDRAWN = "withdrawn"


class EmploymentStatus(str, Enum):
    ACTIVE = "active"
    TERMINATED = "terminated"


class WorkSchedule(ACEModel):
    """Recurring weekly work hours expressed in simulation-local clock time."""
    weekdays: list[int] = Field(default_factory=lambda: [0, 1, 2, 3, 4])
    start_seconds_of_day: int = Field(default=9 * 3600, ge=0, le=86399)
    duration_seconds: int = Field(default=8 * 3600, ge=1, le=24 * 3600)
    break_duration_seconds: int = Field(default=3600, ge=0, le=6 * 3600)
    minimum_break_seconds: int = Field(default=15 * 60, ge=1, le=2 * 3600)
    max_continuous_work_seconds: int = Field(default=4 * 3600, ge=1, le=24 * 3600)
    overtime_limit_seconds: int = Field(default=0, ge=0, le=6 * 3600)
    grace_period_seconds: int = Field(default=15 * 60, ge=0, le=6 * 3600)

    @model_validator(mode="after")
    def validate_schedule(self):
        if not self.weekdays or len(self.weekdays) != len(set(self.weekdays)):
            raise ValueError("Work schedule weekdays must be non-empty and unique.")
        if any(day < 0 or day > 6 for day in self.weekdays):
            raise ValueError("Work schedule weekdays must use 0=Monday through 6=Sunday.")
        if self.break_duration_seconds > 0 and self.minimum_break_seconds > self.break_duration_seconds:
            raise ValueError("Minimum qualifying break cannot exceed the total break allowance.")
        if self.break_duration_seconds == 0 and self.max_continuous_work_seconds < self.duration_seconds + self.overtime_limit_seconds:
            raise ValueError("A schedule without breaks must permit its full paid work duration continuously.")
        return self


class WorkShiftStatus(str, Enum):
    SCHEDULED = "scheduled"
    ACTIVE = "active"
    COMPLETED = "completed"
    MISSED = "missed"
    CANCELLED = "cancelled"


class WorkShift(ACEModel):
    shift_id: str = Field(default_factory=new_id)
    world_id: str
    contract_id: str
    worker_character_id: str
    employer_character_id: str
    location_id: str
    starts_at: datetime
    ends_at: datetime
    overtime_ends_at: datetime
    status: WorkShiftStatus = WorkShiftStatus.SCHEDULED
    clocked_in_at: datetime | None = None
    clocked_out_at: datetime | None = None
    worked_seconds: int = Field(default=0, ge=0)
    break_seconds: int = Field(default=0, ge=0)
    overtime_seconds: int = Field(default=0, ge=0)
    continuous_work_seconds: int = Field(default=0, ge=0)

    @model_validator(mode="after")
    def validate_shift(self):
        if self.ends_at <= self.starts_at or self.overtime_ends_at < self.ends_at:
            raise ValueError("Work shift time bounds are invalid.")
        if self.status == WorkShiftStatus.ACTIVE and self.clocked_in_at is None:
            raise ValueError("An active shift requires a clock-in timestamp.")
        if self.status in {WorkShiftStatus.COMPLETED, WorkShiftStatus.MISSED, WorkShiftStatus.CANCELLED} and self.clocked_out_at is None and self.status != WorkShiftStatus.MISSED:
            raise ValueError("A finished shift requires a clock-out timestamp.")
        return self


class JobPosting(ACEModel):
    job_id: str = Field(default_factory=new_id)
    world_id: str
    employer_character_id: str
    employer_account_id: str
    employer_organization_id: str | None = None
    location_id: str
    title: str = Field(min_length=1, max_length=160)
    description: str = Field(default="", max_length=2000)
    currency: str = Field(min_length=3, max_length=3)
    hourly_wage_minor: int = Field(gt=0)
    required_skills: dict[str, float] = Field(default_factory=dict)
    work_schedule: WorkSchedule | None = None
    positions: int = Field(default=1, ge=1, le=1000)
    hired_count: int = Field(default=0, ge=0)
    status: JobStatus = JobStatus.OPEN
    created_at: datetime = Field(default_factory=utc_now)

    @model_validator(mode="after")
    def validate_posting(self):
        if self.currency != self.currency.upper() or not self.currency.isalpha():
            raise ValueError("Currency must be a three-letter uppercase code.")
        if self.hired_count > self.positions:
            raise ValueError("Hired count cannot exceed available positions.")
        if any(not key.strip() or not 0.0 <= value <= 1.0 for key, value in self.required_skills.items()):
            raise ValueError("Required skills need non-empty names and levels between 0 and 1.")
        if self.hired_count == self.positions and self.status == JobStatus.OPEN:
            self.status = JobStatus.CLOSED
        return self


class JobApplication(ACEModel):
    application_id: str = Field(default_factory=new_id)
    world_id: str
    job_id: str
    applicant_character_id: str
    status: ApplicationStatus = ApplicationStatus.PENDING
    applied_at: datetime = Field(default_factory=utc_now)
    resolved_at: datetime | None = None
    response_note: str = Field(default="", max_length=1000)


class EmploymentContract(ACEModel):
    contract_id: str = Field(default_factory=new_id)
    world_id: str
    job_id: str
    employer_character_id: str
    worker_character_id: str
    employer_account_id: str
    employer_organization_id: str | None = None
    worker_account_id: str
    location_id: str
    currency: str = Field(min_length=3, max_length=3)
    hourly_wage_minor: int = Field(gt=0)
    work_schedule: WorkSchedule | None = None
    status: EmploymentStatus = EmploymentStatus.ACTIVE
    started_at: datetime = Field(default_factory=utc_now)
    terminated_at: datetime | None = None
    accrued_work_seconds: int = Field(default=0, ge=0)
    paid_amount_minor: int = Field(default=0, ge=0)

    @model_validator(mode="after")
    def validate_contract(self):
        if self.employer_character_id == self.worker_character_id:
            raise ValueError("A character cannot employ themselves.")
        if self.currency != self.currency.upper() or not self.currency.isalpha():
            raise ValueError("Currency must be a three-letter uppercase code.")
        if self.status == EmploymentStatus.TERMINATED and self.terminated_at is None:
            raise ValueError("Terminated contracts require a termination timestamp.")
        return self


class WorkRecord(ACEModel):
    work_record_id: str = Field(default_factory=new_id)
    world_id: str
    contract_id: str
    worker_character_id: str
    location_id: str
    duration_seconds: int = Field(gt=0, le=24 * 60 * 60)
    occurred_at: datetime = Field(default_factory=utc_now)
    wage_paid_minor: int = Field(default=0, ge=0)
    transaction_id: str | None = None
    shift_id: str | None = None
    overtime_seconds: int = Field(default=0, ge=0)
    idempotency_key: str = Field(min_length=1, max_length=200)

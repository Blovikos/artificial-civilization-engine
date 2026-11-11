"""Organization and labor-driven enterprise production domain records."""
from datetime import datetime
from enum import Enum
from pydantic import Field, model_validator
from app.domain.models import ACEModel, new_id, utc_now
from app.domain.production import ProductionRecipe

class OrganizationStatus(str, Enum):
    ACTIVE="active"
    INSOLVENT="insolvent"
    DISSOLVED="dissolved"

class OrganizationRole(str, Enum):
    FOUNDER="founder"
    MANAGER="manager"
    WORKER="worker"

class Organization(ACEModel):
    organization_id: str = Field(default_factory=new_id)
    world_id: str
    name: str = Field(min_length=1,max_length=160)
    description: str = Field(default="",max_length=2000)
    currency: str = Field(min_length=3,max_length=3)
    treasury_account_id: str
    status: OrganizationStatus = OrganizationStatus.ACTIVE
    founded_at: datetime = Field(default_factory=utc_now)
    dissolved_at: datetime | None = None
    @model_validator(mode="after")
    def validate_currency(self):
        if self.currency != self.currency.upper() or not self.currency.isalpha():
            raise ValueError("Organization currency must be three uppercase letters.")
        if self.status == OrganizationStatus.DISSOLVED and self.dissolved_at is None:
            raise ValueError("Dissolved organizations require a timestamp.")
        return self

class OrganizationMembership(ACEModel):
    membership_id: str = Field(default_factory=new_id)
    world_id: str
    organization_id: str
    character_id: str
    role: OrganizationRole = OrganizationRole.WORKER
    joined_at: datetime = Field(default_factory=utc_now)
    left_at: datetime | None = None

class OrganizationFacility(ACEModel):
    facility_id: str = Field(default_factory=new_id)
    world_id: str
    organization_id: str
    location_id: str
    name: str = Field(min_length=1,max_length=160)
    facility_type: str = Field(min_length=1,max_length=100)
    parallel_order_capacity: int = Field(default=1,ge=1,le=1000)
    active: bool = True
    properties: dict[str,str|int|float|bool] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=utc_now)

class OrganizationResourceStack(ACEModel):
    stack_id: str = Field(default_factory=new_id)
    world_id: str
    organization_id: str
    location_id: str
    resource_type: str = Field(min_length=1,max_length=100)
    name: str = Field(min_length=1,max_length=200)
    quantity: int = Field(gt=0)
    unit: str = Field(min_length=1,max_length=32)
    # None means unknown historical or unpriced endowment, never zero-cost.
    inventory_cost_minor: int | None = Field(default=None,ge=0)
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

class OrganizationProductionStatus(str, Enum):
    ACTIVE="active"
    COMPLETED="completed"
    CANCELLED="cancelled"

class OrganizationProductionOrder(ACEModel):
    order_id: str = Field(default_factory=new_id)
    world_id: str
    organization_id: str
    facility_id: str
    recipe: ProductionRecipe
    required_labor_seconds: int = Field(gt=0,le=365*24*3600)
    completed_labor_seconds: int = Field(default=0,ge=0)
    required_skill: str | None = Field(default=None,max_length=100)
    minimum_skill_level: float = Field(default=0.0,ge=0.0,le=1.0)
    status: OrganizationProductionStatus = OrganizationProductionStatus.ACTIVE
    started_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)
    completed_at: datetime | None = None
    cancelled_at: datetime | None = None
    idempotency_key: str = Field(min_length=1,max_length=200)
    @model_validator(mode="after")
    def validate_progress(self):
        if self.completed_labor_seconds > self.required_labor_seconds:
            raise ValueError("Completed labor cannot exceed required labor.")
        if self.status == OrganizationProductionStatus.COMPLETED and (
            self.completed_labor_seconds != self.required_labor_seconds or self.completed_at is None
        ):
            raise ValueError("Completed order requires all labor and a completion timestamp.")
        if self.status == OrganizationProductionStatus.CANCELLED and self.cancelled_at is None:
            raise ValueError("Cancelled order requires a cancellation timestamp.")
        if self.required_skill is None and self.minimum_skill_level:
            raise ValueError("A minimum skill level requires a skill name.")
        return self

class OrganizationLaborContribution(ACEModel):
    contribution_id: str = Field(default_factory=new_id)
    world_id: str
    organization_id: str
    order_id: str
    character_id: str
    duration_seconds: int = Field(gt=0,le=24*3600)
    credited_labor_seconds: int = Field(gt=0)
    occurred_at: datetime = Field(default_factory=utc_now)
    idempotency_key: str = Field(min_length=1,max_length=200)

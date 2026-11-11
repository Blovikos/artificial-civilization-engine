"""Persisted multi-party trade obligation and escrow-backed freight lifecycle."""
from datetime import datetime
from enum import Enum
from pydantic import Field, model_validator
from app.domain.models import ACEModel, new_id, utc_now


class FreightStatus(str, Enum):
    OFFERED = "offered"
    FUNDED = "funded"
    IN_TRANSIT = "in_transit"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"
    DEFAULTED = "defaulted"


class FreightAgreement(ACEModel):
    agreement_id: str = Field(default_factory=new_id)
    world_id: str
    seller_organization_id: str
    buyer_organization_id: str
    carrier_organization_id: str
    source_facility_id: str
    destination_facility_id: str
    stack_id: str
    resource_type: str
    name: str
    unit: str
    quantity: int = Field(gt=0)
    goods_price_minor: int = Field(gt=0)
    freight_fee_minor: int = Field(ge=0)
    escrow_account_id: str | None = None
    route: list[str] = Field(min_length=2)
    status: FreightStatus = FreightStatus.OFFERED
    created_at: datetime = Field(default_factory=utc_now)
    acceptance_deadline: datetime
    dispatch_deadline: datetime
    accepted_at: datetime | None = None
    dispatched_at: datetime | None = None
    arrives_at: datetime | None = None
    completed_at: datetime | None = None
    cancelled_at: datetime | None = None
    defaulted_at: datetime | None = None
    driver_character_id: str | None = None
    received_stack_id: str | None = None
    idempotency_key: str = Field(min_length=1, max_length=180)

    @model_validator(mode="after")
    def validate_lifecycle(self):
        if len(set(self.route)) != len(self.route) or self.route[0] == self.route[-1]:
            raise ValueError("A freight route must not repeat locations.")
        if not self.created_at < self.acceptance_deadline <= self.dispatch_deadline:
            raise ValueError("Freight deadlines must follow proposal.")
        if self.status in {FreightStatus.FUNDED, FreightStatus.IN_TRANSIT, FreightStatus.DELIVERED}:
            if not self.escrow_account_id or not self.accepted_at:
                raise ValueError("Funded freight requires an acceptance and escrow.")
        if self.status in {FreightStatus.IN_TRANSIT, FreightStatus.DELIVERED}:
            if not self.dispatched_at or not self.arrives_at or not self.driver_character_id:
                raise ValueError("Dispatched freight requires a carrier driver and arrival time.")
        if self.status == FreightStatus.DELIVERED and (not self.received_stack_id or not self.completed_at):
            raise ValueError("Delivered freight requires inventory receipt and completion.")
        if self.status == FreightStatus.CANCELLED and not self.cancelled_at:
            raise ValueError("Cancelled freight requires a timestamp.")
        if self.status == FreightStatus.DEFAULTED and not self.defaulted_at:
            raise ValueError("Defaulted freight requires a timestamp.")
        return self

    @property
    def total_minor(self) -> int:
        return self.goods_price_minor + self.freight_fee_minor

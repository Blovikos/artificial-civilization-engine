"""Production demand and physically conserved organization shipments."""
from datetime import datetime
from enum import Enum
from pydantic import Field, model_validator
from app.domain.models import ACEModel, new_id, utc_now


class ShipmentStatus(str, Enum):
    IN_TRANSIT = "in_transit"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"


class OrganizationShipment(ACEModel):
    shipment_id: str = Field(default_factory=new_id)
    world_id: str
    organization_id: str
    dispatched_by_character_id: str
    source_facility_id: str
    destination_facility_id: str
    source_stack_id: str
    resource_type: str
    name: str
    unit: str
    quantity: int = Field(gt=0)
    route: list[str] = Field(min_length=2)
    dispatched_at: datetime = Field(default_factory=utc_now)
    arrives_at: datetime
    status: ShipmentStatus = ShipmentStatus.IN_TRANSIT
    delivered_at: datetime | None = None
    cancelled_at: datetime | None = None
    received_stack_id: str | None = None
    idempotency_key: str = Field(min_length=1, max_length=200)

    @model_validator(mode="after")
    def check_shipment(self):
        if self.route[0] == self.route[-1]:
            raise ValueError("Shipments require separate locations.")
        if self.arrives_at <= self.dispatched_at:
            raise ValueError("Shipment arrival must follow dispatch.")
        if self.status == ShipmentStatus.DELIVERED and (
            self.delivered_at is None or self.received_stack_id is None
        ):
            raise ValueError("Delivered shipments require a receipt.")
        if self.status == ShipmentStatus.CANCELLED and self.cancelled_at is None:
            raise ValueError("Cancelled shipments require a timestamp.")
        return self


class InputShortage(ACEModel):
    resource_type: str
    unit: str
    needed_quantity: int = Field(gt=0)
    available_quantity: int = Field(ge=0)
    inbound_quantity: int = Field(ge=0)
    shortage_quantity: int = Field(ge=0)


class ProductionSupplyPlan(ACEModel):
    organization_id: str
    facility_id: str
    recipe_id: str
    target_batches: int = Field(gt=0)
    shortages: list[InputShortage]
    can_start_now: bool

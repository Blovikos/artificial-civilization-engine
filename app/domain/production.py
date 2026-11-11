"""Persistent production recipe and process domain records."""
from datetime import datetime
from enum import Enum

from pydantic import Field, model_validator

from app.domain.models import ACEModel, new_id, utc_now


class ProductionStatus(str, Enum):
    ACTIVE = "active"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class ResourceRequirement(ACEModel):
    resource_type: str = Field(min_length=1, max_length=100)
    quantity: int = Field(gt=0)
    unit: str = Field(min_length=1, max_length=32)


class ProductionRecipe(ACEModel):
    """A concrete, versionable process definition supplied by the scenario."""

    recipe_id: str = Field(min_length=1, max_length=100)
    name: str = Field(min_length=1, max_length=200)
    inputs: list[ResourceRequirement] = Field(min_length=1)
    output_resource_type: str = Field(min_length=1, max_length=100)
    output_name: str = Field(min_length=1, max_length=200)
    output_quantity: int = Field(gt=0)
    output_unit: str = Field(min_length=1, max_length=32)
    duration_seconds: int = Field(gt=0, le=365 * 24 * 60 * 60)
    required_facility_type: str | None = Field(default=None, max_length=100)
    output_description: str = Field(default="", max_length=2000)
    output_properties: dict[str, str | int | float | bool] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_inputs(self):
        keys = [(item.resource_type, item.unit) for item in self.inputs]
        if len(keys) != len(set(keys)):
            raise ValueError("Recipe inputs must not repeat a resource type/unit pair.")
        return self


class ProductionOrder(ACEModel):
    order_id: str = Field(default_factory=new_id)
    world_id: str
    recipe: ProductionRecipe
    producer_character_id: str
    location_id: str
    status: ProductionStatus = ProductionStatus.ACTIVE
    elapsed_seconds: int = Field(default=0, ge=0)
    started_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)
    completed_at: datetime | None = None
    cancelled_at: datetime | None = None
    idempotency_key: str = Field(min_length=1, max_length=200)

    @model_validator(mode="after")
    def validate_lifecycle(self):
        if self.elapsed_seconds > self.recipe.duration_seconds:
            raise ValueError("Production elapsed time cannot exceed recipe duration.")
        if self.status == ProductionStatus.COMPLETED:
            if self.elapsed_seconds != self.recipe.duration_seconds or self.completed_at is None:
                raise ValueError("Completed production must have full progress and a completion time.")
        if self.status == ProductionStatus.CANCELLED and self.cancelled_at is None:
            raise ValueError("Cancelled production requires a cancellation time.")
        return self

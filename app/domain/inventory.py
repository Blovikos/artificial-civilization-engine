"""Inventory and stackable resource records for ACE."""
from datetime import datetime
from pydantic import Field, model_validator

from app.domain.models import ACEModel, new_id, utc_now


class ResourceStack(ACEModel):
    """A quantity of one fungible resource at a concrete world location.

    Quantity is an integer count in the resource's declared unit (for example,
    grams, millilitres, pieces, or game-specific units).
    """
    stack_id: str = Field(default_factory=new_id)
    world_id: str
    resource_type: str = Field(min_length=1, max_length=100)
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=2000)
    quantity: int = Field(gt=0)
    unit: str = Field(min_length=1, max_length=32)
    location_id: str
    owner_character_id: str | None = None
    is_carried: bool = True
    properties: dict[str, str | int | float | bool] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


class ResourceOfferStatus(str):
    ACTIVE = "active"
    SOLD = "sold"
    CANCELLED = "cancelled"


class ResourceOffer(ACEModel):
    offer_id: str = Field(default_factory=new_id)
    world_id: str
    seller_character_id: str
    seller_account_id: str
    stack_id: str
    location_id: str
    quantity: int = Field(gt=0)
    unit_price_minor: int = Field(gt=0)
    currency: str = Field(min_length=3, max_length=3)
    status: str = "active"
    buyer_character_id: str | None = None
    transaction_id: str | None = None
    created_at: datetime = Field(default_factory=utc_now)
    resolved_at: datetime | None = None

    @model_validator(mode="after")
    def validate_offer(self):
        if self.currency != self.currency.upper() or not self.currency.isalpha():
            raise ValueError("Currency must be a three-letter uppercase code.")
        if self.status not in {"active", "sold", "cancelled"}:
            raise ValueError("Invalid resource offer status.")
        if self.status == "sold" and (self.buyer_character_id is None or self.transaction_id is None):
            raise ValueError("Sold resource offers require a buyer and transaction.")
        return self

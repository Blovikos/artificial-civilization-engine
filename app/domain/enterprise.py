"""Validated local enterprise market, cash flow and operating decisions."""
from datetime import datetime
from enum import Enum
from typing import Literal, Protocol

from pydantic import Field, model_validator

from app.domain.models import ACEModel, new_id, utc_now


class EnterpriseOfferStatus(str, Enum):
    ACTIVE = "active"
    SOLD = "sold"
    CANCELLED = "cancelled"


class EnterpriseOffer(ACEModel):
    offer_id: str = Field(default_factory=new_id)
    world_id: str
    seller_organization_id: str
    stack_id: str
    location_id: str
    resource_type: str
    name: str
    unit: str
    quantity: int = Field(gt=0)
    remaining_quantity: int = Field(ge=0)
    unit_price_minor: int = Field(gt=0)
    currency: str = Field(min_length=3, max_length=3)
    status: EnterpriseOfferStatus = EnterpriseOfferStatus.ACTIVE
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=200)

    @model_validator(mode="after")
    def validate_offer(self):
        if self.remaining_quantity > self.quantity:
            raise ValueError("Remaining quantity cannot exceed listed quantity.")
        if (self.status == EnterpriseOfferStatus.SOLD) != (self.remaining_quantity == 0):
            raise ValueError("A fully sold offer must have zero remaining stock.")
        return self


class EnterprisePurchase(ACEModel):
    purchase_id: str = Field(default_factory=new_id)
    world_id: str
    offer_id: str
    buyer_character_id: str
    buyer_organization_id: str | None = None
    receiving_facility_id: str | None = None
    quantity: int = Field(gt=0)
    amount_minor: int = Field(gt=0)
    # Historical endowment with no cost attribution stays unknown.
    seller_inventory_cost_minor: int | None = Field(default=None,ge=0)
    transaction_id: str
    received_stack_id: str
    idempotency_key: str = Field(min_length=1, max_length=200)
    occurred_at: datetime = Field(default_factory=utc_now)


class EnterpriseCashFlow(ACEModel):
    organization_id: str
    currency: str
    treasury_balance_minor: int
    sales_minor: int = Field(ge=0)
    procurement_minor: int = Field(ge=0)
    operating_cost_minor: int = Field(ge=0)
    payroll_minor: int = Field(ge=0)
    other_inflow_minor: int = Field(ge=0)
    other_outflow_minor: int = Field(ge=0)
    net_flow_minor: int


class EnterpriseCostReport(ACEModel):
    """Known inventory costs only, not net profit or complete P&L."""
    organization_id: str
    currency: str
    total_sale_revenue_minor: int = Field(ge=0)
    costed_sale_revenue_minor: int = Field(ge=0)
    known_inventory_cost_minor: int = Field(ge=0)
    uncosted_sale_count: int = Field(ge=0)
    known_gross_margin_minor: int
    complete_inventory_cost_coverage: bool


class EnterpriseDecision(ACEModel):
    action: Literal["list", "cancel", "reprice", "buy", "expense", "assess", "pause_production", "resume_production", "no_action"]
    stack_id: str | None = None
    offer_id: str | None = None
    quantity: int | None = Field(default=None, gt=0)
    unit_price_minor: int | None = Field(default=None, gt=0)
    facility_id: str | None = None
    expense_account_id: str | None = None
    expense_amount_minor: int | None = Field(default=None, gt=0)
    expense_reason: str | None = Field(default=None, max_length=240)
    reserve_target_minor: int | None = Field(default=None, ge=0)
    production_policy_reason: str | None = Field(default=None,max_length=240)
    rationale: str = Field(default="", max_length=1000)


class EnterpriseRequest(ACEModel):
    """Only organization records and locally discoverable offers; no private cognition."""
    organization_id: str
    manager_character_id: str
    location_id: str
    simulation_time: datetime
    currency: str
    treasury_balance_minor: int
    organization_status: str
    resources: list[dict]
    local_offers: list[EnterpriseOffer]
    active_orders: list[str]
    facility_ids: list[str]
    local_demand: list[dict] = Field(default_factory=list)
    owned_active_offers: list[dict] = Field(default_factory=list)
    # Borrower-owned aggregate contract risk; never lender wallets or world balances.
    own_debt_exposure: dict = Field(default_factory=dict)
    own_production_continuity: dict = Field(default_factory=dict)


class EnterpriseDecisionProvider(Protocol):
    def decide(self, request: EnterpriseRequest) -> EnterpriseDecision:
        """Propose a bounded action; never mutate world state."""

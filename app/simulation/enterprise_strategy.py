"""Deterministic bounded enterprise inventory strategy; works without any LLM.

Inputs are strictly the same EnterpriseRequest supplied to replaceable providers:
owned stocks, locally advertised offers, and budget. Private beliefs/memories and
unobserved distant prices are never fetched.
"""
from pydantic import BaseModel, ConfigDict, Field
from app.domain.enterprise import EnterpriseDecision, EnterpriseRequest


class StrategyPolicy(BaseModel):
    model_config=ConfigDict(extra="forbid")
    target_resources: dict[str,int] = Field(default_factory=dict)
    sale_prices_minor: dict[str,int] = Field(default_factory=dict)
    reserve_minor: int = Field(default=0,ge=0)
    purchase_limit_minor: int = Field(default=10000,ge=0)
    max_purchase_quantity: int = Field(default=100,ge=1)
    max_offer_quantity: int = Field(default=100,ge=1)

    def model_post_init(self,__context):
        if any(not k or type(v) is not int or v<0 for k,v in self.target_resources.items()):
            raise ValueError("Targets must be nonnegative integer quantities by resource.")
        if any(not k or type(v) is not int or v<=0 for k,v in self.sale_prices_minor.items()):
            raise ValueError("Sale prices must be positive integers.")


class RuleBasedEnterpriseProvider:
    """Conservative inventory-target policy; authoritative services reject stale offers."""

    def __init__(self, policies: dict[str,StrategyPolicy]):
        self.policies=policies

    def decide(self,request: EnterpriseRequest) -> EnterpriseDecision:
        policy=self.policies.get(request.organization_id)
        if policy is None or request.organization_status!="active":
            return EnterpriseDecision(action="no_action",rationale="No active enterprise policy.")
        owned={}
        for s in request.resources:
            resource=s["resource_type"]
            owned[resource]=owned.get(resource,0)+s["quantity"]
        budget=max(0,min(request.treasury_balance_minor-policy.reserve_minor,
                         policy.purchase_limit_minor))
        if request.facility_ids and budget>0 and not request.own_debt_exposure.get('discretionary_procurement_frozen',False):
            offers=sorted(
                (o for o in request.local_offers
                 if o.seller_organization_id!=request.organization_id
                 and o.resource_type in policy.target_resources
                 and o.remaining_quantity>0
                 and owned.get(o.resource_type,0)<policy.target_resources[o.resource_type]),
                key=lambda o:(o.unit_price_minor,o.offer_id),
            )
            for offer in offers:
                gap=policy.target_resources[offer.resource_type]-owned.get(offer.resource_type,0)
                quantity=min(gap,offer.remaining_quantity,
                             budget//offer.unit_price_minor,policy.max_purchase_quantity)
                if quantity>=1:
                    return EnterpriseDecision(action="buy",offer_id=offer.offer_id,
                        quantity=quantity,facility_id=sorted(request.facility_ids)[0],
                        rationale="Purchase affordable local inputs below target.")
        if request.facility_ids:
            for stock in sorted(request.resources,key=lambda s:s["stack_id"]):
                resource=stock["resource_type"]
                price=policy.sale_prices_minor.get(resource)
                if price is None:
                    continue
                excess=owned.get(resource,0)-policy.target_resources.get(resource,0)
                quantity=min(excess,stock.get("available_quantity",stock["quantity"]),
                             policy.max_offer_quantity)
                if quantity>0:
                    return EnterpriseDecision(action="list",stack_id=stock["stack_id"],
                        quantity=quantity,unit_price_minor=price,
                        rationale="Offer surplus inventory above target.")
        return EnterpriseDecision(action="no_action",rationale="No affordable or surplus local action.")

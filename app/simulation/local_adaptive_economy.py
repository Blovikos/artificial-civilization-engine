"""Non-LLM local adaptive enterprise policy; proposals never mutate authoritative state.

Only current own inventory and active offers, published local demand, and the
firm's own treasury are visible to the strategy. Real-world environment is
inspected only through an explicitly local renewable source observation.
"""
from dataclasses import dataclass
from app.domain.enterprise import EnterpriseDecision, EnterpriseRequest


@dataclass(frozen=True)
class LocalSourceView:
    source_id: str
    location_id: str
    resource_type: str
    available_quantity: int


def choose_local_harvest(source: LocalSourceView, location_id: str,
                         available_owned_units: int, target_units: int = 2) -> int:
    """Bounded local production reserve; never see other firms' inventory."""
    if source.location_id != location_id or target_units <= 0:
        return 0
    return min(source.available_quantity, max(0, target_units-available_owned_units))


class AdaptiveEnterpriseProvider:
    """Finite-price retailer reacting to aggregate public demand and own stock.

    A company can reprice an owned offer, place unreserved manufactured stock
    on the local market, or do nothing. No provider gets private buyer wallets.
    """
    def __init__(self, output_resource_type: str, initial_price_minor: int = 95,
                 *, paired_order=None):
        if not output_resource_type or type(initial_price_minor) is not int or initial_price_minor<=0:
            raise ValueError("Invalid adaptive local firm policy.")
        self.output_resource_type=output_resource_type
        self.initial_price_minor=initial_price_minor
        self.paired_order=paired_order

    def decide(self, request: EnterpriseRequest) -> EnterpriseDecision:
        if request.organization_status!="active" or not request.facility_ids:
            return EnterpriseDecision(action="no_action",rationale="Firm cannot transact.")
        demand=[d for d in request.local_demand
                if d["resource_type"]==self.output_resource_type]
        if not demand:
            return EnterpriseDecision(action="no_action",rationale="No locally advertised demand.")
        # Published price ceilings are public, but private wallet balances are not.
        ceiling=min(int(d["max_unit_price_minor"]) for d in demand)
        # Protect repeat sales when cash is scarce; do not fabricate purchases.
        price=max(1,min(ceiling,self.initial_price_minor))
        if request.treasury_balance_minor<200:
            price=min(ceiling,max(price,110))
        own=[o for o in request.owned_active_offers
             if o["resource_type"]==self.output_resource_type and o["remaining_quantity"]>0]
        ordered_own = (self.paired_order.sort_owned_offer_views(own, request.local_offers)
                       if self.paired_order is not None else
                       sorted(own,key=lambda o:o["offer_id"]))
        for offer in ordered_own:
            if offer["unit_price_minor"]!=price:
                return EnterpriseDecision(action="reprice",offer_id=offer["offer_id"],
                    unit_price_minor=price,rationale="Adjust own price to local public demand and cash.")
        ordered_stocks = (self.paired_order.sort_own_stock_views(request.resources)
                          if self.paired_order is not None else
                          sorted(request.resources,key=lambda x:x["stack_id"]))
        for stock in ordered_stocks:
            if stock["resource_type"]!=self.output_resource_type:
                continue
            available=stock.get("available_quantity",0)
            if available>0:
                return EnterpriseDecision(action="list",stack_id=stock["stack_id"],
                    quantity=min(available,3),unit_price_minor=price,
                    rationale="Sell own free stock to locally advertised customers.")
        return EnterpriseDecision(action="no_action",rationale="No unreserved output for local demand.")

"""Public, bounded market opportunity cues for replaceable enterprise providers.

Signals summarize only facts already present in one manager's EnterpriseRequest.
They are not commands, don't expose private memories or query remote SQL, and
cannot bypass EnterpriseEngine's authoritative stock and payment checks.
"""
from app.domain.enterprise import EnterpriseRequest


def summarize_local_opportunities(request: EnterpriseRequest) -> dict:
    """Return small auditable candidates to help LLM weigh action vs inaction."""
    if request.organization_status!="active":
        return {"possible_actions":[],"reason":"organization_inactive"}
    options=[]
    continuity=request.own_production_continuity
    if request.facility_ids:
        if continuity.get("manager_paused",False):
            options.append({"action":"resume_production",
                "new_orders_allowed_after_resume":not continuity.get("blocked_by_default",False),
                "note":"Resume the firm's own production policy. Real default restrictions remain enforced."})
        else:
            options.append({"action":"pause_production",
                "note":"Voluntarily stop initiating NEW production orders; existing ones continue."})
        for stock in sorted(request.resources,key=lambda x:str(x.get("stack_id","")))[:4]:
            quantity=stock.get("available_quantity",stock.get("quantity"))
            if (type(quantity) is int and quantity>0 and
                isinstance(stock.get("stack_id"),str)):
                # Listing price is a choice; nothing here claims the seller
                # has observed a buyer's willingness to pay.
                matches=[o.unit_price_minor for o in request.local_offers
                         if o.resource_type==stock.get("resource_type")
                         and o.unit==stock.get("unit") and o.unit_price_minor>0]
                options.append({"action":"list","stack_id":stock["stack_id"],
                    "maximum_unreserved_quantity":quantity,
                    "local_reference_price_minor":min(matches) if matches else None,
                    "note":"Quantity already excludes active stock reservations; choose a valid positive price."})
        for offer in sorted(request.local_offers,key=lambda x:(x.unit_price_minor,x.offer_id)):
            if request.own_debt_exposure.get('discretionary_procurement_frozen',False):
                break
            if len(options)>=8:
                break
            if offer.seller_organization_id==request.organization_id:
                continue
            quantity=min(offer.remaining_quantity, request.treasury_balance_minor//offer.unit_price_minor)
            if quantity>0:
                options.append({"action":"buy","offer_id":offer.offer_id,
                                "facility_id":sorted(request.facility_ids)[0],
                                "maximum_affordable_quantity":min(quantity,100),
                                "resource_type":offer.resource_type,
                                "unit_price_minor":offer.unit_price_minor,
                                "note":"Buy only if this input benefits your organization."})
    return {"visible_local_demand":request.local_demand,
            "owned_active_offers":request.owned_active_offers,
            "possible_actions":options[:8],
            "reason":"Candidates use known stock and public local offers only; no_action remains valid."}

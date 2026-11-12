"""Observer-only, actor-local wage-to-food reachability diagnostics.

Aggregate after authoritative morning care and local firm offers, but before
voluntary household shopping. Does not propose purchases, mutate accounts or
expose other households' wallets to an agent.
"""
from __future__ import annotations

from collections import Counter

from app.simulation.autonomous_households import HouseholdRequest


_BUCKETS=("not_hungry","already_owned_paid_food","no_local_flour_offer",
          "unaffordable_local_flour","affordable_local_flour")


def food_purchase_reachability(requests: list[HouseholdRequest]) -> dict:
    """Mutually exclusive snapshot of **opportunity**, not actual sales.

    Affordability uses the individual's true wallet and own visible offers;
    no public advertised willingness-to-pay ceiling can substitute for cash.
    """
    if any(not isinstance(r,HouseholdRequest) or r.opportunity!="purchase"
           for r in requests):
        raise ValueError("Observer requires genuine local purchase opportunities.")
    ids=[r.character_id for r in requests]
    if len(set(ids))!=len(ids):
        raise ValueError("Cannot double count a private household.")
    groups=Counter({key:0 for key in _BUCKETS})
    total_wallet=0
    hungry_without_food=0
    hungry_wallet=0
    hungry_with_offer=0
    units_local=0
    for request in requests:
        total_wallet+=request.wallet_minor
        local=[o for o in request.offers
               if o.resource_type=="flour" and o.unit=="units"
               and o.location_id==request.location_id and o.remaining_quantity>0]
        # Local offer quantity is per-individual visibility, not aggregate
        # distinct marketplace stock, therefore never sum it into inventory.
        if request.hunger<0.4:
            label="not_hungry"
        elif request.owned_paid_flour>0:
            label="already_owned_paid_food"
        else:
            hungry_without_food+=1
            hungry_wallet+=request.wallet_minor
            if not local:
                label="no_local_flour_offer"
            else:
                hungry_with_offer+=1
                if any(o.unit_price_minor<=request.wallet_minor for o in local):
                    label="affordable_local_flour"
                else:
                    label="unaffordable_local_flour"
        groups[label]+=1
    assert sum(groups.values())==len(requests)
    assert hungry_without_food==sum(groups[k] for k in (
        "no_local_flour_offer","unaffordable_local_flour",
        "affordable_local_flour"))
    return {
        "observed_households":len(requests),
        "purchase_opportunity_categories":dict(groups),
        "hungry_without_paid_food_households":hungry_without_food,
        "hungry_without_paid_food_wallet_minor":hungry_wallet,
        "hungry_with_local_food_offer":hungry_with_offer,
        "all_observed_wallet_minor":total_wallet,
        "potential_affordable_buyers":groups["affordable_local_flour"],
        "limitations":[
            "Actor-local wallet totals are aggregated by observer only and never sent to enterprise providers.",
            "A locally affordable listing is not a completed sale, product reservation or voluntary choice.",
            "One offer can be visible to multiple individuals; categories are not available stock units.",
            "This is a point-in-time pre-purchase snapshot, not a full daily causal mediation proof.",
        ],
    }


def summarize_circulation(days: list[dict]) -> dict:
    """Aggregate named daily snapshots with no hidden actor-level records."""
    if not days:
        raise ValueError("A circulation report needs at least one simulated day.")
    total=Counter({key:0 for key in _BUCKETS})
    paid=0
    opportunities=0
    forced_absence=0
    refusal=0
    no_production=0
    rejected_offers=0
    for index,day in enumerate(days,1):
        if day["day"]!=index:
            raise AssertionError("Daily circulation checkpoints must be continuous.")
        snapshot=day["purchase_reachability"]
        buckets=snapshot["purchase_opportunity_categories"]
        if set(buckets)!=set(_BUCKETS) or sum(buckets.values())!=snapshot["observed_households"]:
            raise AssertionError("Invalid household reachability partition.")
        total.update(buckets)
        paid+=day["paid_orders"]
        opportunities+=day["work_opportunities_issued"]
        forced_absence+=day["work_refusal_physiology"]
        refusal+=day["voluntary_work_declines"]
        no_production+=day["production_unavailable"]
        rejected_offers+=day["rejected_offers"]
        if day["paid_orders"]>snapshot["observed_households"]:
            raise AssertionError("Paid purchases exceeded individual daily opportunities.")
    return {
        "household_opportunity_person_days":sum(total.values()),
        "purchase_opportunity_person_days_by_barrier":dict(total),
        "potential_affordable_buyers_person_days":total["affordable_local_flour"],
        "actual_paid_orders":paid,
        "issued_work_opportunities":opportunities,
        "physiological_work_refusals":forced_absence,
        "voluntary_work_declines":refusal,
        "production_unavailable":no_production,
        "rejected_enterprise_offer_decisions":rejected_offers,
        "interpretation":(
            "Affordable opportunities can be larger than realized purchases. "
            "No local listing, insufficient household cash, physiology and "
            "production are distinct observable bottlenecks, not proven root causes."
        ),
    }

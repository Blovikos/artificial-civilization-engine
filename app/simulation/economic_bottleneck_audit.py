"""Aggregate economic food-access diagnostics; never exposed to actor providers.

This investigator-only audit reads actor-private requests independently and emits
only aggregate totals. It never changes economic state or invents agent knowledge.
"""
from __future__ import annotations

from collections import Counter
from typing import Iterable

from app.simulation.autonomous_households import HouseholdRequest


def classify_food_access(
    requests: Iterable[HouseholdRequest], *, protected_cash_minor: int = 0,
) -> dict[str, int]:
    """Classify mutually exclusive current nutritional access bottlenecks.

    An *available* offer must be local, active (represented by current request
    offers), have stock, and sell the requested food unit. This is a snapshot:
    an affordable unit can still be bought by another customer before sale.
    """
    if type(protected_cash_minor) is not int or protected_cash_minor < 0:
        raise ValueError("Protected household cash must be nonnegative.")
    counts: Counter[str] = Counter()
    observed: set[str] = set()
    for request in requests:
        if request.character_id in observed:
            raise ValueError("Food audit actor IDs must be unique.")
        observed.add(request.character_id)
        counts["residents"] += 1
        if request.hunger >= 0.75:
            counts["severe_hunger"] += 1
        if request.owned_paid_flour > 0:
            counts["has_paid_food"] += 1
        if request.hunger < 0.4:
            counts["not_currently_hungry"] += 1
            continue
        counts["hungry"] += 1
        if request.owned_paid_flour > 0:
            counts["hungry_with_paid_food"] += 1
            continue
        counts["hungry_without_paid_food"] += 1
        local_offers = [
            offer for offer in request.offers
            if offer.location_id == request.location_id
            and offer.resource_type == "flour" and offer.unit == "units"
            and offer.remaining_quantity > 0
        ]
        if not local_offers:
            counts["no_local_offer"] += 1
            continue
        counts["local_offer_available"] += 1
        if any(offer.unit_price_minor + protected_cash_minor <= request.wallet_minor
               for offer in local_offers):
            counts["offer_affordable"] += 1
        else:
            counts["offer_not_affordable"] += 1

    fields = (
        "residents", "hungry", "severe_hunger", "has_paid_food",
        "not_currently_hungry", "hungry_with_paid_food",
        "hungry_without_paid_food", "no_local_offer",
        "local_offer_available", "offer_affordable", "offer_not_affordable",
    )
    result = {field: counts[field] for field in fields}
    assert (result["hungry"] ==
            result["hungry_with_paid_food"] + result["hungry_without_paid_food"])
    assert (result["hungry_without_paid_food"] ==
            result["no_local_offer"] + result["offer_affordable"] +
            result["offer_not_affordable"])
    return result


def summarize_access_days(daily: list[dict]) -> dict[str, int | None]:
    """Quantify *exposure* to blocked food access; never claim causation."""
    if not daily:
        raise ValueError("Economic bottleneck summary needs at least one day.")
    keys = ("hungry_without_paid_food", "no_local_offer",
            "offer_not_affordable", "offer_affordable",
            "hungry_with_paid_food", "severe_hunger")
    totals = {f"person_days_{key}": 0 for key in keys}
    last_work = last_sale = None
    for item in daily:
        diagnostic = item["household_access"]
        for key in keys:
            totals[f"person_days_{key}"] += diagnostic[key]
        if item.get("work_completed", 0) > 0:
            last_work = item["day"]
        if item.get("paid_orders", 0) > 0:
            last_sale = item["day"]
    return {
        **totals,
        "last_production_day": last_work,
        "last_paid_purchase_day": last_sale,
    }

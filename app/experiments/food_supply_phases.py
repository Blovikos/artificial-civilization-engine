"""Observer-only physical flour pipeline snapshots for the renewable ACE experiment.

No decision provider receives this information. Read committed SQLite records only;
never reserve, release, publish, credit, or allocate stock here.
"""
from __future__ import annotations

from collections import Counter

from app.domain.enterprise import EnterpriseOffer
from app.domain.organization import OrganizationResourceStack


def flour_supply_snapshot(store, world_id: str) -> dict:
    """Count distinct physical company stock and independently reserved units.

    Offer quantities are a subset of stock, not additional goods. Unlisted and
    unreserved stock is not the same as an accessible or affordable listing.
    """
    by_location = {}
    with store._connect() as c:
        stocks = c.execute(
            "SELECT stack_json FROM organization_resources WHERE world_id=?",
            (world_id,),
        ).fetchall()
        offer_rows = c.execute(
            "SELECT offer_json FROM enterprise_offers WHERE world_id=? AND status='active'",
            (world_id,),
        ).fetchall()
        offers = [EnterpriseOffer.model_validate_json(row["offer_json"])
                  for row in offer_rows]
        reservations = Counter()
        for offer in offers:
            if offer.resource_type == "flour" and offer.unit == "units":
                reservations[offer.stack_id] += offer.remaining_quantity
                bucket = by_location.setdefault(offer.location_id, {
                    "physical_units": 0, "active_offer_units": 0,
                    "unlisted_unreserved_units": 0, "production_reserved_units": 0,
                    "active_offer_count": 0,
                })
                bucket["active_offer_units"] += offer.remaining_quantity
                bucket["active_offer_count"] += 1
        production = Counter()
        for row in c.execute(
            """SELECT r.stack_id, SUM(r.quantity) AS quantity
               FROM organization_production_reservations r
               JOIN organization_resources s ON s.stack_id=r.stack_id
               WHERE s.world_id=? GROUP BY r.stack_id""", (world_id,)
        ):
            production[row["stack_id"]] += row["quantity"]
        # Physical stock already includes goods held for sale and production.
        # Freight reservations are omitted from free units unless proven absent.
        freight = Counter()
        if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='freight_agreements'").fetchone():
            from app.domain.freight import FreightAgreement
            for row in c.execute(
                "SELECT agreement_json FROM freight_agreements WHERE status IN ('offered','funded')"
            ):
                agreement = FreightAgreement.model_validate_json(row["agreement_json"])
                freight[agreement.stack_id] += agreement.quantity
        for row in stocks:
            stack = OrganizationResourceStack.model_validate_json(row["stack_json"])
            if stack.resource_type != "flour" or stack.unit != "units":
                continue
            bucket = by_location.setdefault(stack.location_id, {
                "physical_units": 0, "active_offer_units": 0,
                "unlisted_unreserved_units": 0, "production_reserved_units": 0,
                "active_offer_count": 0,
            })
            reserved = reservations[stack.stack_id] + production[stack.stack_id] + freight[stack.stack_id]
            if reserved > stack.quantity:
                raise AssertionError("Flour reservations exceed committed physical stock.")
            bucket["physical_units"] += stack.quantity
            bucket["production_reserved_units"] += production[stack.stack_id]
            bucket["unlisted_unreserved_units"] += stack.quantity - reserved
    # No organization, character, facility, stack, wallet or offer IDs appear.
    totals = {
        field: sum(bucket[field] for bucket in by_location.values())
        for field in ("physical_units", "active_offer_units", "unlisted_unreserved_units",
                      "production_reserved_units", "active_offer_count")
    }
    totals["location_count_with_stock_or_offers"] = len(by_location)
    totals["locations_with_active_offers"] = sum(
        bucket["active_offer_units"] > 0 for bucket in by_location.values()
    )
    totals["locations_with_unlisted_units"] = sum(
        bucket["unlisted_unreserved_units"] > 0 for bucket in by_location.values()
    )
    return totals


def summarize_flour_supply_phases(days: list[dict]) -> dict:
    """Report phase-specific stock, not a claim of distinct causal mechanisms."""
    if not days:
        raise ValueError("At least one daily supply audit is required.")
    phases = ("before_prework", "after_listing", "after_household_market")
    output = {}
    for phase in phases:
        observations = [day["flour_supply_phases"][phase] for day in days]
        output[phase] = {
            "days_without_active_offer": sum(x["active_offer_units"] == 0 for x in observations),
            "days_with_unlisted_free_stock": sum(x["unlisted_unreserved_units"] > 0 for x in observations),
            "total_observed_active_offer_unit_days": sum(x["active_offer_units"] for x in observations),
            "total_observed_physical_unit_days": sum(x["physical_units"] for x in observations),
        }
    return {
        "phases": output,
        "limitations": [
            "These are aggregate committed-state observations at three different times each day.",
            "An active offer may be distant or unaffordable to an individual resident.",
            "Stock offered for sale is still included in physical stock; unit-days are not new production.",
            "This audit cannot itself prove why a worker declined or a household did not purchase.",
        ],
    }

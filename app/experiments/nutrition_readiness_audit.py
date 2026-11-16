"""Observer-only, actor-limited food opportunities before physiological crisis.

Return anonymous counts only; never send this world-level report to any
individual or organization decision provider.
"""
from __future__ import annotations

from collections import Counter

from app.simulation.autonomous_households import HouseholdRequest

FOOD_CATEGORIES = (
    "not_hungry", "owned_paid_food", "affordable_local_offer",
    "unaffordable_local_offer", "no_local_offer",
)


def classify_nutrition_opportunity(request: HouseholdRequest) -> str:
    if not isinstance(request, HouseholdRequest) or request.opportunity != "purchase":
        raise ValueError("Observer needs a real actor-local purchase opportunity.")
    if request.hunger < 0.4:
        return "not_hungry"
    if request.owned_paid_flour:
        return "owned_paid_food"
    local = [
        offer for offer in request.offers if offer.location_id == request.location_id
        and offer.resource_type == "flour" and offer.unit == "units"
        and offer.remaining_quantity > 0
    ]
    if not local:
        return "no_local_offer"
    if any(offer.unit_price_minor <= request.wallet_minor for offer in local):
        return "affordable_local_offer"
    return "unaffordable_local_offer"


def nutrition_readiness_snapshot(store, world_id: str, requests: list[HouseholdRequest],
                                 worker_ids: set[str]) -> dict:
    """Count first-hand local views and worker body gates, without IDs or balances."""
    actor_ids = [r.character_id for r in requests]
    if len(set(actor_ids)) != len(actor_ids) or not worker_ids.issubset(set(actor_ids)):
        raise ValueError("Every worker must have one unique local opportunity view.")
    categories = Counter({key: 0 for key in FOOD_CATEGORIES})
    worker_categories = Counter({key: 0 for key in FOOD_CATEGORIES})
    sums = Counter()
    for request in requests:
        actor = store.load_character(request.character_id)
        if (actor is None or actor.world_id != world_id
                or request.location_id != actor.body.location_id
                or abs(request.hunger - actor.body.hunger) > 1e-6):
            raise ValueError("Cannot audit stale or cross-world food experience.")
        category = classify_nutrition_opportunity(request)
        categories[category] += 1
        if request.character_id in worker_ids:
            worker_categories[category] += 1
            sums["workers_observed"] += 1
            sums["approaching_hunger_gate"] += int(0.75 <= request.hunger <= 0.9)
            sums["past_hunger_gate"] += int(request.hunger > 0.9)
            sums["below_energy_gate"] += int(actor.body.energy < 0.2)
            sums["physically_ready"] += int(
                request.hunger <= 0.9 and actor.body.energy >= 0.2
            )
    assert sum(categories.values()) == len(requests)
    assert sum(worker_categories.values()) == len(worker_ids)
    return {
        "observed_residents": len(requests),
        "workers_observed": sums["workers_observed"],
        "categories": dict(categories),
        "worker_categories": dict(worker_categories),
        "workers_approaching_hunger_gate": sums["approaching_hunger_gate"],
        "workers_past_hunger_gate": sums["past_hunger_gate"],
        "workers_below_energy_gate": sums["below_energy_gate"],
        "workers_body_ready": sums["physically_ready"],
    }


def summarize_nutrition_readiness(days: list[dict]) -> dict:
    if not days or any(row["day"] != i for i, row in enumerate(days, 1)):
        raise ValueError("Nutrition audit needs contiguous ordered days.")

    def aggregate(rows, phase):
        categories, workers, totals = Counter(), Counter(), Counter()
        for row in rows:
            snap = row["nutrition_readiness"][phase]
            if (sum(snap["categories"].values()) != snap["observed_residents"]
                    or sum(snap["worker_categories"].values()) != snap["workers_observed"]):
                raise AssertionError("Observed opportunity categories do not reconcile.")
            categories.update(snap["categories"])
            workers.update(snap["worker_categories"])
            for key in (
                "observed_residents", "workers_observed",
                "workers_approaching_hunger_gate", "workers_past_hunger_gate",
                "workers_below_energy_gate", "workers_body_ready",
            ):
                totals[key] += snap[key]
        return {
            **dict(totals), "categories": dict(sorted(categories.items())),
            "worker_categories": dict(sorted(workers.items())),
        }

    return {
        "overall": {phase: aggregate(days,phase)
                    for phase in ("before_morning_market","after_afternoon_market")},
        "last_ten_days": {phase: aggregate(days[-10:],phase)
                          for phase in ("before_morning_market","after_afternoon_market")},
        "limitations": [
            "Only actor-owned personal food and local offers are sampled.",
            "An affordable quote is neither a guaranteed purchase nor an eaten meal.",
            "Risk gates are descriptive; the observer cannot infer their unique cause.",
            "Two phases occur at different real world times; this is not causal mediation.",
        ],
    }

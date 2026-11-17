"""Compare real paid food and regenerative production in 12 small communities.

This is an opt-in physical feasibility experiment, not a scripted success.
All sales, wages, extraction and food consumption use authoritative services.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from app.experiments.renewable_economy import renewable_trial


def _outcome(report: dict) -> dict:
    days = report["daily"]
    sources = report["sources"]
    if not report["money_conserved"] or report["funding_during_run_minor"]:
        raise AssertionError("Livelihood study cannot mint money during the run.")
    if not all(entry["reconciles"] for entry in report["enterprise_cash_bridges"]):
        raise AssertionError("Company ledger did not reconcile.")
    if any(report["opening_public_provisions"].values()) or any(
        report["closing_public_provisions"].values()
    ):
        raise AssertionError("There must be no free public food.")
    if sum(day["harvested"] for day in days) != sum(
        source["harvested_quantity"] for source in sources
    ):
        raise AssertionError("Ecological receipts did not match committed extraction.")
    if sum(day["flour_eaten"] for day in days) > sum(
        day["paid_orders"] for day in days
    ):
        raise AssertionError("Paid food consumption exceeds purchases.")
    return {
        "capacity_bounds": report["food_livelihood_bounds"],
        "source_opening": sum(s["opening_quantity"] for s in sources),
        "source_regenerated": sum(s["regenerated_quantity"] for s in sources),
        "source_harvested": sum(s["harvested_quantity"] for s in sources),
        "work_completed": sum(d["work_completed"] for d in days),
        "paid_purchases": sum(d["paid_orders"] for d in days),
        "paid_meals": sum(d["flour_eaten"] for d in days),
        "severe_hunger_person_days": report["household_access_summary"]["person_days_severe_hunger"],
        "last_ten_work": sum(d["work_completed"] for d in days[-10:]),
        "last_ten_meals": sum(d["flour_eaten"] for d in days[-10:]),
        "last_work_day": next((d["day"] for d in reversed(days) if d["work_completed"]), None),
        "last_paid_meal_day": next((d["day"] for d in reversed(days) if d["flour_eaten"]), None),
        "daily": [{
            "day": d["day"],
            "work": d["work_completed"],
            "harvest": d["harvested"],
            "sales": d["paid_orders"],
            "meals": d["flour_eaten"],
            "work_refusals_phys": d["work_refusal_physiology"],
            "no_inputs": d["production_unavailable"],
            "roles": d["afternoon_paid_purchase_roles"],
            "needs": d["household_access"],
        } for d in days],
    }


def compare_livelihood_capacity(*, output: Path, days: int = 30,
                                seeds: tuple[int, ...] = (77, 88),
                                fatigue_states: tuple[bool, ...] = (False, True)) -> dict:
    if type(days) is not int or not 12 <= days <= 90:
        raise ValueError("Capacity study requires 12–90 virtual days.")
    if (not seeds or len(set(seeds)) != len(seeds)
            or any(type(seed) is not int for seed in seeds)
            or not fatigue_states or len(set(fatigue_states)) != len(fatigue_states)
            or any(type(value) is not bool for value in fatigue_states)):
        raise ValueError("Distinct seeds and valid fatigue states required.")
    if output.exists():
        raise FileExistsError("Cannot overwrite existing authoritative study.")

    groups = {}
    for seed in seeds:
        for fatigued in fatigue_states:
            group = f"seed-{seed}-" + ("fatigued" if fatigued else "rested")
            arms = {}
            for name, profile, regen in (
                ("historical-scarcity", "baseline", 1),
                ("bulk-flour-without-nutrition", "balanced-mills", 4),
                ("nutritious-no-renewal", "dense-meals", 0),
                ("nutritious-and-renewable", "dense-meals", 6),
            ):
                balanced = profile != "baseline"
                dense = profile == "dense-meals"
                report = renewable_trial(
                    output=output/group/name, seed=seed, days=days,
                    adaptive=True, regeneration_per_day=regen,
                    initial_fatigue=fatigued,
                    individual_households=True, individual_work_and_harvest=True,
                    individual_recovery=True, sequential_care=True,
                    paid_morning_care=True, paid_food_world_time=True,
                    finite_community_food=True, community_meals_per_location=0,
                    coordinated_labor_market=True, firm_cash_discipline=True,
                    afternoon_purchase_order="workers-first",
                    afternoon_purchase_role_audit=True,
                    harvest_feasibility_audit=True, work_food_pipeline_audit=True,
                    food_capacity_profile=profile,
                    harvest_reserve_batches=4 if dense else 6 if balanced else 12,
                    opening_wallet_minor=100 if balanced else 0,
                    adaptive_initial_price_minor=100 if balanced else 95,
                )
                outcome = _outcome(report)
                if outcome["capacity_bounds"]["physically_sufficient_throughput_if_all_choose_to_act"] != (
                    dense and regen == 6
                ):
                    raise AssertionError("Physical supply upper bound is inconsistent.")
                arms[name] = outcome
            groups[group] = arms
    summary = {
        "protocol": "ACE paid-food material and nutrition feasibility v1",
        "days": days, "seeds": list(seeds), "groups": groups,
        "limitations": [
            "The theoretical bound includes physiological daily hunger and one-meal authority.",
            "A theoretically sufficient throughput does not guarantee livelihood.",
            "Historical, bulk and dense food recipes differ in disclosed infrastructure.",
            "Only the dense-food renewal versus zero-renewal contrast isolates ecology.",
            "Opening personal wallets transfer funds from their own company, never mint money.",
            "Every manager may decline harvest and every worker may decline employment.",
            "Harvest transactions do not yet consume a physical work-time action.",
            "The individual care clock remains authoritative and serial.",
        ],
    }
    output.mkdir(parents=True, exist_ok=True)
    (output/"summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True, ensure_ascii=False),
        encoding="utf-8",
    )
    for group, arms in groups.items():
        for name, result in arms.items():
            print(json.dumps({
                "world": group, "arm": name,
                "work": result["work_completed"],
                "meals": result["paid_meals"],
                "harvested": result["source_harvested"],
                "last_ten_work": result["last_ten_work"],
                "last_ten_meals": result["last_ten_meals"],
                "hunger": result["severe_hunger_person_days"],
            }, sort_keys=True))
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--days", type=int, default=30)
    args = parser.parse_args()
    compare_livelihood_capacity(output=args.output, days=args.days)


if __name__ == "__main__":
    main()

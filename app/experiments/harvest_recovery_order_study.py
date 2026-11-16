"""Observe real local harvest barriers and test real scheduling and stock buffers.

The worker-first intervention changes only the sequence of voluntary care
opportunities. Each chosen sleep still advances the real world and everyone.
"""
from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from app.experiments.renewable_economy import renewable_trial


def compare_harvest_recovery_order(
    *, output: Path, seed: int, days: int = 30, initial_fatigue: bool = True,
) -> dict:
    if type(seed) is not int or type(days) is not int or not 2 <= days <= 90:
        raise ValueError("Harvest study requires an integer seed and 2–90 days.")
    if type(initial_fatigue) is not bool:
        raise ValueError("Initial fatigue must be a boolean condition.")
    if output.exists():
        raise FileExistsError("Experiment cannot overwrite existing worlds.")

    arms = {}
    for name, care_order, batches in (
        ("sorted", "sorted", 1),
        ("workers_first", "workers-first", 1),
        ("buffered_local_supply", "sorted", 2),
    ):
        report = renewable_trial(
            output=output / name, seed=seed, days=days, adaptive=True,
            regeneration_per_day=1, initial_fatigue=initial_fatigue,
            individual_work_and_harvest=True, individual_households=True,
            individual_recovery=True, sequential_care=True,
            paid_morning_care=True, paid_food_world_time=True,
            prework_paid_market=True, finite_community_food=True,
            community_meals_per_location=0, coordinated_labor_market=True,
            firm_cash_discipline=True, opening_flour_per_mill=6,
            opening_wallet_minor=95, adaptive_flour_price_minor=25,
            prework_flour_listing=True, keep_afternoon_flour_listing=True,
            afternoon_fresh_flour_only=True, harvest_feasibility_audit=True,
            recovery_order=care_order, harvest_reserve_batches=batches,
        )
        if not report["money_conserved"] or report["funding_during_run_minor"]:
            raise AssertionError("Experimental care sequence created money.")
        if not all(b["reconciles"] for b in report["enterprise_cash_bridges"]):
            raise AssertionError("Firm treasury cash bridge does not reconcile.")
        daily = report["daily"]
        reasons = Counter()
        barriers = Counter()
        for day in daily:
            audit = day["harvest_feasibility"]
            if audit is None:
                raise AssertionError("Missing actor-local opportunity audit.")
            if audit["observed_opportunities"] != 3:
                raise AssertionError("The three local manager decisions must be audited.")
            reasons.update(audit["primary_reasons"])
            barriers.update(audit["cooccurring_barriers"])
        arms[name] = {
            "harvested": sum(day["harvested"] for day in daily),
            "work_completed": sum(day["work_completed"] for day in daily),
            "paid_orders": sum(day["paid_orders"] for day in daily),
            "real_paid_meals": sum(day["flour_eaten"] for day in daily),
            "real_sleep_actions": sum(day["personal_sleep_actions"] for day in daily),
            "late_harvested": sum(day["harvested"] for day in daily[-10:]),
            "late_work": sum(day["work_completed"] for day in daily[-10:]),
            "late_paid_meals": sum(day["flour_eaten"] for day in daily[-10:]),
            "severe_hunger_person_days":
                report["household_access_summary"]["person_days_severe_hunger"],
            "closing_firm_cash_minor": sum(
                b["treasury_balance_minor"] for b in report["enterprise_cash_bridges"]
            ),
            "primary_harvest_reasons": dict(sorted(reasons.items())),
            "cooccurring_harvest_barriers": dict(sorted(barriers.items())),
        }
    measured = (
        "harvested", "work_completed", "paid_orders", "real_paid_meals",
        "real_sleep_actions", "late_harvested", "late_work", "late_paid_meals",
        "severe_hunger_person_days", "closing_firm_cash_minor",
    )
    summary = {
        "protocol": "ACE harvest readiness and ordered voluntary care v1",
        "seed": seed, "days": days, "initial_fatigue": initial_fatigue,
        "arms": arms,
        "workers_first_minus_sorted": {
            metric: arms["workers_first"][metric] - arms["sorted"][metric]
            for metric in measured
        },
        "buffered_local_supply_minus_sorted": {
            metric: arms["buffered_local_supply"][metric] - arms["sorted"][metric]
            for metric in measured
        },
    }
    (output / "harvest-care-comparison.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--days", type=int, default=30)
    parser.add_argument("--rested-initially", action="store_true")
    args = parser.parse_args()
    print(json.dumps(compare_harvest_recovery_order(
        output=args.output, seed=args.seed, days=args.days,
        initial_fatigue=not args.rested_initially), indent=2))


if __name__ == "__main__":
    main()

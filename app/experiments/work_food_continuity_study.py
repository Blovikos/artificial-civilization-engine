"""Paired observational study of real work, wages, retail and paid meals."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from app.experiments.renewable_economy import renewable_trial


def compare_work_food_pipeline(*, output: Path, days: int = 30,
                               seeds: tuple[int, ...] = (77, 88)) -> dict:
    if type(days) is not int or not 2 <= days <= 90:
        raise ValueError("Study duration must be 2-90 integer days.")
    if not seeds or any(type(seed) is not int for seed in seeds) or len(set(seeds)) != len(seeds):
        raise ValueError("Seeds must be distinct integers.")
    if output.exists():
        raise FileExistsError("Study output cannot overwrite existing world.")
    arms = {}
    for seed in seeds:
        for tired in (True, False):
            name = f"seed-{seed}-" + ("fatigued" if tired else "rested")
            report = renewable_trial(
                output=output / name, seed=seed, days=days, adaptive=True,
                regeneration_per_day=1, initial_fatigue=tired,
                individual_work_and_harvest=True, individual_households=True,
                individual_recovery=True, sequential_care=True,
                paid_morning_care=True, paid_food_world_time=True,
                prework_paid_market=True, finite_community_food=True,
                community_meals_per_location=0, coordinated_labor_market=True,
                firm_cash_discipline=True, opening_flour_per_mill=6,
                opening_wallet_minor=95, adaptive_flour_price_minor=25,
                prework_flour_listing=True, keep_afternoon_flour_listing=True,
                afternoon_fresh_flour_only=True, work_food_pipeline_audit=True,
            )
            if not report["money_conserved"] or report["funding_during_run_minor"]:
                raise AssertionError("Observation violated fixed-world money supply.")
            if not all(b["reconciles"] for b in report["enterprise_cash_bridges"]):
                raise AssertionError("Treasury reconciliation failed.")
            if any(d["work_food_feasibility"]["observed_workplaces"] != 3
                   for d in report["daily"]):
                raise AssertionError("Missing genuine local work opportunities.")
            arms[name] = {
                "pipeline": report["work_food_pipeline"],
                "late_actual_work": sum(d["work_completed"] for d in report["daily"][-10:]),
                "late_paid_meals": sum(d["flour_eaten"] for d in report["daily"][-10:]),
                "money_conserved": True,
                "enterprise_cash_reconciled": True,
            }
    summary = {
        "protocol": "ACE executable work-to-food observational pipeline v1",
        "days": days,
        "seeds": list(seeds),
        "conditions": ["fatigued", "rested"],
        "arms": arms,
        "interpretation": "Matched observational trajectories are not proof that one barrier causes later outcomes.",
    }
    output.mkdir(parents=True, exist_ok=True)
    (output / "summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True), encoding="utf-8"
    )
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--days", type=int, default=30)
    args = parser.parse_args()
    summary = compare_work_food_pipeline(output=args.output, days=args.days)
    for name, row in summary["arms"].items():
        late = row["pipeline"]["last_ten_days"]
        print(json.dumps({
            "world": name,
            "observed": late["observed_workplaces"],
            "ready": late["ready_for_choice"],
            "primary": late["primary_reasons"],
            "work": late["work_completed"],
            "paid_meals": late["flour_eaten"],
        }, sort_keys=True))


if __name__ == "__main__":
    main()

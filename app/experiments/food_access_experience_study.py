"""Matched offline study of resident learning from local food shortages."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from app.experiments.renewable_economy import renewable_trial


def compare_food_access_experience(*, output: Path, seed: int, days: int = 30) -> dict:
    if type(seed) is not int or type(days) is not int or not 2 <= days <= 90:
        raise ValueError("The food access study requires an integer seed and 2–90 days.")
    if output.exists():
        raise FileExistsError("The food access study cannot overwrite an existing experiment.")

    comparisons = {}
    for quote in (25, 95):
        reports = {}
        for label, enabled in (("reactive", False), ("learned", True)):
            reports[label] = renewable_trial(
                output=output / f"quote-{quote}" / label, seed=seed, days=days,
                adaptive=True, initial_fatigue=True, regeneration_per_day=1,
                individual_work_and_harvest=True, individual_households=True,
                individual_recovery=True, sequential_care=True, paid_morning_care=True,
                paid_food_world_time=True, prework_paid_market=True,
                finite_community_food=True, community_meals_per_location=0,
                coordinated_labor_market=True, firm_cash_discipline=True,
                opening_flour_per_mill=6, opening_wallet_minor=95,
                adaptive_flour_price_minor=quote, prework_flour_listing=True,
                keep_afternoon_flour_listing=True, afternoon_fresh_flour_only=True,
                learn_local_food_shortages=enabled,
            )

        reactive, learned = reports["reactive"], reports["learned"]
        for key in ("opening_world_cash_minor", "opening_wallet_transfer_minor", "opening_materials"):
            if reactive[key] != learned[key]:
                raise AssertionError(f"Matched food access worlds disagree on {key}.")

        arms = {}
        for label, report in reports.items():
            if not report["money_conserved"] or report["funding_during_run_minor"] != 0:
                raise AssertionError("Food access study changed the total money supply.")
            if any(report["opening_public_provisions"].values()) or any(
                report["closing_public_provisions"].values()
            ):
                raise AssertionError("Food access study requires zero public provisions.")
            daily = report["daily"]
            arms[label] = {
                key: sum(day[key] for day in daily)
                for key in ("paid_orders", "prework_paid_orders", "work_completed", "flour_eaten")
            }
            arms[label]["severe_hunger_person_days"] = (
                report["household_access_summary"]["person_days_severe_hunger"]
            )
        comparisons[str(quote)] = {
            **arms,
            "learned_minus_reactive": {
                key: arms["learned"][key] - arms["reactive"][key] for key in arms["reactive"]
            },
            "food_shortage_learning": learned["food_shortage_learning"],
        }

    summary = {
        "protocol": "ACE first-hand local food access experience v1",
        "seed": seed, "days": days, "comparisons": comparisons,
    }
    (output / "food-access-experience-comparison.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8",
    )
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--days", type=int, default=30)
    args = parser.parse_args()
    print(json.dumps(compare_food_access_experience(
        output=args.output, seed=args.seed, days=args.days,
    ), indent=2))


if __name__ == "__main__":
    main()

"""Compare recent-wage work planning with reactive work in a stocked market."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from app.experiments.renewable_economy import renewable_trial


def compare_paid_work_commitment(*, output: Path, seed: int, days: int = 30) -> dict:
    if type(seed) is not int or type(days) is not int or not 2 <= days <= 90:
        raise ValueError("The work study requires an integer seed and 2–90 days.")
    if output.exists():
        raise FileExistsError("The work study cannot overwrite an existing experiment.")

    arms = {}
    for label, learn in (("reactive", False), ("experienced", True)):
        report = renewable_trial(
            output=output / label, seed=seed, days=days, learn_paid_work=learn,
            adaptive=True, initial_fatigue=True, regeneration_per_day=1,
            individual_work_and_harvest=True, individual_households=True,
            individual_recovery=True, sequential_care=True, paid_morning_care=True,
            paid_food_world_time=True, prework_paid_market=True,
            finite_community_food=True, community_meals_per_location=0,
            coordinated_labor_market=True, firm_cash_discipline=True,
            opening_flour_per_mill=6, opening_wallet_minor=95,
            adaptive_flour_price_minor=25, prework_flour_listing=True,
            keep_afternoon_flour_listing=True, afternoon_fresh_flour_only=True,
        )
        if not report["money_conserved"] or report["funding_during_run_minor"] != 0:
            raise AssertionError("The work study changed the total money supply.")
        if any(report["opening_public_provisions"].values()) or any(
            report["closing_public_provisions"].values()
        ):
            raise AssertionError("The work study requires zero public provisions.")

        daily = report["daily"]
        arms[label] = {
            metric: sum(day[metric] for day in daily)
            for metric in ("work_completed", "work_opportunities_issued", "work_refusal_other",
                           "work_choices_reinforced_by_pay", "reinforced_work_committed",
                           "flour_eaten", "paid_orders")
        }
        arms[label]["severe_hunger_person_days"] = (
            report["household_access_summary"]["person_days_severe_hunger"]
        )

    summary = {
        "protocol": "ACE paid work commitment study v1",
        "seed": seed, "days": days, **arms,
        "experienced_minus_reactive": {
            metric: arms["experienced"][metric] - arms["reactive"][metric]
            for metric in arms["reactive"]
        },
    }
    (output / "paid-work-commitment-comparison.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8",
    )
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--days", type=int, default=30)
    args = parser.parse_args()
    summary = compare_paid_work_commitment(output=args.output, seed=args.seed, days=args.days)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()

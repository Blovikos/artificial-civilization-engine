"""Compare paid household reserves with reactive buying in a stocked economy."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from app.experiments.prework_paid_food_study import compare_prework_food


_METRICS = (
    "paid_orders",
    "prework_paid_orders",
    "paid_flour_consumed_units",
    "paid_meals_on_offer_free_mornings",
    "carried_paid_flour_at_close_unit_days",
    "severe_hunger_person_days",
    "work_completed",
    "closing_treasury_minor",
)


def compare_reserve_windows(*, output: Path, seed: int = 77, days: int = 30) -> dict:
    if output.exists():
        raise FileExistsError("Food reserve study cannot overwrite an existing experiment.")

    results = {}
    for quote in (25, 95):
        studies = {
            label: compare_prework_food(
                output=output / f"quote-{quote}" / label,
                seed=seed, days=days, opening_flour_per_mill=6,
                initial_price_minor=quote, opening_wallet_minor=95,
                prework_flour_listing=True, keep_afternoon_flour_listing=True,
                afternoon_fresh_flour_only=True, household_food_reserve_days=reserve_days,
            )
            for label, reserve_days in (("reactive", 0), ("reserve", 2))
        }
        comparisons = {}
        for window in ("afternoon_only", "prework_market"):
            reactive, reserve = (studies[label][window] for label in ("reactive", "reserve"))
            for key in ("opening_world_cash_minor", "opening_wallet_transfer_minor",
                        "opening_flour_units"):
                if reactive[key] != reserve[key]:
                    raise AssertionError(f"Food reserve arms disagree on {key}.")
            comparisons[window] = {
                "reactive": {key: reactive[key] for key in _METRICS},
                "reserve": {key: reserve[key] for key in _METRICS},
                "reserve_minus_reactive": {key: reserve[key] - reactive[key] for key in _METRICS},
            }
        results[str(quote)] = comparisons

    summary = {
        "protocol": "ACE paid household reserve across shopping windows v1",
        "seed": seed,
        "days": days,
        "reserve_target_units": 2,
        "quotes": results,
    }
    (output / "food-reserve-window-comparison.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8",
    )
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=77)
    parser.add_argument("--days", type=int, choices=(30, 60, 90), default=30)
    args = parser.parse_args()
    print(json.dumps(compare_reserve_windows(
        output=args.output, seed=args.seed, days=args.days,
    ), indent=2))


if __name__ == "__main__":
    main()

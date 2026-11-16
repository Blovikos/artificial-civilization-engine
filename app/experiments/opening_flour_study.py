"""Separate opening retail supply from permission to shop before work."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from app.experiments.prework_paid_food_study import compare_prework_food


def compare_opening_flour(
    *, output: Path, seed: int = 77, days: int = 30, flour_per_mill: int = 6,
    lower_price_minor: int | None = None,
    include_postpayroll: bool = False,
    opening_wallet_minor: int = 0,
    compare_early_listing: bool = False,
    compare_two_listing_windows: bool = False,
    compare_fresh_flour_only: bool = False,
) -> dict:
    if type(flour_per_mill) is not int or not 1 <= flour_per_mill <= 12:
        raise ValueError("The stock arm requires 1–12 opening flour units per mill.")
    if lower_price_minor is not None and (
        type(lower_price_minor) is not int or not 1 <= lower_price_minor < 95
    ):
        raise ValueError("Lower initial quote must be 1–94 minor RUB.")
    if type(include_postpayroll) is not bool:
        raise ValueError("Post-payroll study option must be boolean.")
    if type(opening_wallet_minor) is not int or not 0 <= opening_wallet_minor <= 125:
        raise ValueError("Opening wallet allocation must be 0–125 minor RUB.")
    if type(compare_early_listing) is not bool or (compare_early_listing and not opening_wallet_minor):
        raise ValueError("Early listing comparison requires matched opening wallet allocations.")
    if type(compare_two_listing_windows) is not bool or (
        compare_two_listing_windows and not compare_early_listing
    ):
        raise ValueError("Two listing windows require an early-listing comparison.")
    if type(compare_fresh_flour_only) is not bool or (
        compare_fresh_flour_only and not compare_two_listing_windows
    ):
        raise ValueError("Fresh flour comparison requires two listing windows.")
    if output.exists():
        raise FileExistsError("Never overwrite a previous opening flour experiment.")

    studies = {
        label: compare_prework_food(
            output=output / label, seed=seed, days=days, opening_flour_per_mill=units,
            include_postpayroll=include_postpayroll and label == "stocked",
        )
        for label, units in (("empty", 0), ("stocked", flour_per_mill))
    }
    if lower_price_minor is not None:
        studies["stocked_lower_price"] = compare_prework_food(
            output=output / "stocked_lower_price", seed=seed, days=days,
            opening_flour_per_mill=flour_per_mill, initial_price_minor=lower_price_minor,
            include_postpayroll=include_postpayroll,
        )
    liquidity_pairs = {}
    listing_pairs = {}
    two_window_pairs = {}
    fresh_flour_pairs = {}
    if opening_wallet_minor:
        for label, quote in (("stocked", 95), ("stocked_lower_price", lower_price_minor)):
            if quote is None:
                continue
            funded_label = f"{label}_opening_wallets"
            studies[funded_label] = compare_prework_food(
                output=output / funded_label, seed=seed, days=days,
                opening_flour_per_mill=flour_per_mill, initial_price_minor=quote,
                opening_wallet_minor=opening_wallet_minor,
            )
            liquidity_pairs[label] = funded_label
            if compare_early_listing:
                early_label = f"{funded_label}_early_listing"
                studies[early_label] = compare_prework_food(
                    output=output / early_label, seed=seed, days=days,
                    opening_flour_per_mill=flour_per_mill, initial_price_minor=quote,
                    opening_wallet_minor=opening_wallet_minor, prework_flour_listing=True,
                )
                listing_pairs[funded_label] = early_label
                if compare_two_listing_windows:
                    both_label = f"{funded_label}_two_windows"
                    studies[both_label] = compare_prework_food(
                        output=output / both_label, seed=seed, days=days,
                        opening_flour_per_mill=flour_per_mill, initial_price_minor=quote,
                        opening_wallet_minor=opening_wallet_minor, prework_flour_listing=True,
                        keep_afternoon_flour_listing=True,
                    )
                    two_window_pairs[early_label] = both_label
                    if compare_fresh_flour_only:
                        fresh_label = f"{funded_label}_fresh_flour_only"
                        studies[fresh_label] = compare_prework_food(
                            output=output / fresh_label, seed=seed, days=days,
                            opening_flour_per_mill=flour_per_mill, initial_price_minor=quote,
                            opening_wallet_minor=opening_wallet_minor,
                            prework_flour_listing=True, keep_afternoon_flour_listing=True,
                            afternoon_fresh_flour_only=True,
                        )
                        fresh_flour_pairs[both_label] = (early_label, fresh_label)
    arms = ("afternoon_only", "prework_market")
    empty, stocked = studies["empty"], studies["stocked"]
    matched_opening_cash = {
        study[arm]["opening_world_cash_minor"]
        for study in studies.values() for arm in arms
    }
    stocked_opening = {
        study[arm]["opening_flour_units"]
        for label, study in studies.items() if label != "empty" for arm in arms
    }
    if (
        len(matched_opening_cash) != 1
        or stocked_opening != {2 * flour_per_mill}
        or any(empty[arm]["opening_flour_units"] for arm in arms)
    ):
        raise AssertionError("Opening flour and cash do not match the study design.")

    for label, study in studies.items():
        funded = (
            label in liquidity_pairs.values() or label in listing_pairs.values()
            or label in two_window_pairs.values()
            or any(label == fresh for _, fresh in fresh_flour_pairs.values())
        )
        expected_transfer = 6 * opening_wallet_minor if funded else 0
        if any(study[arm]["opening_wallet_transfer_minor"] != expected_transfer for arm in arms):
            raise AssertionError("Opening wallet transfers do not match the study design.")

    metric_names = (*empty["differences"], "paid_flour_consumed_units")
    metrics = (
        "opening_flour_units", "closing_flour_units", *metric_names,
    )
    summary = {
        "protocol": "ACE opening flour and purchase timing factorial study v1",
        "seed": seed,
        "days": days,
        "opening_flour_per_mill": flour_per_mill,
        "lower_price_minor": lower_price_minor,
        "opening_wallet_minor": opening_wallet_minor,
        "compare_early_listing": compare_early_listing,
        "compare_two_listing_windows": compare_two_listing_windows,
        "new_money_minor": 0,
        "free_public_food_units": 0,
        "arms": {
            label: {
                arm: {
                    **{metric: study[arm][metric] for metric in metrics},
                    "prework_market_outcomes": study[arm]["prework_market_outcomes"],
                    "no_local_offer_with_world_offers": study[arm]["no_local_offer_with_world_offers"],
                    "opening_wallet_transfer_minor": study[arm]["opening_wallet_transfer_minor"],
                    "prework_offer_decisions": study[arm]["prework_offer_decisions"],
                    "afternoon_flour_offer_decisions": study[arm]["afternoon_flour_offer_decisions"],
                    "carried_paid_flour_at_opening_unit_days": study[arm]["carried_paid_flour_at_opening_unit_days"],
                    "carried_paid_flour_at_close_unit_days": study[arm]["carried_paid_flour_at_close_unit_days"],
                    "offer_free_mornings": study[arm]["flour_supply_by_phase"][
                        "before_prework"
                    ]["days_without_active_offer"],
                }
                for arm in arms
            }
            for label, study in studies.items()
        },
        "stocked_minus_empty": {
            arm: {
                metric: stocked[arm][metric] - empty[arm][metric]
                for metric in metric_names
            }
            for arm in arms
        },
        "prework_minus_afternoon": {
            label: {
                metric: study["prework_market"][metric] - study["afternoon_only"][metric]
                for metric in metric_names
            }
            for label, study in studies.items()
        },
        "matched_reports": {
            label: f"{label}/prework-paid-food-comparison.json" for label in studies
        },
    }
    if lower_price_minor is not None:
        lower = studies["stocked_lower_price"]
        summary["lower_price_minus_standard"] = {
            arm: {metric: lower[arm][metric] - stocked[arm][metric] for metric in metric_names}
            for arm in arms
        }
    if include_postpayroll:
        summary["postpayroll_comparisons"] = {
            label: {
                "outcomes": study["postpayroll_market"]["postpayroll_market_outcomes"],
                "differences_from_prework": study["postpayroll_minus_prework"],
            }
            for label, study in studies.items() if "postpayroll_market" in study
        }
    if liquidity_pairs:
        summary["opening_wallet_minus_standard"] = {
            label: {
                arm: {
                    metric: studies[funded][arm][metric] - studies[label][arm][metric]
                    for metric in metric_names
                }
                for arm in arms
            }
            for label, funded in liquidity_pairs.items()
        }
    if listing_pairs:
        summary["early_listing_minus_standard"] = {
            baseline: {
                arm: {
                    metric: studies[early][arm][metric] - studies[baseline][arm][metric]
                    for metric in metric_names
                }
                for arm in arms
            }
            for baseline, early in listing_pairs.items()
        }
    if two_window_pairs:
        summary["two_windows_minus_early_only"] = {
            early: {
                arm: {
                    metric: studies[both][arm][metric] - studies[early][arm][metric]
                    for metric in metric_names
                }
                for arm in arms
            }
            for early, both in two_window_pairs.items()
        }
    if fresh_flour_pairs:
        summary["fresh_flour_comparisons"] = {
            fresh: {
                arm: {
                    "minus_morning_only": {
                        key: studies[fresh][arm][key] - studies[early][arm][key]
                        for key in metric_names
                    },
                    "minus_unrestricted_afternoon": {
                        key: studies[fresh][arm][key] - studies[both][arm][key]
                        for key in metric_names
                    },
                }
                for arm in arms
            }
            for both, (early, fresh) in fresh_flour_pairs.items()
        }
    (output / "opening-flour-comparison.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8",
    )
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--days", type=int, choices=(30, 60, 90), default=30)
    parser.add_argument("--seed", type=int, default=77)
    parser.add_argument("--flour-per-mill", type=int, default=6)
    parser.add_argument("--lower-price-minor", type=int)
    parser.add_argument("--include-postpayroll", action="store_true")
    parser.add_argument("--opening-wallet-minor", type=int, default=0)
    parser.add_argument("--compare-early-listing", action="store_true")
    parser.add_argument("--compare-two-listing-windows", action="store_true")
    parser.add_argument("--compare-fresh-flour-only", action="store_true")
    args = parser.parse_args()
    print(json.dumps(compare_opening_flour(
        output=args.output, seed=args.seed, days=args.days,
        flour_per_mill=args.flour_per_mill, lower_price_minor=args.lower_price_minor,
        include_postpayroll=args.include_postpayroll, opening_wallet_minor=args.opening_wallet_minor,
        compare_early_listing=args.compare_early_listing,
        compare_two_listing_windows=args.compare_two_listing_windows,
        compare_fresh_flour_only=args.compare_fresh_flour_only,
    ), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()

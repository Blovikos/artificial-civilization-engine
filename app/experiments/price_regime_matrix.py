"""Cross-seed, cross-ecology sensitivity of real local prices in ACE.

Observer-side orchestration only: it never chooses actions for an agent,
alters money/resources, or exposes private wallets to a firm.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from app.experiments.local_price_experiment import compare_local_prices


def compare_price_regimes(
    *, output: Path, seeds: tuple[int, ...] = (77, 88),
    regeneration_levels: tuple[int, ...] = (0, 1),
    days: int = 30, baseline_price_minor: int = 95,
    treatment_price_minor: int = 120,
) -> dict:
    """Compare matched policy pairs under each independent seed/ecology regime."""
    if (not isinstance(seeds, tuple) or not 1 <= len(seeds) <= 4
            or any(type(seed) is not int for seed in seeds)
            or len(set(seeds)) != len(seeds)
            or not isinstance(regeneration_levels, tuple)
            or not 1 <= len(regeneration_levels) <= 3
            or any(type(level) is not int or level not in (0, 1, 2)
                   for level in regeneration_levels)
            or len(set(regeneration_levels)) != len(regeneration_levels)
            or len(seeds) * len(regeneration_levels) > 8):
        raise ValueError("Choose unique integer seeds and unique ecological regimes (up to 8 pairs).")
    if (type(days) is not int or not 2 <= days <= 90
            or type(baseline_price_minor) is not int
            or not 1 <= baseline_price_minor <= 125
            or type(treatment_price_minor) is not int
            or not 1 <= treatment_price_minor <= 125
            or baseline_price_minor == treatment_price_minor):
        raise ValueError("Use 2-90 days and two distinct bounded prices (1-125 minor RUB).")
    if output.exists():
        raise FileExistsError("A price-regime matrix cannot overwrite an existing study.")
    output.mkdir(parents=True)

    pairs = []
    for level in regeneration_levels:
        for seed in seeds:
            path = output / f"regeneration_{level}" / f"seed_{seed}"
            pair = compare_local_prices(
                output=path, seed=seed, days=days,
                regeneration_per_day=level,
                baseline_price_minor=baseline_price_minor,
                treatment_price_minor=treatment_price_minor,
            )
            if (pair["funding_during_run_minor"] != 0
                    or pair["fixed_initial_public_food_units"] != 0
                    or not pair["baseline"]["cash_conserved"]
                    or not pair["treatment"]["cash_conserved"]):
                raise AssertionError("Price matrix requires conserved cash and zero public food.")
            pairs.append({
                "seed": seed,
                "regeneration_per_day": level,
                "pair_report": str(path.relative_to(output) / "price-comparison.json"),
                "baseline": pair["baseline"],
                "treatment": pair["treatment"],
                "differences": pair["differences"],
            })

    # All totals are paired differences of actual authoritative outcomes.
    # Sign counts avoid implying that an aggregate masks mixed seed effects.
    keys = tuple(pairs[0]["differences"])
    if any(set(p["differences"]) != set(keys) for p in pairs):
        raise AssertionError("Inconsistent pair metrics across ecological regimes.")
    summaries = {}
    for level in regeneration_levels:
        subset = [p for p in pairs if p["regeneration_per_day"] == level]
        summaries[str(level)] = {
            "paired_runs": len(subset),
            "outcomes": {
                key: {
                    "total_difference": sum(p["differences"][key] for p in subset),
                    "positive_pairs": sum(p["differences"][key] > 0 for p in subset),
                    "negative_pairs": sum(p["differences"][key] < 0 for p in subset),
                    "unchanged_pairs": sum(p["differences"][key] == 0 for p in subset),
                }
                for key in keys
            },
        }

    report = {
        "protocol": "ACE cross-seed local-price and ecological-regime sensitivity v1",
        "seeds": list(seeds),
        "regeneration_levels": list(regeneration_levels),
        "days": days,
        "baseline_price_minor": baseline_price_minor,
        "treatment_price_minor": treatment_price_minor,
        "paired_runs": len(pairs),
        "funding_during_run_minor": 0,
        "fixed_initial_public_food_units": 0,
        "pairs": pairs,
        "by_regeneration": summaries,
        "limitations": [
            "Observational summaries compare controlled initial price policies, not realized fixed transaction prices.",
            "Finite positive or negative effects vary by seed and ecology; no equilibrium or statistical significance is asserted.",
            "No public food or extra cash is granted; initial enterprise capital and natural regeneration remain endowed.",
            "Aggregate findings are never made available to the individual economic decision providers.",
        ],
    }
    (output / "price-regime-matrix.json").write_text(
        json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False),
        encoding="utf-8",
    )
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="ACE matched multi-seed local-price regime study")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed", type=int, action="append", dest="seeds")
    parser.add_argument("--regeneration", type=int, action="append", dest="levels")
    parser.add_argument("--days", type=int, default=30)
    parser.add_argument("--baseline-price-minor", type=int, default=95)
    parser.add_argument("--treatment-price-minor", type=int, default=120)
    args = parser.parse_args()
    result = compare_price_regimes(
        output=args.output, seeds=tuple(args.seeds) if args.seeds else (77, 88),
        regeneration_levels=tuple(args.levels) if args.levels else (0, 1),
        days=args.days, baseline_price_minor=args.baseline_price_minor,
        treatment_price_minor=args.treatment_price_minor,
    )
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()

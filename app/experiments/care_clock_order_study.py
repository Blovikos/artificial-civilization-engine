"""Paired causal ordering of genuinely voluntary, time-bearing private care.

All bodies share one sequential world clock. The intervention rotates only the
invitation order, not physiological effects, payroll, food or chosen actions.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from app.experiments.renewable_economy import renewable_trial


_METRICS = ("work_completed", "paid_orders", "flour_eaten",
            "personal_sleep_actions", "paid_morning_meals",
            "paid_afternoon_meals", "voluntary_work_declines")


def compare_care_clock(*, output: Path, days: int = 30,
                       seeds: tuple[int, ...] = (77, 88)) -> dict:
    if type(days) is not int or not 2 <= days <= 90:
        raise ValueError("Care-clock study requires 2-90 integer days.")
    if not seeds or any(type(s) is not int for s in seeds) or len(set(seeds)) != len(seeds):
        raise ValueError("Care-clock study seeds must be distinct integers.")
    if output.exists():
        raise FileExistsError("Cannot overwrite authoritative study worlds.")

    groups = {}
    for seed in seeds:
        for fatigued in (True, False):
            for afternoon in (False, True):
                group = (f"seed-{seed}-" + ("fatigued" if fatigued else "rested")
                         + ("-afternoon-meals" if afternoon else "-next-morning"))
                arms = {}
                for policy in ("sorted", "rotating"):
                    report = renewable_trial(
                        output=output / group / policy,
                        seed=seed, days=days, adaptive=True,
                        regeneration_per_day=1, initial_fatigue=fatigued,
                        individual_work_and_harvest=True, individual_households=True,
                        individual_recovery=True, sequential_care=True,
                        paid_morning_care=True, paid_food_world_time=True,
                        afternoon_paid_meals=afternoon,
                        prework_paid_market=False,
                        finite_community_food=True, community_meals_per_location=0,
                        coordinated_labor_market=True, firm_cash_discipline=True,
                        opening_flour_per_mill=6, opening_wallet_minor=95,
                        adaptive_flour_price_minor=25, prework_flour_listing=True,
                        keep_afternoon_flour_listing=True,
                        afternoon_fresh_flour_only=False,
                        work_food_pipeline_audit=True, nutrition_readiness_audit=True,
                        recovery_order=policy, care_clock_audit=True,
                    )
                    if not report["money_conserved"] or report["funding_during_run_minor"]:
                        raise AssertionError("Experiment cannot grant or lose money.")
                    if not all(x["reconciles"] for x in report["enterprise_cash_bridges"]):
                        raise AssertionError("Real enterprise treasuries must reconcile.")
                    if any(report["opening_public_provisions"].values()):
                        raise AssertionError("The study must not introduce free public food.")
                    days_out = report["daily"]
                    if any(day["care_clock"]["workers_observed"] != 3 for day in days_out):
                        raise AssertionError("Each worker must experience the real world clock.")
                    metrics = {key: sum(day[key] for day in days_out) for key in _METRICS}
                    metrics.update({
                        "late_work": sum(day["work_completed"] for day in days_out[-10:]),
                        "late_paid_meals": sum(day["flour_eaten"] for day in days_out[-10:]),
                        "severe_hunger_person_days":
                            report["household_access_summary"]["person_days_severe_hunger"],
                        "opening_cash": report["opening_world_cash_minor"],
                        "closing_cash": report["closing_world_cash_minor"],
                        "opening_materials": report["opening_materials"],
                        "care_clock": report["care_clock_summary"],
                    })
                    arms[policy] = metrics
                first, rotated = arms["sorted"], arms["rotating"]
                if (first["opening_cash"] != rotated["opening_cash"]
                        or first["opening_materials"] != rotated["opening_materials"]):
                    raise AssertionError("Matched rotating-care worlds have different endowments.")
                compare = (*_METRICS, "late_work", "late_paid_meals",
                           "severe_hunger_person_days", "closing_cash")
                arms["rotating_minus_sorted"] = {
                    key: rotated[key] - first[key] for key in compare
                }
                groups[group] = arms
    summary = {
        "protocol": "ACE serial care clock and rotating opportunity order v1",
        "days": days, "seeds": list(seeds),
        "intervention": "Rotate the invitation order of voluntary care once per day; retain real serial world time.",
        "groups": groups,
        "limitations": [
            "These are matched full-policy trajectories, not proof of isolated overlap costs.",
            "Additional voluntary after-market paid food is a separate crossed condition.",
            "All meals, sleep, wages, inventory and global physical time remain authoritative.",
        ],
    }
    output.mkdir(parents=True, exist_ok=True)
    (output / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True),
        encoding="utf-8",
    )
    for group, arms in groups.items():
        print(json.dumps({
            "group": group,
            "sorted": {k: arms["sorted"][k] for k in ("work_completed","flour_eaten","severe_hunger_person_days")},
            "rotating": {k: arms["rotating"][k] for k in ("work_completed","flour_eaten","severe_hunger_person_days")},
            "rotating_care_elapsed": arms["rotating"]["care_clock"]["overall"]["elapsed_care_seconds"],
        }, sort_keys=True))
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--days", type=int, default=30)
    args = parser.parse_args()
    compare_care_clock(output=args.output, days=args.days)


if __name__ == "__main__":
    main()

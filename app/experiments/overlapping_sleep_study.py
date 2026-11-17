"""Matched actual atomic overlapping sleep versus existing serial care."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from app.experiments.renewable_economy import renewable_trial


def compare_overlapping_sleep(*, output: Path, days: int = 30,
                              seeds: tuple[int, ...] = (77, 88)) -> dict:
    if type(days) is not int or not 2 <= days <= 90:
        raise ValueError("Study requires two to ninety virtual days.")
    if not seeds or any(type(s) is not int for s in seeds) or len(set(seeds)) != len(seeds):
        raise ValueError("Study seeds must be distinct integers.")
    if output.exists():
        raise FileExistsError("A study may never overwrite an existing simulation.")

    groups = {}
    for seed in seeds:
        for tired in (True, False):
            for evening in (False, True):
                group = f"seed-{seed}-" + ("fatigued" if tired else "rested")
                group += "-afternoon-meals" if evening else "-next-morning"
                arms = {}
                for label, overlap in (("serial", False), ("overlapping", True)):
                    report = renewable_trial(
                        output=output/group/label, seed=seed, days=days,
                        adaptive=True, regeneration_per_day=1, initial_fatigue=tired,
                        individual_work_and_harvest=True,
                        individual_households=True, individual_recovery=True,
                        sequential_care=True, paid_morning_care=True,
                        paid_food_world_time=True, afternoon_paid_meals=evening,
                        finite_community_food=True, community_meals_per_location=0,
                        coordinated_labor_market=True, firm_cash_discipline=True,
                        opening_flour_per_mill=6, opening_wallet_minor=95,
                        adaptive_flour_price_minor=25, prework_flour_listing=True,
                        keep_afternoon_flour_listing=True,
                        afternoon_fresh_flour_only=False, prework_paid_market=False,
                        work_food_pipeline_audit=True, nutrition_readiness_audit=True,
                        care_clock_audit=True, overlapping_sleep=overlap,
                    )
                    if not report["money_conserved"] or report["funding_during_run_minor"]:
                        raise AssertionError("Concurrent sleep must not create or lose cash.")
                    if not all(b["reconciles"] for b in report["enterprise_cash_bridges"]):
                        raise AssertionError("Company treasury bridge must still reconcile.")
                    if any(report["opening_public_provisions"].values()):
                        raise AssertionError("The sleep experiment cannot use free public food.")
                    if any(d["care_clock"]["workers_observed"] != 3 for d in report["daily"]):
                        raise AssertionError("Workers must experience the full shared care interval.")
                    arms[label] = {
                        "work_completed": sum(d["work_completed"] for d in report["daily"]),
                        "paid_meals": sum(d["flour_eaten"] for d in report["daily"]),
                        "late_work": sum(d["work_completed"] for d in report["daily"][-10:]),
                        "late_paid_meals": sum(d["flour_eaten"] for d in report["daily"][-10:]),
                        "severe_hunger_person_days": report["household_access_summary"]["person_days_severe_hunger"],
                        "sleep_actions": sum(d["personal_sleep_actions"] for d in report["daily"]),
                        "care_elapsed_seconds": report["care_clock_summary"]["overall"]["elapsed_care_seconds"],
                        "worker_exposure_seconds": report["care_clock_summary"]["overall"]["worker_exposure_seconds"],
                        "care_readiness": report["care_clock_summary"]["last_ten_days"],
                        "opening_cash": report["opening_world_cash_minor"],
                        "closing_cash": report["closing_world_cash_minor"],
                        "opening_materials": report["opening_materials"],
                    }
                a,b = arms["serial"],arms["overlapping"]
                if a["opening_cash"] != b["opening_cash"] or a["opening_materials"] != b["opening_materials"]:
                    raise AssertionError("Paired initial resource endowments differ.")
                arms["overlap_minus_serial"] = {
                    key:b[key]-a[key] for key in ("work_completed", "paid_meals",
                        "late_work", "late_paid_meals", "severe_hunger_person_days",
                        "sleep_actions", "care_elapsed_seconds", "closing_cash")
                }
                groups[group] = arms
    report = {
        "protocol":"ACE atomic independent overlapping sleep v1",
        "days":days, "seeds":list(seeds), "groups":groups,
        "treatment": "Only voluntary sleep actions overlap inside a single committed world interval.",
        "limitations": [
            "Neither food, work, purchases nor manager decisions are overlapped.",
            "Residents choose sleep individually from private simultaneous pre-interval views.",
            "Matching seeds do not establish statistical independence or isolate every feedback loop.",
        ],
    }
    output.mkdir(parents=True, exist_ok=True)
    (output/"summary.json").write_text(json.dumps(report,indent=2,sort_keys=True),encoding="utf-8")
    for group,arms in groups.items():
        print(json.dumps({
            "group":group,
            "serial":{k:arms["serial"][k] for k in ("work_completed","paid_meals","severe_hunger_person_days","care_elapsed_seconds")},
            "overlap":{k:arms["overlapping"][k] for k in ("work_completed","paid_meals","severe_hunger_person_days","care_elapsed_seconds")},
        },sort_keys=True))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--days", type=int, default=30)
    args = parser.parse_args()
    compare_overlapping_sleep(output=args.output,days=args.days)


if __name__ == "__main__":
    main()

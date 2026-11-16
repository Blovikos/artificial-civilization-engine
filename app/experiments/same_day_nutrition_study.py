"""Matched voluntary same-day paid food and prethreshold readiness study."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from app.experiments.renewable_economy import renewable_trial

_METRICS = (
    "work_completed", "work_opportunities_issued", "paid_orders", "flour_eaten",
    "paid_morning_meals", "paid_afternoon_meals",
    "personal_sleep_actions", "voluntary_work_declines",
)


def compare_same_day_nutrition(*, output: Path, days: int = 30,
                               seeds: tuple[int, ...] = (77,88)) -> dict:
    if type(days) is not int or not 2 <= days <= 90:
        raise ValueError("Study requires 2-90 integer virtual days.")
    if not seeds or any(type(s) is not int for s in seeds) or len(set(seeds)) != len(seeds):
        raise ValueError("Seeds must be distinct integers.")
    if output.exists():
        raise FileExistsError("Study cannot overwrite prior saved worlds.")
    groups = {}
    for market_mode in ("prework_first","afternoon_first"):
        for seed in seeds:
            for tired in (True,False):
                group = f"seed-{seed}-" + ("fatigued" if tired else "rested") + f"-{market_mode}"
                arms = {}
                for label, same_day in (("next_morning",False),("voluntary_same_day",True)):
                    report = renewable_trial(
                        output=output/group/label,seed=seed,days=days,
                        adaptive=True,regeneration_per_day=1,initial_fatigue=tired,
                        individual_work_and_harvest=True,individual_households=True,
                        individual_recovery=True,sequential_care=True,
                        paid_morning_care=True,paid_food_world_time=True,
                        prework_paid_market=(market_mode == "prework_first"),
                        finite_community_food=True,
                        community_meals_per_location=0,coordinated_labor_market=True,
                        firm_cash_discipline=True,opening_flour_per_mill=6,
                        opening_wallet_minor=95,adaptive_flour_price_minor=25,
                        prework_flour_listing=True,keep_afternoon_flour_listing=True,
                        afternoon_fresh_flour_only=(market_mode == "prework_first"),
                        work_food_pipeline_audit=True,nutrition_readiness_audit=True,
                        afternoon_paid_meals=same_day,
                    )
                    if not report["money_conserved"] or report["funding_during_run_minor"]:
                        raise AssertionError("Scenario changed money supply.")
                    if any(report["opening_public_provisions"].values()) or any(
                        report["closing_public_provisions"].values()
                    ):
                        raise AssertionError("Study requires no public provision endowment.")
                    if not all(b["reconciles"] for b in report["enterprise_cash_bridges"]):
                        raise AssertionError("Enterprise cash fails to reconcile.")
                    rows = report["daily"]
                    for row in rows:
                        observation = row["nutrition_readiness"]
                        if (observation["before_morning_market"]["workers_observed"] != 3
                                or observation["after_afternoon_market"]["workers_observed"] != 3):
                            raise AssertionError("Each workplace worker needs both phase observations.")
                        if (row["paid_morning_meals"] + row["paid_afternoon_meals"] > 6
                                or row["flour_eaten"] < row["paid_morning_meals"] + row["paid_afternoon_meals"]):
                            raise AssertionError("Real paid meals are inconsistent.")
                    values = {key: sum(d[key] for d in rows) for key in _METRICS}
                    values.update({
                        "late_work_completed": sum(d["work_completed"] for d in rows[-10:]),
                        "late_paid_meals": sum(d["flour_eaten"] for d in rows[-10:]),
                        "late_ready_workplace_choices": report["work_food_pipeline"]["last_ten_days"]["ready_for_choice"],
                        "severe_hunger_person_days": report["household_access_summary"]["person_days_severe_hunger"],
                        "opening_world_cash_minor": report["opening_world_cash_minor"],
                        "closing_world_cash_minor": report["closing_world_cash_minor"],
                        "opening_materials": report["opening_materials"],
                        "nutrition_readiness": report["nutrition_readiness"],
                        "work_food_last_ten_days": report["work_food_pipeline"]["last_ten_days"],
                    })
                    arms[label] = values
                baseline, change = arms["next_morning"], arms["voluntary_same_day"]
                if (baseline["opening_world_cash_minor"] != change["opening_world_cash_minor"]
                        or baseline["opening_materials"] != change["opening_materials"]):
                    raise AssertionError("Paired economic endowments are not matched.")
                compared = (*_METRICS,"late_work_completed","late_paid_meals",
                            "late_ready_workplace_choices","severe_hunger_person_days",
                            "closing_world_cash_minor")
                arms["same_day_minus_next_morning"] = {
                    key: change[key]-baseline[key] for key in compared
                }
                groups[group] = arms
    summary = {
        "protocol": "ACE same-day private paid food continuity v1",
        "days": days, "seeds": list(seeds),
        "market_modes": ["prework_first","afternoon_first"],
        "comparison": "Within each market scheduling mode only the additional voluntary, authoritative afternoon meal changes.",
        "groups": groups,
        "interpretation": "Matched outcomes do not establish that any single cause explains prolonged hunger.",
    }
    output.mkdir(parents=True,exist_ok=True)
    (output/"summary.json").write_text(
        json.dumps(summary,sort_keys=True,indent=2,ensure_ascii=False),encoding="utf-8"
    )
    for group,arms in groups.items():
        print(json.dumps({
            "group":group,
            "baseline":{key:arms["next_morning"][key] for key in (
                "work_completed","flour_eaten","late_work_completed",
                "late_paid_meals","severe_hunger_person_days")},
            "same_day":{key:arms["voluntary_same_day"][key] for key in (
                "work_completed","flour_eaten","paid_afternoon_meals",
                "late_work_completed","late_paid_meals","severe_hunger_person_days")},
        },sort_keys=True))
    return summary


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--days",type=int,default=30)
    options=parser.parse_args()
    compare_same_day_nutrition(output=options.output,days=options.days)


if __name__=="__main__":
    main()

"""Matched real local prework-food purchase experiment, no synthetic subsidies.

The intervention changes *when* a resident may voluntarily spend existing cash
on already listed local flour, not the amount of money, food or employment.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from app.experiments.renewable_economy import renewable_trial


_METRICS=("work_completed","physiological_work_refusals","paid_orders",
          "prework_paid_orders","paid_morning_meals","severe_hunger_person_days",
          "no_local_flour_offer_person_days","affordable_local_flour_person_days",
          "paid_revenue_minor","closing_treasury_minor")


def compare_prework_food(*, output: Path, seed: int=77, days: int=30,
                         initial_fatigue: bool=True) -> dict:
    if type(seed) is not int or type(days) is not int or not 2<=days<=90 or type(initial_fatigue) is not bool:
        raise ValueError("Prework study needs integer seed, 2-90 days and boolean fatigue.")
    if output.exists():
        raise FileExistsError("Never overwrite a previous paid-food experiment.")
    output.mkdir(parents=True)
    constant=dict(seed=seed,days=days,adaptive=True,regeneration_per_day=1,
        individual_work_and_harvest=True,individual_households=True,
        individual_recovery=True,sequential_care=True,
        paid_morning_care=True,paid_food_world_time=True,
        initial_fatigue=initial_fatigue,finite_community_food=True,
        community_meals_per_location=0,coordinated_labor_market=True,
        firm_cash_discipline=True)
    arms={}
    for label,enabled in (("afternoon_only",False),("prework_market",True)):
        report=renewable_trial(output=output/label,
                               prework_paid_market=enabled,**constant)
        if (not report["money_conserved"]
            or report["opening_world_cash_minor"]!=report["closing_world_cash_minor"]
            or report["funding_during_run_minor"]!=0
            or sum(report["opening_public_provisions"].values())!=0
            or sum(report["closing_public_provisions"].values())!=0
            or not all(b["reconciles"] for b in report["enterprise_cash_bridges"])):
            raise AssertionError("Prework purchase cannot mint money or public food.")
        paid=sum(d["paid_orders"] for d in report["daily"])
        prework=sum(d["prework_paid_orders"] for d in report["daily"])
        revenue=sum(d["fulfilled_revenue_minor"] for d in report["daily"])
        if (paid<prework or
            revenue!=sum(d["prework_paid_revenue_minor"]+
                         (d["fulfilled_revenue_minor"]-d["prework_paid_revenue_minor"])
                         for d in report["daily"])):
            raise AssertionError("Morning and afternoon receipts double counted.")
        reach=report["wage_food_circulation"][
            "purchase_opportunity_person_days_by_barrier"]
        arms[label]={
            "work_completed":sum(d["work_completed"] for d in report["daily"]),
            "physiological_work_refusals":sum(d["work_refusal_physiology"] for d in report["daily"]),
            "paid_orders":paid,"prework_paid_orders":prework,
            "paid_morning_meals":sum(d["paid_morning_meals"] for d in report["daily"]),
            "severe_hunger_person_days":report["household_access_summary"]["person_days_severe_hunger"],
            "no_local_flour_offer_person_days":reach["no_local_flour_offer"],
            "affordable_local_flour_person_days":reach["affordable_local_flour"],
            "paid_revenue_minor":revenue,
            "closing_treasury_minor":sum(
                b["treasury_balance_minor"] for b in report["enterprise_cash_bridges"]),
            "daily":[{
                "day":d["day"],"prework_paid_orders":d["prework_paid_orders"],
                "paid_orders":d["paid_orders"],"work_completed":d["work_completed"],
                "paid_morning_meals":d["paid_morning_meals"],
                "physiology_refusals":d["work_refusal_physiology"],
            } for d in report["daily"]],
            "raw_report":f"{label}/renewable-report.json",
        }
        if not enabled and prework!=0:
            raise AssertionError("Baseline unexpectedly purchased before work.")
    comparison={
        "protocol":"ACE voluntary real prework food purchase trial v1",
        "seed":seed,"days":days,"initial_fatigue":initial_fatigue,
        "intervention":"Only adds a voluntary purchase from preexisting locally listed food before work, sharing one daily purchase checkpoint.",
        "new_money_minor":0,"free_public_food_units":0,
        "afternoon_only":arms["afternoon_only"],
        "prework_market":arms["prework_market"],
        "differences":{key:arms["prework_market"][key]-arms["afternoon_only"][key] for key in _METRICS},
        "limitations":[
            "Morning food must already be offered locally and be affordable with the buyer's actual wallet.",
            "A purchase is voluntary and consumes real existing seller stock, not a free worker ration.",
            "One daily purchase is shared between the morning and afternoon markets.",
            "Absence of available goods can make the intervention inoperative; that is an empirical result.",
            "One seed and horizon do not guarantee crisis escape or prove universal policy effectiveness.",
        ],
    }
    (output/"prework-paid-food-comparison.json").write_text(
        json.dumps(comparison,ensure_ascii=False,indent=2,sort_keys=True),encoding="utf-8")
    return comparison


def main():
    parser=argparse.ArgumentParser(description="ACE paired real morning food trade economy")
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--days",type=int,choices=(30,60,90),default=30)
    parser.add_argument("--seed",type=int,default=77)
    parser.add_argument("--no-initial-fatigue",action="store_true")
    args=parser.parse_args()
    print(json.dumps(compare_prework_food(output=args.output,days=args.days,
        seed=args.seed,initial_fatigue=not args.no_initial_fatigue),
        ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()

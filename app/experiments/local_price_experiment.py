"""Matched local retail-price experiments over the authoritative ACE economy.

Price is a bounded seller policy parameter, not a transfer of money or food.
The observer compares aggregate cash, paid sales, work, hunger and local access.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from app.experiments.renewable_economy import renewable_trial


def compare_local_prices(*, output: Path, seed: int = 77, days: int = 30,
                         baseline_price_minor: int = 95,
                         treatment_price_minor: int = 100,
                         regeneration_per_day: int = 1) -> dict:
    if (type(seed) is not int or type(days) is not int or not 2 <= days <= 90
            or type(regeneration_per_day) is not int or not 0 <= regeneration_per_day <= 2
            or type(baseline_price_minor) is not int or not 1 <= baseline_price_minor <= 125
            or type(treatment_price_minor) is not int or not 1 <= treatment_price_minor <= 125
            or baseline_price_minor == treatment_price_minor):
        raise ValueError("Paired prices must differ and use valid bounded scenario parameters.")
    if output.exists():
        raise FileExistsError("Paired experiment cannot overwrite existing output.")
    output.mkdir(parents=True)
    fixed=dict(seed=seed, days=days, adaptive=True,
        regeneration_per_day=regeneration_per_day,
        individual_households=True,individual_work_and_harvest=True,
        individual_recovery=True,sequential_care=True,paid_morning_care=True,
        paid_food_world_time=True,initial_fatigue=True,
        finite_community_food=True,community_meals_per_location=0,
        coordinated_labor_market=True)
    results={}
    for label,price in (("baseline",baseline_price_minor),("treatment",treatment_price_minor)):
        report=renewable_trial(output=output/label,
            adaptive_initial_price_minor=price,**fixed)
        if (not report["money_conserved"] or report["funding_during_run_minor"]!=0
                or report["opening_world_cash_minor"]!=report["closing_world_cash_minor"]
                or not all(b["reconciles"] for b in report["enterprise_cash_bridges"])
                or sum(report["opening_public_provisions"].values())!=0
                or sum(report["closing_public_provisions"].values())!=0):
            raise AssertionError("Paid-price experiment violated cash/public-food audits.")
        access=report["household_access_summary"]
        results[label]={
            "price_minor":price,
            "paid_orders":sum(day["paid_orders"] for day in report["daily"]),
            "orders_completed":sum(day["work_completed"] for day in report["daily"]),
            "paid_revenue_minor":sum(day["fulfilled_revenue_minor"] for day in report["daily"]),
            "real_meals":report["consumed_by_type"].get("flour:units",0),
            "severe_hunger_person_days":access["person_days_severe_hunger"],
            "without_food_person_days":access["person_days_hungry_without_paid_food"],
            "no_offer_person_days":access["person_days_no_local_offer"],
            "unaffordable_offer_person_days":access["person_days_offer_not_affordable"],
            "affordable_offer_person_days":access["person_days_offer_affordable"],
            "physiology_work_refusals":sum(d["work_refusal_physiology"] for d in report["daily"]),
            "treasury_shortages":sum(d["insufficient_treasury"] for d in report["daily"]),
            "last_production_day":access["last_production_day"],
            "last_paid_purchase_day":access["last_paid_purchase_day"],
            "cash_conserved":True,
        }
    b,t=results["baseline"],results["treatment"]
    comparison={
        "protocol":"ACE matched local price and wage-cashflow sensitivity v1",
        "seed":seed,"days":days,"regeneration_per_day":regeneration_per_day,
        "fixed_initial_public_food_units":0,"funding_during_run_minor":0,
        "baseline":b,"treatment":t,
        "differences":{key:t[key]-b[key] for key in (
            "paid_orders","orders_completed","paid_revenue_minor","real_meals",
            "severe_hunger_person_days","without_food_person_days",
            "no_offer_person_days","unaffordable_offer_person_days",
            "affordable_offer_person_days","physiology_work_refusals","treasury_shortages")},
        "limitations":[
            "Price is an explicit scenario policy intervention, not autonomous learned pricing.",
            "Public maximum advertised demand is 125 minor units, not proof of buyer affordability.",
            "A higher quoted price may reduce sales even while raising per-sale revenue.",
            "Enterprise capital is initially endowed; cash conservation does not imply viability.",
            "This is a paired finite-horizon causal price comparison, not proof of sustainable recovery.",
        ],
    }
    (output/"price-comparison.json").write_text(
        json.dumps(comparison,indent=2,sort_keys=True,ensure_ascii=False),encoding="utf-8")
    return comparison


def main() -> None:
    parser=argparse.ArgumentParser(description="Matched ACE local retail pricing experiment")
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--seed",type=int,default=77)
    parser.add_argument("--days",type=int,default=30)
    parser.add_argument("--baseline-price-minor",type=int,default=95)
    parser.add_argument("--treatment-price-minor",type=int,default=100)
    parser.add_argument("--regeneration-per-day",type=int,default=1)
    args=parser.parse_args()
    report=compare_local_prices(**vars(args))
    print(json.dumps(report,indent=2,ensure_ascii=False))


if __name__=="__main__":
    main()

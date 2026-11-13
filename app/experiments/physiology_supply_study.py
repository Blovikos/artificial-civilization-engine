"""Matched ACE physiology-supply studies using only genuine physical state.

The single experimental intervention is initial fatigue. Every wage, harvested
unit, sale, meal and physical recovery action remains authoritative.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from app.experiments.renewable_economy import renewable_trial


def matched_physiology_supply(*, output: Path, seed: int=77, days: int=30,
                              regeneration_per_day: int=1) -> dict:
    if (type(seed) is not int or type(days) is not int
        or not 2<=days<=90 or type(regeneration_per_day) is not int
        or regeneration_per_day not in (0,1,2)):
        raise ValueError("Use an integer seed, 2-90 days and ecology 0, 1 or 2.")
    if output.exists():
        raise FileExistsError("Matched physiology experiment cannot overwrite data.")
    output.mkdir(parents=True)
    shared=dict(seed=seed,days=days,adaptive=True,
        individual_households=True,individual_work_and_harvest=True,
        individual_recovery=True,sequential_care=True,
        paid_morning_care=True,paid_food_world_time=True,
        finite_community_food=True,community_meals_per_location=0,
        coordinated_labor_market=True,firm_cash_discipline=True,
        regeneration_per_day=regeneration_per_day)
    arms={}
    for name,initial in (("unfatigued",False),("fatigued",True)):
        report=renewable_trial(output=output/name,initial_fatigue=initial,**shared)
        if (not report["money_conserved"]
            or report["opening_world_cash_minor"]!=report["closing_world_cash_minor"]
            or report["funding_during_run_minor"]!=0
            or not all(x["reconciles"] for x in report["enterprise_cash_bridges"])
            or sum(report["opening_public_provisions"].values())!=0
            or sum(report["closing_public_provisions"].values())!=0):
            raise AssertionError("Real cash or finite free-food invariants violated.")
        observed=report["physiology_supply_chain"]
        flow=report["wage_food_circulation"]
        if (observed["completed_production_orders"]!=sum(d["work_completed"] for d in report["daily"])
            or observed["paid_food_purchases"]!=flow["actual_paid_orders"]):
            raise AssertionError("Physical timeline does not match authoritative records.")
        arms[name]={
            "initial_fatigue":initial,
            "work_completed":observed["completed_production_orders"],
            "physiological_refusals":observed["physiological_work_refusals"],
            "production_unavailable":observed["production_unavailable"],
            "paid_meals":report["consumed_by_type"].get("flour:units",0),
            "paid_orders":flow["actual_paid_orders"],
            "no_local_offer_person_days":flow[
                "purchase_opportunity_person_days_by_barrier"]["no_local_flour_offer"],
            "severe_hunger_person_days":report["household_access_summary"]["person_days_severe_hunger"],
            "work_food_timeline":observed,
            "raw_report":f"{name}/renewable-report.json",
        }
    metrics=("work_completed","physiological_refusals","production_unavailable",
             "paid_meals","paid_orders","no_local_offer_person_days",
             "severe_hunger_person_days")
    summary={
        "protocol":"ACE matched initial-physiology work and food circulation v1",
        "days":days,"seed":seed,"regeneration_per_day":regeneration_per_day,
        "intervention":"Initial resident fatigue differs; all other world parameters held fixed.",
        "additional_funding_minor":0,"free_public_food_units":0,
        "unfatigued":arms["unfatigued"],"fatigued":arms["fatigued"],
        "fatigued_minus_unfatigued":{
            k:arms["fatigued"][k]-arms["unfatigued"][k] for k in metrics},
        "limitations":[
            "The intervention changes only initial fatigue; later physiology and economic behavior can diverge endogenously.",
            "Matched seed does not establish population-wide causality from one small scenario.",
            "Observing absent listings does not prove whether production, offer retention, physical geography or buyer timing caused them.",
            "Paid wages, purchases, meals, production and sleep remain real ACE transactions.",
            "The reported observer aggregate is inaccessible to individual resident and enterprise policies.",
        ],
    }
    (output/"physiology-supply-comparison.json").write_text(
        json.dumps(summary,ensure_ascii=False,indent=2,sort_keys=True),encoding="utf-8")
    return summary


def main() -> None:
    parser=argparse.ArgumentParser(description="ACE matched initial-fatigue economy")
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--days",type=int,choices=(30,60,90),default=30)
    parser.add_argument("--seed",type=int,default=77)
    parser.add_argument("--regeneration-per-day",type=int,choices=(0,1,2),default=1)
    a=parser.parse_args()
    print(json.dumps(matched_physiology_supply(**vars(a)),ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()

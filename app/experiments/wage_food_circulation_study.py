"""Two-ecology diagnostic of the wage -> local supply -> paid food chain.

All causality-sensitive choices stay inside ACE transactions. This module only
compares reported opportunities and completed economic events.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from app.experiments.renewable_economy import renewable_trial


def study_wage_food_circulation(*, output: Path, days: int=30,
                                seed: int=77, regeneration_levels: tuple[int,...]=(0,1)) -> dict:
    if (type(days) is not int or not 2<=days<=90 or type(seed) is not int
        or type(regeneration_levels) is not tuple
        or not 1<=len(regeneration_levels)<=3
        or any(type(level) is not int or level not in (0,1,2)
               for level in regeneration_levels)
        or len(set(regeneration_levels))!=len(regeneration_levels)):
        raise ValueError("Use 2-90 days, integer seed and unique ecology levels 0-2.")
    if output.exists():
        raise FileExistsError("A circulation study must never overwrite prior results.")
    output.mkdir(parents=True)
    scenarios={}
    for regen in regeneration_levels:
        report=renewable_trial(
            output=output/f"regeneration_{regen}",seed=seed,days=days,
            regeneration_per_day=regen,adaptive=True,
            individual_work_and_harvest=True,individual_households=True,
            individual_recovery=True,sequential_care=True,
            paid_morning_care=True,paid_food_world_time=True,
            initial_fatigue=True,finite_community_food=True,
            community_meals_per_location=0,coordinated_labor_market=True,
            firm_cash_discipline=True,
        )
        circulation=report["wage_food_circulation"]
        if (not report["money_conserved"]
            or report["opening_world_cash_minor"]!=report["closing_world_cash_minor"]
            or report["funding_during_run_minor"]!=0
            or not all(b["reconciles"] for b in report["enterprise_cash_bridges"])
):
            raise AssertionError("Market diagnostic must preserve true money conservation.")
        if (sum(report["opening_public_provisions"].values())!=0
            or sum(report["closing_public_provisions"].values())!=0):
            raise AssertionError("Market diagnostic must never introduce public food.")
        if (circulation["actual_paid_orders"]!=sum(d["paid_orders"] for d in report["daily"])
            or circulation["issued_work_opportunities"]!=sum(
                d["work_opportunities_issued"] for d in report["daily"])):
            raise AssertionError("Circulation totals disagree with original day journals.")
        scenarios[str(regen)]={
            "regeneration_per_day":regen,
            "paid_orders":circulation["actual_paid_orders"],
            "work_completed":sum(d["work_completed"] for d in report["daily"]),
            "real_meals":report["consumed_by_type"].get("flour:units",0),
            "severe_hunger_person_days":report["household_access_summary"]["person_days_severe_hunger"],
            "paid_revenue_minor":sum(d["fulfilled_revenue_minor"] for d in report["daily"]),
            "circulation":circulation,
            "raw_report":f"regeneration_{regen}/renewable-report.json",
        }
    result={
        "protocol":"ACE real cash and food economic circulation diagnostic v1",
        "days":days,"seed":seed,"regeneration_levels":list(regeneration_levels),
        "scenarios":scenarios,"extra_funding_minor":0,"seeded_public_food_units":0,
        "limitations":[
            "This is an observer diagnosis, not a causal intervention, guaranteed wage or free food.",
            "True personal affordability is read only by observer, never disclosed to another agent.",
            "A current affordable listing is not a purchase, consent or an inventory reservation.",
            "Physiology, available local production and household purchasing power may jointly constrain trade.",
            "The aggregate result does not prove which specific constraint is dominant under all worlds.",
        ],
    }
    (output/"wage-food-circulation.json").write_text(
        json.dumps(result,sort_keys=True,indent=2,ensure_ascii=False),encoding="utf-8")
    return result


def main() -> None:
    parser=argparse.ArgumentParser(description="ACE wage-food economic circulation diagnosis")
    parser.add_argument("--output",required=True,type=Path)
    parser.add_argument("--days",type=int,choices=(30,60,90),default=30)
    parser.add_argument("--seed",type=int,default=77)
    parser.add_argument("--regeneration",type=int,action="append")
    args=parser.parse_args()
    result=study_wage_food_circulation(
        output=args.output,days=args.days,seed=args.seed,
        regeneration_levels=tuple(args.regeneration) if args.regeneration else (0,1))
    print(json.dumps(result,indent=2,ensure_ascii=False))


if __name__=="__main__":
    main()

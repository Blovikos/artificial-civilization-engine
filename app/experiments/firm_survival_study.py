"""Matched longitudinal survival observations for authoritative ACE firms.

Observer only. Identical world inputs; the sole intervention is the optional
own-cash recovery policy. This study neither directs actors nor creates funds.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from app.experiments.renewable_economy import renewable_trial


METRICS = (
    "paid_orders", "paid_revenue_minor", "real_meals",
    "work_completed", "severe_hunger_person_days",
    "without_paid_food_person_days", "treasury_shortages",
    "firm_cash_pressure_days", "firm_negative_operating_days",
    "firm_sales_active_days", "firm_sales_drought_days",
    "manager_pause_events", "manager_resume_events",
    "end_manager_paused_firms", "end_cash_pressure_firms",
    "closing_firm_treasury_minor",
)


def summarize_survival(report: dict) -> dict:
    """Classify real committed periods, not model intentions or accounting profit."""
    days=report["days"]
    history=report["firm_cash_history"]
    if len(history)!=days:
        raise AssertionError("Expected exactly one audited firm close per day.")
    by_firm={}
    pressure_days=negative_days=sales_days=zero_sales_days=0
    for idx,entry in enumerate(history):
        if entry["day"]!=idx+1:
            raise AssertionError("Firm close days must be continuous and ordered.")
        ids=set()
        for item in entry["firms"]:
            oid=item["organization_id"]
            if oid in ids or not item["cash_reconciles"]:
                raise AssertionError("Duplicate firm or unreconciled close.")
            ids.add(oid)
            previous=by_firm.get(oid)
            if previous is not None and item["day"]<=previous["day"]:
                raise AssertionError("Firm close moved backwards in time.")
            if previous is not None:
                sales=item["sales_minor"]-previous["sales_minor"]
                operating=item["operating_net_minor"]-previous["operating_net_minor"]
                if (sales<0 or item["payroll_minor"]<previous["payroll_minor"]
                        or item["changes_since_previous_minor"]!=
                        item["total_net_minor"]-previous["total_net_minor"]):
                    raise AssertionError("Cumulative firm ledger changed nonmonotonically.")
            else:
                # Earliest close covers the first actual simulated day, with
                # no additional day-zero journal. Opening capital is financing,
                # not a sale.
                sales=item["sales_minor"]
                operating=item["operating_net_minor"]
            if sales<0:
                raise AssertionError("Negative committed sales.")
            pressure_days+=int(item["cash_pressure"])
            negative_days+=int(operating<0)
            sales_days+=int(sales>0)
            zero_sales_days+=int(sales==0)
            by_firm[oid]=item
        if idx and ids!=set(by_firm):
            raise AssertionError("A firm's daily close disappeared.")
    if not by_firm:
        raise AssertionError("No enterprises were monitored.")
    actions=report["firm_crisis_actions"]
    if not report["firm_crisis_management"] and actions:
        raise AssertionError("Baseline scenario unexpectedly changed firm policy.")
    seen=set()
    pauses=resumes=0
    latest_policy={}
    for change in actions:
        key=(change["day"],change["organization_id"])
        if key in seen or change["organization_id"] not in by_firm:
            raise AssertionError("Invalid duplicate or foreign manager action.")
        if not 1<=change["day"]<=days:
            raise AssertionError("Manager action outside study horizon.")
        previous=latest_policy.get(change["organization_id"])
        if previous is not None and change["day"]<=previous["day"]:
            raise AssertionError("Firm policy history is not chronologically ordered.")
        seen.add(key)
        latest_policy[change["organization_id"]]=change
        pauses+=int(change["manager_paused"])
        resumes+=int(not change["manager_paused"])
    if (not report["money_conserved"]
            or report["opening_world_cash_minor"]!=report["closing_world_cash_minor"]
            or report["funding_during_run_minor"]!=0
            or not all(b["reconciles"] for b in report["enterprise_cash_bridges"])
            or sum(report["opening_public_provisions"].values())!=0
            or sum(report["closing_public_provisions"].values())!=0):
        raise AssertionError("Long-run study violated world cash/public-food invariants.")
    by_bridge={b["organization_id"]:b for b in report["enterprise_cash_bridges"]}
    for oid,close in by_firm.items():
        if oid not in by_bridge or close["treasury_minor"]!=by_bridge[oid]["treasury_balance_minor"]:
            raise AssertionError("Final firm cash not confirmed by treasury bridge.")
    return {
        "paid_orders":sum(day["paid_orders"] for day in report["daily"]),
        "paid_revenue_minor":sum(day["fulfilled_revenue_minor"] for day in report["daily"]),
        "real_meals":report["consumed_by_type"].get("flour:units",0),
        "work_completed":sum(day["work_completed"] for day in report["daily"]),
        "severe_hunger_person_days":report["household_access_summary"]["person_days_severe_hunger"],
        "without_paid_food_person_days":report["household_access_summary"]["person_days_hungry_without_paid_food"],
        "treasury_shortages":sum(day["insufficient_treasury"] for day in report["daily"]),
        "firm_cash_pressure_days":pressure_days,
        "firm_negative_operating_days":negative_days,
        "firm_sales_active_days":sales_days,
        "firm_sales_drought_days":zero_sales_days,
        "manager_pause_events":pauses,
        "manager_resume_events":resumes,
        "end_manager_paused_firms":sum(
            int(a["manager_paused"]) for a in latest_policy.values()),
        "end_cash_pressure_firms":sum(c["cash_pressure"] for c in by_firm.values()),
        "closing_firm_treasury_minor":sum(c["treasury_minor"] for c in by_firm.values()),
        "firms":len(by_firm),"days":days,
        "cash_conserved":True,"no_public_food":True,
    }


def compare_firm_survival(*, output: Path, seed: int=77, days: int=30,
                          regeneration_per_day: int=1) -> dict:
    """Real matched baseline vs recovery policy, optionally for 90 days."""
    if (type(seed) is not int or type(days) is not int or
            not 2<=days<=90 or type(regeneration_per_day) is not int
            or regeneration_per_day not in (0,1,2)):
        raise ValueError("Use an integer seed, 2-90 days and ecology level 0-2.")
    if output.exists():
        raise FileExistsError("Cannot overwrite a previous survival experiment.")
    output.mkdir(parents=True)
    fixed=dict(seed=seed,days=days,adaptive=True,
        regeneration_per_day=regeneration_per_day,
        individual_households=True,individual_work_and_harvest=True,
        individual_recovery=True,sequential_care=True,
        paid_morning_care=True,paid_food_world_time=True,
        initial_fatigue=True,finite_community_food=True,
        community_meals_per_location=0,coordinated_labor_market=True,
        firm_cash_discipline=True)
    results={}
    for name,managed in (("baseline",False),("recovery",True)):
        report=renewable_trial(output=output/name,
            firm_crisis_management=managed,**fixed)
        results[name]=summarize_survival(report)
    base,treat=results["baseline"],results["recovery"]
    if (base["firms"]!=treat["firms"] or
            base["days"]!=treat["days"]):
        raise AssertionError("Unmatched firm populations or horizons.")
    result={
        "protocol":"ACE matched enterprise survival under finite-food economy v1",
        "seed":seed,"days":days,"regeneration_per_day":regeneration_per_day,
        "fixed_initial_public_food_units":0,
        "additional_funding_minor":0,
        "intervention":"recovery has private 3-close crisis policy; baseline only cautious cash-responsive asking price",
        "baseline":base,"recovery":treat,
        "differences":{m:treat[m]-base[m] for m in METRICS},
        "limitations":[
            "This compares deterministic decision policies in actual transactional worlds, not live paid LLM behavior.",
            "Revenue and operating cash flow are not net profit or formal insolvency.",
            "A manager pause is not automatic evidence of financial survival or a firm liquidation.",
            "The experiment includes initial company capitalization and renewable natural resources.",
            "Scarcity and hunger may persist even with conserved money; not evidence of economic self-sufficiency.",
            "Only an observer sees aggregate cross-firm outcomes; individual providers remain bounded by their own records.",
        ],
    }
    (output/"firm-survival-comparison.json").write_text(
        json.dumps(result,ensure_ascii=False,sort_keys=True,indent=2),encoding="utf-8")
    return result


def main() -> None:
    parser=argparse.ArgumentParser(description="ACE matched 30-90-day firm survival study")
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--seed",type=int,default=77)
    parser.add_argument("--days",type=int,choices=(30,60,90),default=30)
    parser.add_argument("--regeneration-per-day",type=int,choices=(0,1,2),default=1)
    a=parser.parse_args()
    result=compare_firm_survival(**vars(a))
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()

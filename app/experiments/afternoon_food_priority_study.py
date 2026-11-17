"""Actual food-buyer order against the recurrent day-five economy cliff.

Changes only the order in which residents get a purchase opportunity after
work. Every purchase, meal, wage, personal decision and shortage remains real.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from app.experiments.renewable_economy import renewable_trial


def _last_day(days: list[dict], metric: str) -> int | None:
    return next((d["day"] for d in reversed(days) if d[metric] > 0), None)


def compare_afternoon_priority(*, output: Path, days: int=30,
                               seeds: tuple[int, ...]=(77,88)) -> dict:
    if type(days) is not int or not 6 <= days <= 90:
        raise ValueError("Six to ninety days required to observe the cliff.")
    if not seeds or len(set(seeds)) != len(seeds) or any(type(s) is not int for s in seeds):
        raise ValueError("Distinct integer seed(s) are required.")
    if output.exists():
        raise FileExistsError("Do not overwrite simulated authoritative worlds.")
    pairs = {}
    for seed in seeds:
        for fatigued in (False,True):
            key=f"seed-{seed}-"+("fatigued" if fatigued else "unfatigued")
            arms={}
            for order in ("sorted","workers-first"):
                report=renewable_trial(
                    output=output/key/order, seed=seed,days=days,adaptive=True,
                    regeneration_per_day=1, initial_fatigue=fatigued,
                    individual_households=True, individual_work_and_harvest=True,
                    individual_recovery=True, sequential_care=True,
                    paid_morning_care=True, paid_food_world_time=True,
                    finite_community_food=True, community_meals_per_location=0,
                    coordinated_labor_market=True, firm_cash_discipline=True,
                    afternoon_purchase_order=order,
                    afternoon_purchase_role_audit=True,
                )
                if (not report["money_conserved"] or report["funding_during_run_minor"]!=0
                    or not all(b["reconciles"] for b in report["enterprise_cash_bridges"])
                    or any(report["opening_public_provisions"].values())):
                    raise AssertionError("Market-priority comparison violated conservation.")
                data=report["daily"]
                if any(d["afternoon_paid_purchase_roles"]["total"] != d["paid_orders"] for d in data):
                    raise AssertionError("Role receipts do not reconcile to actual paid purchases.")
                arms[order]={
                    "opening_money": report["opening_world_cash_minor"],
                    "closing_money":report["closing_world_cash_minor"],
                    "opening_materials":report["opening_materials"],
                    "work_completed":sum(d["work_completed"] for d in data),
                    "paid_orders":sum(d["paid_orders"] for d in data),
                    "paid_meals":sum(d["flour_eaten"] for d in data),
                    "severe_hunger_person_days": report["household_access_summary"]["person_days_severe_hunger"],
                    "no_local_offer_person_days":report["wage_food_circulation"][
                        "purchase_opportunity_person_days_by_barrier"]["no_local_flour_offer"],
                    "harvested_units":sum(d["harvested"] for d in data),
                    "last_work_day":_last_day(data,"work_completed"),
                    "last_purchase_day":_last_day(data,"paid_orders"),
                    "last_ten_day_work":sum(d["work_completed"] for d in data[-10:]),
                    "last_ten_day_paid_meals":sum(d["flour_eaten"] for d in data[-10:]),
                    "purchase_by_role":{
                        role:sum(d["afternoon_paid_purchase_roles"][role] for d in data)
                        for role in ("manager","worker")
                    },
                    "daily":[
                        {
                            "day":d["day"],"work_completed":d["work_completed"],
                            "paid_orders":d["paid_orders"],"flour_eaten":d["flour_eaten"],
                            "work_body_ready":d["prework_capacity"]["body_can_attempt_work"],
                            "work_body_hunger_only":d["prework_capacity"]["hunger_only"],
                            "manager_purchases":d["afternoon_paid_purchase_roles"]["manager"],
                            "worker_purchases":d["afternoon_paid_purchase_roles"]["worker"],
                        } for d in data
                    ],
                }
            a,b=arms["sorted"],arms["workers-first"]
            if a["opening_money"]!=b["opening_money"] or a["opening_materials"]!=b["opening_materials"]:
                raise AssertionError("The two buyer schedules must start from identical resources.")
            arms["worker_first_minus_sorted"]={
                k:b[k]-a[k] for k in (
                    "work_completed","paid_orders","paid_meals",
                    "severe_hunger_person_days","no_local_offer_person_days",
                    "harvested_units","last_ten_day_work","last_ten_day_paid_meals",
                )
            }
            pairs[key]=arms
    result={
        "protocol":"ACE actual afternoon food priority cliff study v1",
        "days":days,"seeds":list(seeds),
        "policy":"Change only the postwork purchase invitation order; residents retain private choice.",
        "groups":pairs,
        "limitations":[
            "An invitation-order intervention is a matched scheduling contrast, not a universal food security policy.",
            "Manager and worker receipts are role-only aggregates, never private consumer identifiers.",
            "No upstream production, wage, meal, stock, transport, physiology or credit rule was changed.",
            "Only one consumer can buy each physical portion; purchase order is a real scarcity mechanism.",
        ],
    }
    output.mkdir(parents=True,exist_ok=True)
    (output/"summary.json").write_text(
        json.dumps(result,ensure_ascii=False,indent=2,sort_keys=True),
        encoding="utf-8",
    )
    return result


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--days",type=int,default=30)
    args=parser.parse_args()
    study=compare_afternoon_priority(output=args.output,days=args.days)
    for group,arms in study["groups"].items():
        print(json.dumps({
            "group":group,
            "baseline":{k:arms["sorted"][k] for k in
                        ("last_work_day","work_completed","paid_meals","purchase_by_role")},
            "workers_first":{k:arms["workers-first"][k] for k in
                             ("last_work_day","work_completed","paid_meals","purchase_by_role")},
        },ensure_ascii=False,sort_keys=True))


if __name__=="__main__":
    main()

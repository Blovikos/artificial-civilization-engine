"""Matched bounded true extraction before starvation, not imaginary resource growth.

Each actual extraction is individually proposed by a local manager, then
transacted by RenewableResourceEngine. The only primary treatment is a
larger explicit *local owned-stock goal*; no action is forced to occur.
"""
from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from app.experiments.renewable_economy import renewable_trial


def _last_positive(days: list[dict], field: str) -> int | None:
    return next((day["day"] for day in reversed(days) if day[field] > 0), None)


def _summarize(report: dict) -> dict:
    days=report["daily"]
    reasons=Counter()
    barriers=Counter()
    for row in days:
        audit=row["harvest_feasibility"]
        if audit is None or audit["observed_opportunities"] != 3:
            raise AssertionError("All three managers must have real audited opportunities.")
        reasons.update(audit["primary_reasons"])
        barriers.update(audit["cooccurring_barriers"])
    actual=sum(row["harvested"] for row in days)
    harvested_sources=sum(source["harvested_quantity"] for source in report["sources"])
    if actual != harvested_sources or actual != sum(
        row["harvest_feasibility"]["proposed_units"] for row in days
    ):
        raise AssertionError("Proposed, committed, and audited local extraction differ.")
    roles={
        role:sum(row["afternoon_paid_purchase_roles"][role] for row in days)
        for role in ("manager","worker","other")
    }
    if sum(roles.values()) != sum(d["paid_orders"] for d in days):
        raise AssertionError("Only genuine personal sales may enter role aggregates.")
    return {
        "opening_materials":report["opening_materials"],
        "closing_materials":report["closing_materials"],
        "opening_net_cash_minor":report["opening_world_cash_minor"],
        "closing_net_cash_minor":report["closing_world_cash_minor"],
        "harvest_target_units":report["harvest_target_per_local_source_units"],
        "actual_harvest_units":actual,
        "last_harvest_day":_last_positive(days,"harvested"),
        "last_work_day":_last_positive(days,"work_completed"),
        "last_purchase_day":_last_positive(days,"paid_orders"),
        "work_completed":sum(d["work_completed"] for d in days),
        "paid_orders":sum(d["paid_orders"] for d in days),
        "paid_meals":sum(d["flour_eaten"] for d in days),
        "last_ten_work":sum(d["work_completed"] for d in days[-10:]),
        "last_ten_meals":sum(d["flour_eaten"] for d in days[-10:]),
        "severe_hunger_person_days":report["household_access_summary"][
            "person_days_severe_hunger"
        ],
        "purchases_by_role":roles,
        "harvest_primary_reasons":dict(sorted(reasons.items())),
        "harvest_cooccurring_barriers":dict(sorted(barriers.items())),
        "first_twelve_days":[
            {
                "day":d["day"],"harvested":d["harvested"],
                "skipped_extraction":d["skipped_extraction"],
                "work_completed":d["work_completed"],
                "paid_orders":d["paid_orders"],
                "paid_meals":d["flour_eaten"],
                "harvest_reasons":d["harvest_feasibility"]["primary_reasons"],
                "cooccurring_barriers":d["harvest_feasibility"]["cooccurring_barriers"],
            }
            for d in days[:12]
        ],
    }


def compare_early_harvest(*, output: Path, days: int=30,
                          seeds: tuple[int,...]=(77,88)) -> dict:
    if type(days) is not int or not 12 <= days <= 90:
        raise ValueError("This study needs 12–90 virtual days.")
    if not seeds or any(type(s) is not int for s in seeds) or len(set(seeds))!=len(seeds):
        raise ValueError("Study seed values must be distinct integers.")
    if output.exists():
        raise FileExistsError("Cannot overwrite existing authoritative simulation.")

    groups={}
    for seed in seeds:
        for fatigue in (False, True):
            for order in ("sorted", "workers-first"):
                key=f"seed-{seed}-"+("fatigued" if fatigue else "unfatigued")+"-"+order
                arms={}
                for label,target in (("reactive-one-batch",1),("anticipatory-twelve-batches",12)):
                    report=renewable_trial(
                        output=output/key/label,seed=seed,days=days,
                        adaptive=True,regeneration_per_day=1,
                        initial_fatigue=fatigue,
                        individual_households=True,individual_work_and_harvest=True,
                        individual_recovery=True,sequential_care=True,
                        paid_morning_care=True,paid_food_world_time=True,
                        finite_community_food=True,community_meals_per_location=0,
                        coordinated_labor_market=True,firm_cash_discipline=True,
                        afternoon_purchase_order=order,
                        afternoon_purchase_role_audit=True,
                        harvest_feasibility_audit=True,
                        harvest_reserve_batches=target,
                    )
                    if (not report["money_conserved"] or report["funding_during_run_minor"]
                        or not all(x["reconciles"] for x in report["enterprise_cash_bridges"])
                        or any(report["opening_public_provisions"].values())
                        or any(report["closing_public_provisions"].values())):
                        raise AssertionError("True harvesting cannot mint material or money.")
                    arms[label]=_summarize(report)
                a=arms["reactive-one-batch"]
                b=arms["anticipatory-twelve-batches"]
                if a["opening_materials"]!=b["opening_materials"] or a["opening_net_cash_minor"]!=b["opening_net_cash_minor"]:
                    raise AssertionError("Harvest strategy comparison must retain initial resources.")
                diff=("actual_harvest_units","work_completed","paid_orders","paid_meals",
                      "severe_hunger_person_days","last_ten_work","last_ten_meals")
                arms["anticipatory_minus_reactive"]={key:b[key]-a[key] for key in diff}
                groups[key]=arms
    summary={
        "protocol":"ACE genuine local inventory reserve and physiological harvest cliff v1",
        "days":days,"seeds":list(seeds),"groups":groups,
        "intervention":"Different private owned-input reserve goals: 2 vs 24 units. Only an authorized, physically capable manager may voluntarily extract from a finite replenishing local source.",
        "limitations":[
            "The large reserve is a counterfactual planning target, not an automatic extraction or free endowment.",
            "Managers' physiological thresholds and private food budgets remain unchanged.",
            "Worker-first retail is a separate crossed condition; no resident is forced to purchase.",
            "Zero harvest when starvation has begun is an allowed individual refusal, not silently repaired.",
            "The observer reports anonymized decision-gate counts and real transaction totals only.",
            "Sustainable livelihood cannot be inferred merely from earlier real harvesting.",
        ],
    }
    output.mkdir(parents=True,exist_ok=True)
    (output/"summary.json").write_text(
        json.dumps(summary,ensure_ascii=False,indent=2,sort_keys=True),
        encoding="utf-8",
    )
    for key,group in groups.items():
        print(json.dumps({
            "group":key,
            "baseline":{k:group["reactive-one-batch"][k]
                        for k in ("actual_harvest_units","work_completed","last_work_day")},
            "anticipatory":{k:group["anticipatory-twelve-batches"][k]
                            for k in ("actual_harvest_units","work_completed","last_work_day")},
        },sort_keys=True))
    return summary


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--days",type=int,default=30)
    args=parser.parse_args()
    compare_early_harvest(output=args.output,days=args.days)


if __name__=="__main__":
    main()

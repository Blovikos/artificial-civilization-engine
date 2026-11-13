"""Observer-only physiological capacity and local production-to-food visibility.

Do not convert a likely reason into a definitive causal claim. These
measurements are snapshots of real actor bodily state before the work action.
"""
from __future__ import annotations

from collections import Counter


def workforce_snapshot(people, jobs) -> dict:
    """Aggregate work-relevant private body states, never reveal worker IDs."""
    by_id={p.character_id:p for p in people}
    seen=set()
    states=Counter()
    for job in jobs:
        if job.worker_id in seen:
            raise ValueError("Duplicate worker capacity observation.")
        seen.add(job.worker_id)
        worker=by_id[job.worker_id]
        hungry=worker.body.hunger>0.9
        exhausted=worker.body.energy<0.2
        if hungry and exhausted:
            states["hunger_and_exhaustion"]+=1
        elif hungry:
            states["hunger_only"]+=1
        elif exhausted:
            states["exhaustion_only"]+=1
        else:
            states["body_can_attempt_work"]+=1
    return {
        "workplace_workers_observed":len(seen),
        "hunger_only":states["hunger_only"],
        "exhaustion_only":states["exhaustion_only"],
        "hunger_and_exhaustion":states["hunger_and_exhaustion"],
        "body_can_attempt_work":states["body_can_attempt_work"],
    }


def summarize_physiology_supply(days: list[dict]) -> dict:
    if not days:
        raise ValueError("No daily workforce observations.")
    totals=Counter()
    timeline=[]
    for number,day in enumerate(days,1):
        if day["day"]!=number:
            raise AssertionError("Days must be ordered.")
        capacity=day["prework_capacity"]
        if sum(capacity[k] for k in ("hunger_only","exhaustion_only",
                "hunger_and_exhaustion","body_can_attempt_work"))!=capacity["workplace_workers_observed"]:
            raise AssertionError("Workforce body categories are not exclusive.")
        for k in ("hunger_only","exhaustion_only","hunger_and_exhaustion",
                  "body_can_attempt_work"):
            totals[k]+=capacity[k]
        for k in ("work_opportunities_issued","work_completed",
                  "work_refusal_physiology","production_unavailable",
                  "new_offers","paid_orders","harvested"):
            totals[k]+=day[k]
        timeline.append({
            "day":number,
            "prework_body_unavailable":sum(capacity[k] for k in (
                "hunger_only","exhaustion_only","hunger_and_exhaustion")),
            "work_opportunities_issued":day["work_opportunities_issued"],
            "work_completed":day["work_completed"],
            "local_new_offers":day["new_offers"],
            "paid_orders":day["paid_orders"],
        })
    return {
        "prework_worker_person_days_by_body_state":{
            k:totals[k] for k in ("hunger_only","exhaustion_only",
                "hunger_and_exhaustion","body_can_attempt_work")},
        "issued_work_opportunities":totals["work_opportunities_issued"],
        "completed_production_orders":totals["work_completed"],
        "physiological_work_refusals":totals["work_refusal_physiology"],
        "production_unavailable":totals["production_unavailable"],
        "new_enterprise_offers":totals["new_offers"],
        "paid_food_purchases":totals["paid_orders"],
        "real_renewable_harvested_units":totals["harvested"],
        "daily_timeline":timeline,
        "limitations":[
            "Body-state snapshots precede work and are distinct from reasons returned by the worker decision policy.",
            "An issued opportunity is not an accepted or completed shift.",
            "New-offer decisions are not necessarily distinct active edible listings or physical units.",
            "Correlations in a timeline do not by themselves establish causality.",
        ],
    }

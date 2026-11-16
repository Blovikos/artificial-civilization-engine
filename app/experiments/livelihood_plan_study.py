"""Matched offline evidence-derived day-plan study, with honest null results."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from app.experiments.renewable_economy import renewable_trial


def compare_private_livelihood_plans(*, output: Path, seed: int,
                                     days: int = 30) -> dict:
    if type(seed) is not int or type(days) is not int or not 2 <= days <= 90:
        raise ValueError("The private-plan study requires an integer seed and 2–90 days.")
    if output.exists():
        raise FileExistsError("Experiment must not overwrite previous results.")
    comparison = {}
    for label, planned in (("reactive", False), ("personal_plans", True)):
        report = renewable_trial(
            output=output / label, seed=seed, days=days,
            adaptive=True, regeneration_per_day=1,
            individual_work_and_harvest=True, individual_households=True,
            individual_recovery=True, sequential_care=True,
            paid_morning_care=True, paid_food_world_time=True,
            prework_paid_market=True, finite_community_food=True,
            community_meals_per_location=0, initial_fatigue=True,
            coordinated_labor_market=True, firm_cash_discipline=True,
            opening_flour_per_mill=6, opening_wallet_minor=95,
            adaptive_flour_price_minor=25, prework_flour_listing=True,
            keep_afternoon_flour_listing=True, afternoon_fresh_flour_only=True,
            learn_livelihood_plans=planned,
        )
        if not report["money_conserved"] or report["funding_during_run_minor"] != 0:
            raise AssertionError("Personal planning must preserve cash.")
        if not all(bridge["reconciles"] for bridge in report["enterprise_cash_bridges"]):
            raise AssertionError("Organization cash bridges must reconcile.")
        daily = report["daily"]
        comparison[label] = {
            "paid_orders": sum(item["paid_orders"] for item in daily),
            "paid_meals": sum(item["flour_eaten"] for item in daily),
            "work_completed": sum(item["work_completed"] for item in daily),
            "personal_sleep_actions": sum(item["personal_sleep_actions"] for item in daily),
            "work_plan_overrides": sum(item["livelihood_work_overrides"] for item in daily),
            "work_plan_committed": sum(item["livelihood_work_committed"] for item in daily),
            "evidence_memories": report["resident_experiences_recorded"],
            "observed_local_shortages": 0,
            "closing_world_cash_minor": report["closing_world_cash_minor"],
            "plan_days_by_focus": {
                focus: sum(item["livelihood_plan_counts"].get(focus, 0)
                           for item in daily if item["livelihood_plan_counts"] is not None)
                for focus in ("none", "food", "work", "recovery")
            },
        }
        if planned:
            from app.persistence.sqlite_store import SQLiteStore
            from app.domain.models import MemoryEntry
            store = SQLiteStore(output / label / "renewable.sqlite3")
            with store._connect() as c:
                rows = c.execute(
                    "SELECT memory_json FROM character_memories"
                ).fetchall()
            comparison[label]["observed_local_shortages"] = sum(
                "local-offer-gap" in MemoryEntry.model_validate_json(row["memory_json"]).tags
                for row in rows
            )
    summary = {"seed": seed, "days": days, "arms": comparison}
    (output / "private-livelihood-comparison.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--days", type=int, default=30)
    args = parser.parse_args()
    print(json.dumps(compare_private_livelihood_plans(
        output=args.output, seed=args.seed, days=args.days), indent=2))


if __name__ == "__main__":
    main()

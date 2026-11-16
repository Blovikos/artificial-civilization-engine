"""Matched offline validation of private livelihood planning under real shocks.

Observer metrics never enter personal choices; every arm executes authoritative
economy and physical actions with the same initial conditions per seed.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from app.domain.models import MemoryEntry
from app.experiments.renewable_economy import renewable_trial
from app.persistence.sqlite_store import SQLiteStore

SCENARIOS = ("ordinary", "scarcity", "workforce")


def compare_private_livelihood_plans(
    *, output: Path, seed: int, days: int = 30, scenario: str = "ordinary",
) -> dict:
    if type(seed) is not int or type(days) is not int or not 2 <= days <= 90:
        raise ValueError("The private-plan study requires an integer seed and 2–90 days.")
    if scenario not in SCENARIOS:
        raise ValueError(f"Unknown private-plan scenario: {scenario}")
    if scenario == "workforce" and days < 4:
        raise ValueError("A workforce departure requires at least four simulation days.")
    if output.exists():
        raise FileExistsError("Experiment must not overwrite previous results.")

    parameters = {
        "regeneration_per_day": 0 if scenario == "scarcity" else 1,
        "opening_flour_per_mill": 2 if scenario == "scarcity" else 6,
        "opening_wallet_minor": 95,
        "workforce_departure_day": days // 2 if scenario == "workforce" else None,
    }
    comparison = {}
    for label, planned in (("reactive", False), ("personal_plans", True)):
        report = renewable_trial(
            output=output / label, seed=seed, days=days,
            adaptive=True, initial_fatigue=True,
            individual_work_and_harvest=True, individual_households=True,
            individual_recovery=True, sequential_care=True,
            paid_morning_care=True, paid_food_world_time=True,
            prework_paid_market=True, finite_community_food=True,
            community_meals_per_location=0, coordinated_labor_market=True,
            firm_cash_discipline=True, adaptive_flour_price_minor=25,
            prework_flour_listing=True, keep_afternoon_flour_listing=True,
            afternoon_fresh_flour_only=True, learn_livelihood_plans=planned,
            **parameters,
        )
        if not report["money_conserved"] or report["funding_during_run_minor"] != 0:
            raise AssertionError("Personal planning must preserve total world cash.")
        if report["opening_world_cash_minor"] != report["closing_world_cash_minor"]:
            raise AssertionError("World balances do not reconcile.")
        if not all(b["reconciles"] for b in report["enterprise_cash_bridges"]):
            raise AssertionError("Enterprise cash bridge must reconcile.")
        if any(report["opening_public_provisions"].values()) or any(
            report["closing_public_provisions"].values()
        ):
            raise AssertionError("Study must not create public food.")

        daily = report["daily"]
        tail = daily[-min(days, 10):]
        metrics = ("paid_orders", "flour_eaten", "work_completed",
                   "personal_sleep_actions", "livelihood_work_overrides",
                   "livelihood_work_committed", "harvested", "voluntary_work_declines")
        counts = {key: sum(day[key] for day in daily) for key in metrics}
        counts.update({
            "severe_hunger_person_days":
                report["household_access_summary"]["person_days_severe_hunger"],
            "late_paid_meals": sum(day["flour_eaten"] for day in tail),
            "late_work_completed": sum(day["work_completed"] for day in tail),
            "late_paid_orders": sum(day["paid_orders"] for day in tail),
            "prework_unavailable_person_days": sum(
                day["prework_capacity"]["hunger_only"]
                + day["prework_capacity"]["exhaustion_only"]
                + day["prework_capacity"]["hunger_and_exhaustion"]
                for day in daily
            ),
            "closing_firm_cash_minor": sum(
                b["treasury_balance_minor"] for b in report["enterprise_cash_bridges"]
            ),
            "evidence_memories": report["resident_experiences_recorded"],
            "observed_local_shortages": 0,
            "plan_days_by_focus": {
                focus: sum(
                    item["livelihood_plan_counts"].get(focus, 0)
                    for item in daily if item["livelihood_plan_counts"] is not None
                )
                for focus in ("none", "food", "work", "recovery")
            },
        })
        if planned:
            store = SQLiteStore(output / label / "renewable.sqlite3")
            with store._connect() as c:
                rows = c.execute("SELECT memory_json FROM character_memories").fetchall()
            counts["observed_local_shortages"] = sum(
                "local-offer-gap" in MemoryEntry.model_validate_json(row["memory_json"]).tags
                for row in rows
            )
        comparison[label] = counts

    # Differences are observations, never claims of statistical significance.
    shared = (
        "paid_orders", "flour_eaten", "work_completed",
        "personal_sleep_actions", "harvested", "voluntary_work_declines",
        "severe_hunger_person_days", "late_paid_meals",
        "late_work_completed", "late_paid_orders",
        "prework_unavailable_person_days", "closing_firm_cash_minor",
    )
    summary = {
        "protocol": "ACE private livelihood plans matched study v2",
        "seed": seed, "days": days, "scenario": scenario, "parameters": parameters,
        "arms": comparison,
        "personal_plans_minus_reactive": {
            key: comparison["personal_plans"][key] - comparison["reactive"][key]
            for key in shared
        },
    }
    (output / "private-livelihood-comparison.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--days", type=int, default=30)
    parser.add_argument("--scenario", choices=SCENARIOS, default="ordinary")
    args = parser.parse_args()
    print(json.dumps(compare_private_livelihood_plans(
        output=args.output, seed=args.seed, days=args.days,
        scenario=args.scenario), indent=2))


if __name__ == "__main__":
    main()

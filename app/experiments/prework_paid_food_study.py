"""Matched real local prework-food purchase experiment, no synthetic subsidies.

The intervention changes *when* a resident may voluntarily spend existing cash
on already listed local flour, not the amount of money, food or employment.
"""
from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from app.experiments.renewable_economy import renewable_trial


_METRICS=("work_completed","physiological_work_refusals","paid_orders",
          "prework_paid_orders","paid_morning_meals","severe_hunger_person_days",
          "no_local_flour_offer_person_days","affordable_local_flour_person_days",
          "paid_revenue_minor","closing_treasury_minor")


def compare_prework_food(*, output: Path, seed: int=77, days: int=30,
                         initial_fatigue: bool=True,
                         opening_flour_per_mill: int=0,
                         initial_price_minor: int=95,
                         include_postpayroll: bool=False,
                         opening_wallet_minor: int=0,
                         prework_flour_listing: bool=False,
                         keep_afternoon_flour_listing: bool=False,
                         afternoon_fresh_flour_only: bool=False,
                         household_food_reserve_days: int=0) -> dict:
    if type(household_food_reserve_days) is not int or not 0 <= household_food_reserve_days <= 3:
        raise ValueError("Household food reserve must be 0–3 days.")
    if type(afternoon_fresh_flour_only) is not bool or (
        afternoon_fresh_flour_only and not keep_afternoon_flour_listing
    ):
        raise ValueError("Fresh flour listing requires the afternoon flour window.")
    if type(keep_afternoon_flour_listing) is not bool or (
        keep_afternoon_flour_listing and not prework_flour_listing
    ):
        raise ValueError("Keeping afternoon flour listing requires prework flour listing.")
    if type(prework_flour_listing) is not bool:
        raise ValueError("Prework flour listing must be boolean.")
    if type(opening_wallet_minor) is not int or not 0 <= opening_wallet_minor <= 125:
        raise ValueError("Opening wallet allocation must be 0–125 minor RUB.")
    if type(include_postpayroll) is not bool:
        raise ValueError("Post-payroll study option must be boolean.")
    if type(initial_price_minor) is not int or not 1 <= initial_price_minor <= 125:
        raise ValueError("Initial flour quote must be 1–125 minor RUB.")
    if type(opening_flour_per_mill) is not int or not 0 <= opening_flour_per_mill <= 12:
        raise ValueError("Opening flour must be 0–12 units per mill.")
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
        firm_cash_discipline=True, opening_flour_per_mill=opening_flour_per_mill,
        adaptive_flour_price_minor=initial_price_minor,
        opening_wallet_minor=opening_wallet_minor,
        prework_flour_listing=prework_flour_listing,
        keep_afternoon_flour_listing=keep_afternoon_flour_listing,
        afternoon_fresh_flour_only=afternoon_fresh_flour_only,
        household_food_reserve_days=household_food_reserve_days)
    arms={}
    labels = ["afternoon_only", "prework_market"]
    if include_postpayroll:
        labels.append("postpayroll_market")
    for label in labels:
        enabled = label == "prework_market"
        postpayroll = label == "postpayroll_market"
        report=renewable_trial(output=output/label, prework_paid_market=enabled,
                               postpayroll_paid_market=postpayroll, **constant)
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
        postpayroll_paid = sum(d["postpayroll_paid_orders"] for d in report["daily"])
        if any(
            d["prework_paid_orders"] + d["postpayroll_paid_orders"] > d["paid_orders"]
            or d["prework_paid_revenue_minor"] + d["postpayroll_paid_revenue_minor"]
            > d["fulfilled_revenue_minor"]
            for d in report["daily"]
        ):
            raise AssertionError("Early purchases must be included in the day's totals.")
        reach=report["wage_food_circulation"][
            "purchase_opportunity_person_days_by_barrier"]
        supply=report["flour_supply_phase_summary"]["phases"]
        phase_days={}
        for phase in ("before_prework","after_listing","after_household_market"):
            summary=supply[phase]
            if (summary["days_without_active_offer"]>days or
                summary["days_with_unlisted_free_stock"]>days):
                raise AssertionError("Invalid daily flour listing timeline.")
            phase_days[phase]={
                "days_without_active_offer":summary["days_without_active_offer"],
                "days_with_unlisted_free_stock":summary["days_with_unlisted_free_stock"],
                "active_offer_unit_days":summary["total_observed_active_offer_unit_days"],
                "physical_stock_unit_days":summary["total_observed_physical_unit_days"],
            }
        daily_supply=[]
        for record in report["daily"]:
            observed=record["flour_supply_phases"]
            before=observed["before_prework"]
            listed=observed["after_listing"]
            end=observed["after_household_market"]
            for stage in (before,listed,end):
                if (stage["active_offer_units"]+stage["unlisted_unreserved_units"]
                    +stage["production_reserved_units"]>stage["physical_units"]):
                    raise AssertionError("Flour reservations exceed physical inventory.")
            daily_supply.append({
                "day":record["day"],
                "before_prework_stock":before["physical_units"],
                "before_prework_offered":before["active_offer_units"],
                "after_listing_stock":listed["physical_units"],
                "after_listing_offered":listed["active_offer_units"],
                "after_listing_unlisted":listed["unlisted_unreserved_units"],
                "after_household_offered":end["active_offer_units"],
                "after_household_stock":end["physical_units"],
                "completed_work_units":record["work_completed"],
                "new_offers":record["new_offers"],
                "paid_purchases":record["paid_orders"],
                "prework_purchases":record["prework_paid_orders"],
                "prework_offer_decisions": record["prework_offer_decisions"],
                "afternoon_flour_offer_decisions": record["afternoon_flour_offer_decisions"],
                "opening_carried_paid_flour_units": record["opening_carried_paid_flour_units"],
                "paid_flour_consumed_units": record["flour_eaten"],
                "closing_carried_paid_flour_units": record["closing_carried_paid_flour_units"],
            })
        morning_outcomes = Counter()
        no_local_with_world_offers = 0
        postpayroll_outcomes = Counter()
        for day in report["daily"]:
            postpayroll_outcomes.update(day["postpayroll_market_outcomes"] or {})
            outcomes = day["prework_market_outcomes"]
            if outcomes is not None:
                morning_outcomes.update(outcomes)
                if day["flour_supply_phases"]["before_prework"]["active_offer_units"]:
                    no_local_with_world_offers += outcomes.get("no_local_flour_offer", 0)
        arms[label]={
            "flour_supply_by_phase":phase_days,
            "prework_market_outcomes": dict(morning_outcomes) if enabled else None,
            "no_local_offer_with_world_offers": no_local_with_world_offers if enabled else None,
            "daily_flour_supply":daily_supply,
            "prework_offer_decisions": sum(d["prework_offer_decisions"] for d in daily_supply),
            "afternoon_flour_offer_decisions": sum(
                d["afternoon_flour_offer_decisions"] for d in daily_supply
            ),
            "carried_paid_flour_at_opening_unit_days": sum(
                d["opening_carried_paid_flour_units"] for d in daily_supply
            ),
            "carried_paid_flour_at_close_unit_days": sum(
                d["closing_carried_paid_flour_units"] for d in daily_supply
            ),
            "work_completed":sum(d["work_completed"] for d in report["daily"]),
            "physiological_work_refusals":sum(d["work_refusal_physiology"] for d in report["daily"]),
            "paid_orders":paid,"prework_paid_orders":prework,
            "postpayroll_paid_orders": postpayroll_paid,
            "postpayroll_market_outcomes": dict(postpayroll_outcomes) if postpayroll else None,
            "paid_morning_meals":sum(d["paid_morning_meals"] for d in report["daily"]),
            "paid_meals_on_offer_free_mornings": sum(
                d["paid_morning_meals"] for d in report["daily"]
                if d["flour_supply_phases"]["before_prework"]["active_offer_units"] == 0
            ),
            "severe_hunger_person_days":report["household_access_summary"]["person_days_severe_hunger"],
            "no_local_flour_offer_person_days":reach["no_local_flour_offer"],
            "affordable_local_flour_person_days":reach["affordable_local_flour"],
            "paid_revenue_minor":revenue,
            "opening_flour_units": report["opening_materials"].get("flour:units", 0),
            "closing_flour_units": report["closing_materials"].get("flour:units", 0),
            "paid_flour_consumed_units": report["consumed_by_type"].get("flour:units", 0),
            "opening_world_cash_minor": report["opening_world_cash_minor"],
            "opening_wallet_transfer_minor": report["opening_wallet_transfer_minor"],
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
        "opening_flour_per_mill": opening_flour_per_mill,
        "initial_price_minor": initial_price_minor,
        "household_food_reserve_days": household_food_reserve_days,
        "opening_wallet_minor": opening_wallet_minor,
        "prework_flour_listing": prework_flour_listing,
        "keep_afternoon_flour_listing": keep_afternoon_flour_listing,
        "afternoon_fresh_flour_only": afternoon_fresh_flour_only,
        "intervention":"Only adds a voluntary purchase from preexisting locally listed food before work, sharing one daily purchase checkpoint.",
        "new_money_minor":0,"free_public_food_units":0,
        "afternoon_only":arms["afternoon_only"],
        "prework_market":arms["prework_market"],
        "differences":{key:arms["prework_market"][key]-arms["afternoon_only"][key] for key in _METRICS},
        "timing_evidence":{
            label:{
                "days_with_no_prework_offer_but_later_listing":sum(
                    d["before_prework_offered"]==0 and d["after_listing_offered"]>0
                    for d in arm["daily_flour_supply"]),
                "days_with_unlisted_stock_after_listing":sum(
                    d["after_listing_unlisted"]>0 for d in arm["daily_flour_supply"]),
                "days_with_stock_but_no_listing_after_work":sum(
                    d["after_listing_stock"]>0 and d["after_listing_offered"]==0
                    for d in arm["daily_flour_supply"]),
                "days_with_no_physical_company_flour_after_work":sum(
                    d["after_listing_stock"]==0 for d in arm["daily_flour_supply"]),
            } for label,arm in arms.items()
        },
        "limitations":[
            "Morning food must already be offered locally and be affordable with the buyer's actual wallet.",
            "A purchase is voluntary and consumes real existing seller stock, not a free worker ration.",
            "One daily purchase is shared between the morning and afternoon markets.",
            "Absence of available goods can make the intervention inoperative; that is an empirical result.",
            "One seed and horizon do not guarantee crisis escape or prove universal policy effectiveness.",
            "Aggregated available flour is not necessarily local or affordable to a particular buyer.",
            "These snapshots do not prove the cause of work refusals or purchases.",
        ],
    }
    if include_postpayroll:
        comparison["postpayroll_market"] = arms["postpayroll_market"]
        comparison["postpayroll_minus_prework"] = {
            key: arms["postpayroll_market"][key] - arms["prework_market"][key]
            for key in (*_METRICS, "postpayroll_paid_orders", "paid_flour_consumed_units")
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

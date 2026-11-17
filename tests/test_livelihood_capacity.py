"""Authoritative source, pay and food behavior in an opt-in feasible fixture."""
import pytest

from app.experiments.renewable_economy import renewable_trial
from app.experiments.livelihood_capacity_study import _outcome, compare_livelihood_capacity
from app.simulation.manager_service_pay import VerifiedManagerServicePay


def _balanced(tmp_path, name, regeneration=4, *, fatigued=False, days=3):
    return renewable_trial(
        output=tmp_path/name, seed=88, days=days,
        adaptive=True, regeneration_per_day=regeneration,
        initial_fatigue=fatigued, individual_households=True,
        individual_work_and_harvest=True, individual_recovery=True,
        sequential_care=True, paid_morning_care=True, paid_food_world_time=True,
        finite_community_food=True, community_meals_per_location=0,
        coordinated_labor_market=True, firm_cash_discipline=True,
        afternoon_purchase_order="workers-first", afternoon_purchase_role_audit=True,
        harvest_feasibility_audit=True, work_food_pipeline_audit=True,
        food_capacity_profile="balanced-mills",
        harvest_reserve_batches=6, opening_wallet_minor=100,
        adaptive_initial_price_minor=100,
    )


def test_real_mill_capacity_has_finite_resources_and_audited_cash(tmp_path):
    report = _balanced(tmp_path, "balanced")
    bounds = report["food_livelihood_bounds"]
    assert bounds["daily_consumers"] == 6
    assert bounds["daily_flour_work_capacity"] == 6
    assert bounds["daily_grain_regeneration_units"] == 12
    assert bounds["daily_grain_needed_at_full_work"] == 12
    assert bounds["minimum_portions_per_person_day"] == 2
    assert bounds["daily_required_portions"] == 12
    assert not bounds["physically_sufficient_throughput_if_all_choose_to_act"]
    assert report["opening_wallet_transfer_minor"] == 600
    assert report["money_conserved"]
    assert report["funding_during_run_minor"] == 0
    assert len(report["sources"]) == 3
    assert all(s["resource_type"] == "grain" and s["capacity"] == 8
               and s["opening_quantity"] == 4 for s in report["sources"])
    assert all(entry["reconciles"] for entry in report["enterprise_cash_bridges"])
    assert all(day["afternoon_paid_purchase_roles"]["total"] == day["paid_orders"]
               for day in report["daily"])
    assert _outcome(report)["paid_meals"] <= _outcome(report)["paid_purchases"]


def test_no_regeneration_is_a_physical_negative_control(tmp_path):
    renewing = _balanced(tmp_path, "renewing")
    depleted = _balanced(tmp_path, "depleted", 0)
    assert renewing["opening_materials"] == depleted["opening_materials"]
    assert renewing["opening_wallet_transfer_minor"] == depleted["opening_wallet_transfer_minor"]
    assert sum(s["regenerated_quantity"] for s in depleted["sources"]) == 0
    assert all(s["opening_quantity"] == 4 for s in depleted["sources"])
    assert depleted["food_livelihood_bounds"]["daily_grain_regeneration_units"] == 0
    assert not depleted["food_livelihood_bounds"]["physically_sufficient_throughput_if_all_choose_to_act"]
    assert renewing["money_conserved"] and depleted["money_conserved"]


def test_invalid_profiles_fail_closed_before_world_creation(tmp_path):
    bad = (
        {"food_capacity_profile": "unknown"},
        {"food_capacity_profile": "balanced-mills", "regeneration_per_day": 5},
        {"food_capacity_profile": "balanced-mills", "harvest_reserve_batches": 12},
    )
    for index, patch in enumerate(bad):
        output = tmp_path/f"bad-{index}"
        with pytest.raises(ValueError):
            renewable_trial(output=output, days=3, **patch)
        assert not output.exists()
    with pytest.raises(ValueError):
        compare_livelihood_capacity(output=tmp_path/"study", seeds=(88, 88))
    assert not (tmp_path/"study").exists()


def test_manager_payment_explicitly_bounded():
    for amount in (0, -1, 101, True, 1.5):
        with pytest.raises(ValueError):
            VerifiedManagerServicePay(None, fee_minor=amount)


def test_dense_meals_require_more_real_grain_and_can_cover_daily_hunger(tmp_path):
    report = renewable_trial(
        output=tmp_path/"dense", seed=88, days=3,
        adaptive=True, regeneration_per_day=6, initial_fatigue=False,
        individual_households=True, individual_work_and_harvest=True,
        individual_recovery=True, sequential_care=True,
        paid_morning_care=True, paid_food_world_time=True,
        finite_community_food=True, community_meals_per_location=0,
        coordinated_labor_market=True, firm_cash_discipline=True,
        afternoon_purchase_order="workers-first",
        afternoon_purchase_role_audit=True,
        harvest_feasibility_audit=True, food_capacity_profile="dense-meals",
        harvest_reserve_batches=4, opening_wallet_minor=100,
        adaptive_initial_price_minor=100,
    )
    b=report["food_livelihood_bounds"]
    assert b["daily_hunger_gain"] == pytest.approx(.72)
    assert b["hunger_relief_per_meal"] == pytest.approx(.85)
    assert b["minimum_portions_per_person_day"] == 1
    assert b["daily_consumers"] == 6
    assert b["daily_required_portions"] == 6
    assert b["daily_flour_work_capacity"] == 6
    assert b["daily_grain_regeneration_units"] == 18
    assert b["daily_grain_needed_at_full_work"] == 18
    assert b["grain_per_food_portion"] == 3
    assert b["physically_sufficient_throughput_if_all_choose_to_act"]
    assert report["money_conserved"]
    assert all(entry["reconciles"] for entry in report["enterprise_cash_bridges"])
    assert all(source["capacity"]==12 and source["opening_quantity"]==6
               for source in report["sources"])
    assert sum(day["flour_eaten"] for day in report["daily"]) > 0
    assert sum(day["harvested"] for day in report["daily"]) == sum(
        source["harvested_quantity"] for source in report["sources"]
    )

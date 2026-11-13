"""Real scenario and fake database regression for read-only flour supply auditing."""
import pytest

from app.experiments.food_supply_phases import (
    flour_supply_snapshot, summarize_flour_supply_phases,
)
from app.experiments.renewable_economy import renewable_trial


def test_real_two_day_supply_phases_are_aggregated_and_conserved(tmp_path):
    report = renewable_trial(
        output=tmp_path / "supply", days=2, seed=77, adaptive=True,
        individual_households=True, individual_work_and_harvest=True,
        individual_recovery=True, sequential_care=True,
        paid_morning_care=True, paid_food_world_time=True,
        prework_paid_market=True, finite_community_food=True,
        community_meals_per_location=0, coordinated_labor_market=True,
        initial_fatigue=True,
    )
    assert report["money_conserved"]
    assert report["funding_during_run_minor"] == 0
    assert len(report["daily"]) == 2
    assert report["flour_supply_phase_summary"]["phases"]["before_prework"]
    for day in report["daily"]:
        assert set(day["flour_supply_phases"]) == {
            "before_prework", "after_listing", "after_household_market",
        }
        for observation in day["flour_supply_phases"].values():
            assert observation["physical_units"] >= observation["active_offer_units"]
            assert observation["physical_units"] >= observation["unlisted_unreserved_units"]
            assert observation["active_offer_units"] >= 0
            assert observation["production_reserved_units"] >= 0
            assert not any(key.endswith("_id") for key in observation)
    assert report["flour_supply_phase_summary"]["phases"]["before_prework"]["days_without_active_offer"] <= 2


def test_phase_summary_rejects_empty_data():
    with pytest.raises(ValueError):
        summarize_flour_supply_phases([])

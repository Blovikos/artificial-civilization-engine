"""Read-only production gate audit against actual wage-food settlement."""
import json

import pytest

from app.experiments.renewable_economy import renewable_trial
from app.experiments.work_food_continuity_study import compare_work_food_pipeline
from app.experiments.work_food_pipeline import classify_work_gates, summarize_work_food_pipeline


def _gates(**changes):
    names = (
        "contract", "facility", "worker_here", "manager_here", "payroll",
        "orders_allowed", "capacity", "inputs", "body",
    )
    return {**dict.fromkeys(names, True), **changes}


def test_work_gate_classification_counts_independent_simultaneous_failures():
    assert classify_work_gates(_gates()) == ("ready_for_choice", [])
    assert classify_work_gates(_gates(
        payroll=False, inputs=False, body=False
    )) == ("unfunded_payroll", [
        "unfunded_payroll", "unreserved_inputs_missing", "worker_body_unready"
    ])
    assert classify_work_gates(_gates(
        facility=False, worker_here=None, manager_here=None, inputs=None,
        capacity=None
    )) == ("facility_unavailable", ["facility_unavailable"])
    with pytest.raises(ValueError):
        classify_work_gates({"inputs": False})
    with pytest.raises(ValueError):
        classify_work_gates(_gates(payroll=1))


def test_short_work_food_observer_reconciles_authentic_world(tmp_path):
    result = renewable_trial(
        output=tmp_path / "world", days=3, seed=77, adaptive=True,
        regeneration_per_day=1, individual_work_and_harvest=True,
        individual_households=True, coordinated_labor_market=True,
        individual_recovery=True, sequential_care=True,
        finite_community_food=True, community_meals_per_location=0,
        paid_morning_care=True, paid_food_world_time=True,
        prework_paid_market=True, firm_cash_discipline=True,
        opening_flour_per_mill=6, opening_wallet_minor=95,
        adaptive_flour_price_minor=25, prework_flour_listing=True,
        keep_afternoon_flour_listing=True, afternoon_fresh_flour_only=True,
        work_food_pipeline_audit=True,
    )
    assert result["money_conserved"]
    assert all(b["reconciles"] for b in result["enterprise_cash_bridges"])
    assert result["work_food_pipeline"]["overall"]["observed_workplaces"] == 9
    for day in result["daily"]:
        observation = day["work_food_feasibility"]
        assert observation["observed_workplaces"] == 3
        assert sum(observation["primary_reasons"].values()) == 3
        assert "resident-" not in json.dumps(observation)
        assert observation["ready_for_choice"] <= 3
    assert result["work_food_pipeline"]["overall"]["work_completed"] == sum(
        d["work_completed"] for d in result["daily"]
    )
    assert result["work_food_pipeline"]["last_ten_days"]["observed_workplaces"] == 9


def test_invalid_inputs_do_not_create_experiment(tmp_path):
    with pytest.raises(ValueError):
        renewable_trial(output=tmp_path / "invalid", work_food_pipeline_audit=True)
    assert not (tmp_path / "invalid").exists()
    with pytest.raises(ValueError):
        compare_work_food_pipeline(output=tmp_path / "duplicate", seeds=(77, 77))
    assert not (tmp_path / "duplicate").exists()


def test_aggregate_refuses_noncontiguous_or_empty_days():
    with pytest.raises(ValueError):
        summarize_work_food_pipeline([])
    with pytest.raises(AssertionError):
        summarize_work_food_pipeline([{"day": 2}])

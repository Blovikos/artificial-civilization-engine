"""Real employment, production and market activity through authoritative world steps."""
import csv
import json
import pytest

from app.experiments.civilization import ExperimentConfig, run


def test_integrated_economy_requires_local_workforce():
    with pytest.raises(ValueError, match="two residents"):
        ExperimentConfig(residents=6,enterprises=4,integrated_economy=True)


def test_integrated_world_runs_work_payroll_production_and_daily_audits(tmp_path):
    cfg=ExperimentConfig(seed=7,residents=9,enterprises=3,days=3,
                         ticks_per_day=2,integrated_economy=True)
    summary=run(cfg,tmp_path/"integrated.sqlite3",tmp_path/"report")
    assert summary["integrated_work_outcomes"]["work_accepted"]>=1
    assert summary["final"]["completed_production_orders"]>=1
    assert summary["final"]["work_records"]>=1
    assert summary["final"]["production_delta_units"]<0
    assert summary["final"]["stock_and_transit_units"]==(
        summary["initial"]["stock_and_transit_units"]+
        summary["final"]["production_delta_units"]
    )
    assert summary["final"]["total_account_balance_minor"]==summary["initial"]["total_account_balance_minor"]
    data=list(csv.DictReader((tmp_path/"report"/"daily_metrics.csv").open(encoding="utf-8")))
    assert len(data)==3
    assert int(data[-1]["work_records"])>=1
    resource_counts=json.loads(data[-1]["resources_by_type"])
    completed_deltas=json.loads(data[-1]["production_delta_by_type"])
    initial=summary["initial"]["resources_by_type"]
    for resource,change in completed_deltas.items():
        assert resource_counts.get(resource,0)==initial.get(resource,0)+change
    assert json.loads((tmp_path/"report"/"manifest.json").read_text())["config"]["integrated_economy"]


def test_integrated_economy_production_survives_longer_horizon_and_restart(tmp_path):
    cfg=ExperimentConfig(seed=11,residents=12,enterprises=3,days=5,
                         ticks_per_day=2,integrated_economy=True)
    summary=run(cfg,tmp_path/"long.sqlite3",tmp_path/"long-report")
    assert summary["final"]["population"]==12
    assert summary["final"]["world_tick"]>=10
    assert summary["final"]["total_account_balance_minor"]==summary["initial"]["total_account_balance_minor"]
    assert summary["final"]["stock_and_transit_units"]==(
        summary["initial"]["stock_and_transit_units"]+
        summary["final"]["production_delta_units"]
    )


def test_integrated_horizon_is_virtual_days_not_action_count(tmp_path):
    cfg=ExperimentConfig(seed=77,residents=12,enterprises=3,days=7,
                         ticks_per_day=12,integrated_economy=True)
    summary=run(cfg,tmp_path/"clock.sqlite3",tmp_path/"clock-report")
    assert 7 <= summary["actual_virtual_days"] <= 8
    assert summary["restart_performed"]
    assert summary["scheduler_ticks_executed"] <= 7*12*4
    assert summary["final"]["day"] >= 7
    assert summary["final"]["virtual_days_elapsed"] <= 8
    counts=summary["integrated_work_outcomes"]
    assert counts["work_skipped"]==sum(counts[k] for k in (
        "worker_absent","manager_absent","insufficient_treasury",
        "production_unavailable","work_rejected"
    ))
    assert counts["work_accepted"]+counts["work_skipped"]>=7*3

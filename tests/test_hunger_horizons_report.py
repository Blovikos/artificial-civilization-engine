"""Fixture checks for the read-only 30/90-day hunger report."""
import json

import pytest

from scripts.hunger_horizons_report import format_table, summarize_horizons


def _write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")


def _world(days, seed):
    rows = []
    for day in range(1, days + 1):
        hungry = day > 2
        rows.append({
            "day": day,
            "observed_residents": 12,
            "need_updates": 6,
            "severe_hunger_residents_12": 12 if hungry else 0,
            "paid_eaters_12": 1 if day == 1 else 0,
            "paid_orders": 1 if day == 1 else 0,
            "flour_eaten": 1 if day == 1 else 0,
            "work_completed": 1 if day == 1 else 0,
            "harvested": 2 if day == 1 else 0,
            "personal_sleep_actions": 1,
            "household_access": {
                "residents": 6,
                "severe_hunger": 6 if hungry else 0,
            },
        })
    return {
        "days": days,
        "seed": seed,
        "resident_population": 12,
        "money_conserved": True,
        "opening_world_cash_minor": 100,
        "closing_world_cash_minor": 100,
        "funding_during_run_minor": 0,
        "enterprise_cash_bridges": [{"reconciles": True}],
        "opening_public_provisions": {"food": 0},
        "closing_public_provisions": {"food": 0},
        "household_access_summary": {"person_days_severe_hunger": 6 * (days - 2)},
        "physiology_supply_chain": {"completed_production_orders": 1},
        "daily": rows,
    }


def _seed(root, seed=77):
    for days in (30, 90):
        pair = {"days": days, "seed": seed}
        for arm in ("unfatigued", "fatigued"):
            pair[arm] = {"raw_report": f"{arm}/renewable-report.json"}
            _write(root / str(days) / arm / "renewable-report.json",
                   _world(days, seed))
        _write(root / str(days) / "physiology-supply-comparison.json", pair)


def test_hunger_horizons_preserves_distinct_denominators_and_last_ten(tmp_path):
    _seed(tmp_path)
    result = summarize_horizons(tmp_path, seed=77, source_sha="abc123",
                                checkout_sha="merge123")
    arm = result["arms"]["30"]["unfatigued"]
    assert arm["all_days"]["day_end_severe_hunger_over_0_9"] == 12 * 28
    assert arm["all_days"]["resident_days"] == 360
    assert arm["all_days"]["daily_hunger_checkpoint_updates"] == 180
    assert arm["all_days"]["daily_hunger_checkpoint_only_partial"]
    assert arm["all_days"]["all_resident_elapsed_physiology_verified"] is False
    assert arm["all_days"]["market_snapshot_hunger_at_least_0_75"] == 6 * 28
    assert arm["all_days"]["market_observed_resident_days"] == 6 * 30
    assert arm["all_days"]["actual_flour_eaten_portions"] == 1
    assert arm["last_10_days"]["completed_work_orders"] == 0
    assert arm["last_10_days"]["actual_flour_eaten_portions"] == 0
    assert result["arms"]["90"]["unfatigued"]["last_30_days"]["resident_days"] == 360
    assert result["first_30_day_prefix_check"]["unfatigued"][
        "first_30_day_observed_metrics_identical"]
    assert "336 / 360" in format_table(result)
    assert "180/360" in format_table(result)
    assert "НЕЛЬЗЯ" in format_table(result)


def test_horizon_divergence_is_reported_not_mislabeled_as_improvement(tmp_path):
    _seed(tmp_path)
    path = tmp_path / "90" / "fatigued" / "renewable-report.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["daily"][4]["severe_hunger_residents_12"] = 11
    _write(path, data)
    result = summarize_horizons(tmp_path, seed=77, source_sha="abc123")
    assert result["first_30_day_prefix_check"]["fatigued"][
        "divergent_day_numbers"] == [5]
    assert not result["first_30_day_prefix_check"]["fatigued"][
        "first_30_day_observed_metrics_identical"]


@pytest.mark.parametrize("mutation", ["seed", "cash", "missing_day", "missing_market", "missing_checkpoint"])
def test_invalid_or_incomplete_horizon_fails_closed(tmp_path, mutation):
    _seed(tmp_path)
    path = tmp_path / "90" / "unfatigued" / "renewable-report.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    if mutation == "seed":
        data["seed"] = 88
    elif mutation == "cash":
        data["closing_world_cash_minor"] = 110
    elif mutation == "missing_day":
        data["daily"].pop()
    elif mutation == "missing_market":
        data["daily"][0].pop("household_access")
    else:
        data["daily"][0].pop("need_updates")
    _write(path, data)
    with pytest.raises(ValueError):
        summarize_horizons(tmp_path, seed=77, source_sha="abc123")

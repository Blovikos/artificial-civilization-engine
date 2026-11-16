"""Matched offline livelihood study checks genuine ledger and shock parameters."""
import json
import pytest

from app.experiments.livelihood_plan_study import compare_private_livelihood_plans


def test_paired_three_day_study_has_real_audited_counts_and_no_cash_creation(tmp_path):
    output = tmp_path / "paired"
    result = compare_private_livelihood_plans(
        output=output, seed=77, days=3, scenario="ordinary",
    )
    assert result["scenario"] == "ordinary"
    assert set(result["arms"]) == {"reactive", "personal_plans"}
    assert result["parameters"]["workforce_departure_day"] is None
    assert result["arms"]["reactive"]["evidence_memories"] == 0
    assert result["arms"]["personal_plans"]["evidence_memories"] > 0
    assert result["arms"]["personal_plans"]["closing_firm_cash_minor"] >= 0
    assert result["personal_plans_minus_reactive"]["work_completed"] == (
        result["arms"]["personal_plans"]["work_completed"]
        - result["arms"]["reactive"]["work_completed"]
    )
    assert (output / "private-livelihood-comparison.json").exists()
    assert json.loads((output / "private-livelihood-comparison.json").read_text()) == result
    assert len(json.loads((output / "personal_plans" / "renewable-report.json").read_text())["daily"]) == 3
    with pytest.raises(FileExistsError):
        compare_private_livelihood_plans(output=output, seed=77, days=3)


def test_scarcity_and_workforce_conditions_are_explicit_and_matched(tmp_path):
    for scenario in ("scarcity", "workforce"):
        result = compare_private_livelihood_plans(
            output=tmp_path / scenario, seed=88, days=4, scenario=scenario,
        )
        params = result["parameters"]
        assert params["regeneration_per_day"] == (0 if scenario == "scarcity" else 1)
        assert params["workforce_departure_day"] == (2 if scenario == "workforce" else None)
        for arm in ("reactive", "personal_plans"):
            report = json.loads((tmp_path / scenario / arm / "renewable-report.json").read_text())
            assert report["money_conserved"] and report["funding_during_run_minor"] == 0
            assert report["regeneration_per_day"] == params["regeneration_per_day"]


@pytest.mark.parametrize("seed,days,scenario", [
    (True, 30, "ordinary"), (77, 1, "ordinary"),
    (77, 3, "workforce"), (77, 30, "unexpected")
])
def test_invalid_study_design_fails_before_creating_world(tmp_path, seed, days, scenario):
    with pytest.raises(ValueError):
        compare_private_livelihood_plans(
            output=tmp_path / "invalid", seed=seed, days=days, scenario=scenario,
        )
    assert not (tmp_path / "invalid").exists()

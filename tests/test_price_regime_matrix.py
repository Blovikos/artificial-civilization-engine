"""Cross-regime price reports must preserve exact paired differences and audits."""
import json

import pytest

from app.experiments import price_regime_matrix


def test_multi_seed_ecology_matrix_preserves_pair_causality_and_signs(tmp_path, monkeypatch):
    calls = []

    def paired(*, output, seed, days, regeneration_per_day,
               baseline_price_minor, treatment_price_minor):
        calls.append((seed, regeneration_per_day, days, baseline_price_minor, treatment_price_minor))
        output.mkdir(parents=True)
        (output / "price-comparison.json").write_text("{}", encoding="utf-8")
        delta = (seed - 77) if regeneration_per_day == 1 else -(seed - 77)
        return {
            "funding_during_run_minor": 0,
            "fixed_initial_public_food_units": 0,
            "baseline": {"cash_conserved": True, "paid_orders": 3},
            "treatment": {"cash_conserved": True, "paid_orders": 3 + delta},
            "differences": {"paid_orders": delta, "treasury_shortages": -delta},
        }

    monkeypatch.setattr(price_regime_matrix, "compare_local_prices", paired)
    result = price_regime_matrix.compare_price_regimes(
        output=tmp_path / "matrix", seeds=(77, 88), regeneration_levels=(0, 1), days=7,
    )
    assert result["paired_runs"] == 4
    assert calls == [(77, 0, 7, 95, 120), (88, 0, 7, 95, 120),
                     (77, 1, 7, 95, 120), (88, 1, 7, 95, 120)]
    assert result["by_regeneration"]["0"]["outcomes"]["paid_orders"] == {
        "total_difference": -11, "positive_pairs": 0,
        "negative_pairs": 1, "unchanged_pairs": 1,
    }
    assert result["by_regeneration"]["1"]["outcomes"]["paid_orders"] == {
        "total_difference": 11, "positive_pairs": 1,
        "negative_pairs": 0, "unchanged_pairs": 1,
    }
    assert result["by_regeneration"]["1"]["outcomes"]["treasury_shortages"]["total_difference"] == -11
    assert result["funding_during_run_minor"] == 0
    assert result["fixed_initial_public_food_units"] == 0
    assert all((tmp_path / "matrix" / p["pair_report"]).is_file() for p in result["pairs"])
    on_disk = json.loads((tmp_path / "matrix" / "price-regime-matrix.json").read_text(encoding="utf-8"))
    assert on_disk == result


@pytest.mark.parametrize("seeds,levels,days,base,treat", [
    ((), (1,), 7, 95, 120),
    ((77, 77), (1,), 7, 95, 120),
    ((True,), (1,), 7, 95, 120),
    ((77,), (1, 1), 7, 95, 120),
    ((77,), (3,), 7, 95, 120),
    ((77,), (1,), 1, 95, 120),
    ((77,), (1,), 7, 95, 95),
    ((77,), (1,), 7, 95, 126),
    ((77, 88, 99), (0, 1, 2), 7, 95, 120),
])
def test_invalid_matrix_parameters_fail_before_side_effects(tmp_path, seeds, levels, days, base, treat):
    path = tmp_path / "invalid"
    with pytest.raises(ValueError):
        price_regime_matrix.compare_price_regimes(
            output=path, seeds=seeds, regeneration_levels=levels, days=days,
            baseline_price_minor=base, treatment_price_minor=treat,
        )
    assert not path.exists()


def test_matrix_never_overwrites_existing_output(tmp_path):
    path = tmp_path / "existing"
    path.mkdir()
    with pytest.raises(FileExistsError):
        price_regime_matrix.compare_price_regimes(output=path)


def test_matrix_rejects_cash_audit_failure_without_final_report(tmp_path, monkeypatch):
    def invalid_pair(**kwargs):
        return {
            "funding_during_run_minor": 1,
            "fixed_initial_public_food_units": 0,
            "baseline": {"cash_conserved": True},
            "treatment": {"cash_conserved": True},
        }

    monkeypatch.setattr(price_regime_matrix, "compare_local_prices", invalid_pair)
    path = tmp_path / "broken"
    with pytest.raises(AssertionError, match="conserved"):
        price_regime_matrix.compare_price_regimes(
            output=path, seeds=(77,), regeneration_levels=(0,),
        )
    assert not (path / "price-regime-matrix.json").exists()

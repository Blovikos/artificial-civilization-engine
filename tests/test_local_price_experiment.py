"""Market price sensitivity must preserve private wallets and authoritative trade."""
import json
import pytest

from app.experiments.local_price_experiment import compare_local_prices
from app.experiments.renewable_economy import renewable_trial


def test_pair_prices_keep_same_initial_conditions_and_cash(tmp_path):
    result=compare_local_prices(output=tmp_path/"paired",seed=77,days=12,
        baseline_price_minor=95,treatment_price_minor=120)
    assert result["seed"]==77 and result["days"]==12
    assert result["baseline"]["price_minor"]==95
    assert result["treatment"]["price_minor"]==120
    assert result["baseline"]["cash_conserved"]
    assert result["treatment"]["cash_conserved"]
    assert result["funding_during_run_minor"]==0
    assert result["fixed_initial_public_food_units"]==0
    for label in ("baseline","treatment"):
        raw=json.loads((tmp_path/"paired"/label/"renewable-report.json").read_text(encoding="utf-8"))
        assert raw["adaptive_initial_price_minor"]==result[label]["price_minor"]
        assert raw["money_conserved"]
        assert raw["funding_during_run_minor"]==0
        assert sum(raw["opening_public_provisions"].values())==0
        assert raw["household_access_summary"]["person_days_severe_hunger"]>=0
        assert all(bridge["reconciles"] for bridge in raw["enterprise_cash_bridges"])
        assert len(raw["daily"])==12
    baseline_raw=json.loads((tmp_path/"paired"/"baseline"/"renewable-report.json").read_text(encoding="utf-8"))
    treatment_raw=json.loads((tmp_path/"paired"/"treatment"/"renewable-report.json").read_text(encoding="utf-8"))
    assert baseline_raw["opening_world_cash_minor"]==treatment_raw["opening_world_cash_minor"]
    assert baseline_raw["opening_materials"]==treatment_raw["opening_materials"]
    assert baseline_raw["opening_public_provisions"]==treatment_raw["opening_public_provisions"]
    assert (tmp_path/"paired"/"price-comparison.json").is_file()
    assert result["differences"]["paid_orders"]==(
        result["treatment"]["paid_orders"]-result["baseline"]["paid_orders"])
    # This experiment must never presume a higher price improves wellbeing.
    assert "sustainable" not in result["protocol"].lower()


@pytest.mark.parametrize("price",[0,126,True,1.1])
def test_invalid_scenario_prices_rejected_before_output(tmp_path,price):
    path=tmp_path/"bad"
    with pytest.raises(ValueError,match="retail price"):
        renewable_trial(output=path,adaptive=True,adaptive_initial_price_minor=price)
    assert not path.exists()


def test_nonadaptive_price_intervention_and_identical_pair_rejected(tmp_path):
    with pytest.raises(ValueError,match="adaptive"):
        renewable_trial(output=tmp_path/"n",adaptive_initial_price_minor=100)
    with pytest.raises(ValueError,match="differ"):
        compare_local_prices(output=tmp_path/"same",
            baseline_price_minor=95,treatment_price_minor=95)
    assert not (tmp_path/"same").exists()


def test_price_uses_public_ceiling_and_never_sees_private_wallet():
    from datetime import datetime,timezone
    from app.domain.enterprise import EnterpriseRequest
    from app.simulation.local_adaptive_economy import AdaptiveEnterpriseProvider

    request=EnterpriseRequest(organization_id="firm",manager_character_id="manager",
        location_id="town",simulation_time=datetime(2026,1,1,tzinfo=timezone.utc),
        currency="RUB",treasury_balance_minor=500,organization_status="active",
        resources=[{"stack_id":"stock","resource_type":"flour",
            "available_quantity":2,"quantity":2}],
        local_offers=[],active_orders=[],facility_ids=["workshop"],
        local_demand=[{"resource_type":"flour","max_unit_price_minor":110,
            "desired_units_per_day":1}],owned_active_offers=[])
    decision=AdaptiveEnterpriseProvider("flour",initial_price_minor=120).decide(request)
    assert decision.action=="list" and decision.unit_price_minor==110
    assert "wallet_minor" not in request.model_dump_json()

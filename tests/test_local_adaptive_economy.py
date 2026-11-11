"""No omniscient economy: scarce resources, reactive firms, actual 90-day traces."""
import json
import pytest
from app.domain.enterprise import EnterpriseRequest, EnterpriseDecision
from app.simulation.local_adaptive_economy import (
    AdaptiveEnterpriseProvider, LocalSourceView, choose_local_harvest)
from app.experiments.renewable_economy import renewable_trial


def test_local_harvest_bounded_and_never_remote():
    view=LocalSourceView("s","north","grain",2)
    assert choose_local_harvest(view,"north",0)==2
    assert choose_local_harvest(view,"north",1)==1
    assert choose_local_harvest(view,"north",2)==0
    assert choose_local_harvest(view,"south",0)==0


def test_manager_uses_only_own_stock_and_published_demand():
    from datetime import datetime,timezone
    req=EnterpriseRequest(organization_id="org",manager_character_id="m",
        location_id="north",simulation_time=datetime.now(timezone.utc),
        currency="RUB",treasury_balance_minor=50,organization_status="active",
        resources=[{"stack_id":"a","resource_type":"flour","quantity":4,
            "available_quantity":2,"reserved_quantity":2,"unit":"units"}],
        local_offers=[],active_orders=[],facility_ids=["f"],
        local_demand=[{"resource_type":"flour","max_unit_price_minor":125,
                       "desired_units_per_day":1}],owned_active_offers=[])
    provider=AdaptiveEnterpriseProvider("flour")
    proposal=provider.decide(req)
    assert (proposal.action,proposal.quantity,proposal.unit_price_minor)==("list",2,110)
    assert "wallet" not in req.model_dump_json()
    owned=req.model_copy(update={"resources":[],"owned_active_offers":[
        {"offer_id":"own","stack_id":"a","resource_type":"flour",
         "remaining_quantity":1,"unit_price_minor":95}]})
    assert provider.decide(owned).action=="reprice"
    assert provider.decide(req.model_copy(update={"local_demand":[]})).action=="no_action"


@pytest.mark.parametrize("regrowth",[0,1,2])
def test_90_day_stress_no_minted_cash_or_materials(tmp_path,regrowth):
    result=renewable_trial(output=tmp_path/f"stress-{regrowth}",seed=77,days=90,
                           adaptive=True,regeneration_per_day=regrowth)
    assert len(result["daily"])==90
    assert result["money_conserved"]
    assert result["funding_during_run_minor"]==0
    assert all(s["closing_quantity"]<=s["capacity"] for s in result["sources"])
    assert all(s["days_advanced"]==90 for s in result["sources"])
    assert all(b["reconciles"] for b in result["enterprise_cash_bridges"])
    assert sum(x["work_completed"] for x in result["daily"])>0
    assert sum(x["paid_orders"] for x in result["daily"])>0
    if regrowth==0:
        assert sum(x["skipped_extraction"] for x in result["daily"])>0
        assert sum(x["work_completed"] for x in result["daily"])<270
    assert json.loads((tmp_path/f"stress-{regrowth}"/"renewable-report.json").read_text())==result

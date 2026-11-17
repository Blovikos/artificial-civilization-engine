"""Expose and test real extraction while the manager is still physically capable."""
import pytest

from app.experiments.early_local_harvest_study import compare_early_harvest
from app.experiments.renewable_economy import renewable_trial
from app.simulation.individual_economic_agency import (
    HarvestOpportunity, NeedsAwareHarvestProvider,
)


def _run(tmp_path,name,target,days=3):
    return renewable_trial(
        output=tmp_path/name,seed=77,days=days,adaptive=True,
        regeneration_per_day=1,initial_fatigue=False,
        individual_households=True,individual_work_and_harvest=True,
        individual_recovery=True,sequential_care=True,
        paid_morning_care=True,paid_food_world_time=True,
        finite_community_food=True,community_meals_per_location=0,
        coordinated_labor_market=True,firm_cash_discipline=True,
        harvest_reserve_batches=target,harvest_feasibility_audit=True,
        afternoon_purchase_order="workers-first",
        afternoon_purchase_role_audit=True,
    )


def test_opt_in_early_local_reserve_generates_authorized_finite_harvest(tmp_path):
    reactive=_run(tmp_path,"reactive",1)
    proactive=_run(tmp_path,"proactive",12)
    assert reactive["opening_materials"]==proactive["opening_materials"]
    assert sum(d["harvested"] for d in reactive["daily"])==0
    first=proactive["daily"][0]
    assert first["harvested"]>0
    assert first["harvest_feasibility"]["positive_proposals"]>0
    assert first["harvest_feasibility"]["proposed_units"]==first["harvested"]
    assert first["harvest_feasibility"]["observed_opportunities"]==3
    assert sum(d["harvested"] for d in proactive["daily"])==sum(
        s["harvested_quantity"] for s in proactive["sources"]
    )
    assert proactive["harvest_target_per_local_source_units"]==24
    for report in (reactive,proactive):
        assert report["money_conserved"]
        assert all(x["reconciles"] for x in report["enterprise_cash_bridges"])
        assert sum(report["opening_public_provisions"].values())==0
        assert all(d["afternoon_paid_purchase_roles"]["total"]==d["paid_orders"]
                   for d in report["daily"])


def test_planned_buffer_does_not_overrule_starving_or_tired_manager():
    base=dict(actor_id="manager",source_id="local-deposit",
              location_id="town",facility_id="mill",organization_id="org",
              resource_type="grain",available_quantity=2,
              own_local_quantity=20,desired_local_quantity=24,
              initiative=0.75,energy=0.8,hunger=0.3)
    provider=NeedsAwareHarvestProvider()
    assert provider.decide(HarvestOpportunity(**base)).quantity==2
    for patch in ({"hunger":1.0},{"energy":0.1},{"initiative":0.05},
                  {"available_quantity":0}):
        assert provider.decide(HarvestOpportunity(**{**base,**patch})).quantity==0


def test_invalid_reserve_rejected_before_world_is_created(tmp_path):
    for value in (-1,0,13,True,2.5):
        out=tmp_path/str(value)
        with pytest.raises(ValueError,match="Finite recipe buffer"):
            renewable_trial(output=out,days=3,harvest_reserve_batches=value)
        assert not out.exists()
    with pytest.raises(ValueError):
        compare_early_harvest(output=tmp_path/"bad",seeds=(77,77))
    assert not (tmp_path/"bad").exists()

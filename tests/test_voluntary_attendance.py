"""Voluntary livelihood choices, knowledge boundaries, and integrated outcomes."""
import json

from app.experiments.work_attendance import AttendanceRequest, LivelihoodAttendancePolicy
from app.experiments.civilization import ExperimentConfig, run
from app.domain.enterprise import EnterpriseRequest, EnterpriseOffer
from app.simulation.enterprise_intentions import summarize_local_opportunities
from datetime import datetime, timezone


def request(**changes):
    data=dict(actor_id="worker",actor_location_id="north",
              workplace_location_id="center",known_location_ids=("north","center"),
              known_exits={"north":["center"]},
              energy=0.9,hunger=0.1,health=1.0,initiative=0.8,
              is_manager=False,disposable_cash_minor=0,
              hourly_wage_minor=3600,weekday=0,schedule_weekdays=(0,1,2,3,4))
    data.update(changes)
    return AttendanceRequest(**data)


def test_commute_is_voluntary_and_uses_only_personally_learned_route():
    policy=LivelihoodAttendancePolicy()
    assert policy.decide(request()).next_step=="center"
    assert policy.decide(request(known_exits={})).reason=="No personally known route to workplace."
    assert policy.decide(request(energy=0.1)).action=="stay"
    assert policy.decide(request(hunger=0.9)).action=="stay"
    assert policy.decide(request(weekday=6)).action=="stay"
    assert policy.decide(request(initiative=0.05)).action=="stay"
    assert policy.decide(request(disposable_cash_minor=50000,initiative=0.3)).action=="stay"
    assert policy.decide(request(disposable_cash_minor=50000,initiative=0.95)).action=="move"


def test_public_opportunity_summary_has_no_unobserved_inventory_or_actors():
    offer=EnterpriseOffer(world_id="w",seller_organization_id="seller",stack_id="remote-owned",
        location_id="north",resource_type="grain",name="Grain",unit="units",
        quantity=5,remaining_quantity=5,unit_price_minor=25,currency="RUB")
    req=EnterpriseRequest(
        organization_id="buyer",manager_character_id="manager",location_id="north",
        simulation_time=datetime(2035,1,1,tzinfo=timezone.utc),currency="RUB",
        treasury_balance_minor=60,organization_status="active",
        resources=[{"stack_id":"owned","resource_type":"ore","unit":"units","quantity":9}],
        local_offers=[offer],active_orders=[],facility_ids=["facility"])
    summary=summarize_local_opportunities(req)
    listing=next(x for x in summary["possible_actions"] if x["action"]=="list")
    purchase=next(x for x in summary["possible_actions"] if x["action"]=="buy")
    assert listing["stack_id"]=="owned"
    assert purchase["offer_id"]==offer.offer_id
    assert purchase["maximum_affordable_quantity"]==2
    assert "secret" not in json.dumps(summary).lower()
    assert summarize_local_opportunities(req.model_copy(update={"facility_ids":[]}))["possible_actions"]==[]


def test_voluntary_attendance_has_causal_long_run_metrics(tmp_path):
    cfg=ExperimentConfig(seed=77,residents=12,enterprises=3,days=7,
                         ticks_per_day=12,integrated_economy=True)
    summary=run(cfg,tmp_path/"livelihood.sqlite3",tmp_path/"report")
    assert 7 <= summary["actual_virtual_days"] <= 8
    assert summary["restart_performed"]
    attendance=summary["attendance_outcomes"]
    assert attendance["commutes_attempted"]==attendance["commutes_accepted"]+attendance["commutes_rejected"]
    assert attendance["commutes_attempted"]+attendance["voluntary_stays"]>0
    assert summary["final"]["completed_production_orders"]>=1
    assert summary["final"]["total_account_balance_minor"]==summary["initial"]["total_account_balance_minor"]
    assert summary["final"]["stock_and_transit_units"]==(
        summary["initial"]["stock_and_transit_units"]+
        summary["final"]["production_delta_units"])


def test_integrated_basic_needs_consume_real_finite_world_objects(tmp_path):
    cfg=ExperimentConfig(seed=77,residents=12,enterprises=3,days=7,
                         ticks_per_day=12,integrated_economy=True)
    summary=run(cfg,tmp_path/"needs.sqlite3",tmp_path/"needs-report")
    opening=summary["initial"]["public_provisions_remaining"]
    final=json.loads(summary["final"]["public_provisions_remaining"])
    assert len(opening)==6
    assert all(0<=final[k]<=q for k,q in opening.items())
    consumed=summary["basic_needs_outcomes"]["food_consumed"]+summary["basic_needs_outcomes"]["water_consumed"]
    assert consumed>0
    assert sum(opening.values())-sum(final.values())>=consumed
    assert 7<=summary["actual_virtual_days"]<=8
    assert summary["final"]["total_account_balance_minor"]==summary["initial"]["total_account_balance_minor"]

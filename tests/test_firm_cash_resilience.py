"""Real cash closes and private adaptive enterprise pricing stay ledger-backed."""
from datetime import datetime, timezone
import json

import pytest

from app.domain.enterprise import EnterpriseRequest
from app.experiments.renewable_economy import renewable_trial
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.firm_cash_resilience import (
    FirmCashClose, FirmCashHistory, OwnCashAdaptiveProvider,
)


def _world(tmp_path, days=3):
    directory=tmp_path/"cash"
    report=renewable_trial(output=directory,seed=77,days=days,adaptive=True,
        firm_cash_discipline=True, regeneration_per_day=1,
        individual_work_and_harvest=True,individual_households=True,
        individual_recovery=True,sequential_care=True,paid_morning_care=True,
        paid_food_world_time=True,finite_community_food=True,
        community_meals_per_location=0)
    return report,SQLiteStore(directory/"renewable.sqlite3")


def test_real_cash_pressure_reports_are_idempotent_and_cash_conserving(tmp_path):
    report,store=_world(tmp_path)
    assert report["firm_cash_discipline"]
    assert report["money_conserved"]
    assert report["funding_during_run_minor"]==0
    assert len(report["firm_cash_history"])==3
    assert all(b["reconciles"] for b in report["enterprise_cash_bridges"])
    by_org={}
    for record in report["firm_cash_history"]:
        assert len(record["firms"])==3
        for firm in record["firms"]:
            assert firm["cash_reconciles"] is True
            assert firm["treasury_minor"]>=0
            assert firm["sales_minor"]>=0
            assert firm["payroll_minor"]>=0
            assert firm["operating_net_minor"]==(
                firm["sales_minor"]-firm["payroll_minor"]
                +firm["other_operating_net_minor"])
            assert firm["total_net_minor"]==(
                firm["operating_net_minor"]+firm["financing_net_minor"]
                +firm["unclassified_net_minor"])
            history=by_org.setdefault(firm["organization_id"],[])
            if history:
                assert firm["changes_since_previous_minor"]==(
                    firm["total_net_minor"]-history[-1]["total_net_minor"])
                assert firm["sales_minor"]>=history[-1]["sales_minor"]
                assert firm["payroll_minor"]>=history[-1]["payroll_minor"]
            history.append(firm)
    assert len(by_org)==3
    history_engine=FirmCashHistory(store)
    for org,closes in by_org.items():
        assert history_engine.close(closes[0]["world_id"],org,2).model_dump(mode="json")==closes[-1]
        assert history_engine.close(closes[0]["world_id"],org,0).model_dump(mode="json")==closes[0]
        assert history_engine.prior(closes[0]["world_id"],org,2).day==1
        assert closes[-1]["treasury_minor"]==next(
            row["treasury_balance_minor"] for row in report["enterprise_cash_bridges"]
            if row["organization_id"]==org)
    saved=json.loads((tmp_path/"cash"/"renewable-report.json").read_text(encoding="utf-8"))
    assert saved["firm_cash_history"]==report["firm_cash_history"]


def test_own_stressed_cash_without_recent_sales_reduces_only_own_quote(tmp_path):
    report,store=_world(tmp_path,days=2)
    first=report["firm_cash_history"][-1]["firms"][0]
    world_id,org=first["world_id"],first["organization_id"]
    history=FirmCashHistory(store)
    # A synthetic immutable prior close is sufficient for a narrow policy
    # unit check; no money is written or modified by this fixture.
    # The latest close carries forward cumulative real sales, rather than
    # fabricating a decrease to zero. No NEW sales means the totals match.
    previous=history.prior(world_id,org,100)
    staged=FirmCashClose(world_id=world_id,organization_id=org,day=100,
        treasury_minor=20,sales_minor=previous.sales_minor,payroll_minor=200,
        other_operating_net_minor=0,operating_net_minor=-200,
        financing_net_minor=220,unclassified_net_minor=0,total_net_minor=20,
        changes_since_previous_minor=20,cash_reconciles=True,cash_pressure=True)
    with store._connect() as c:
        c.execute("""INSERT INTO firm_cash_daily_closes VALUES(?,?,?,?)""",
                  (world_id,org,100,staged.model_dump_json()))
    request=EnterpriseRequest(organization_id=org,manager_character_id="actor",
        location_id="local",simulation_time=datetime(2026,1,1,tzinfo=timezone.utc),
        currency="RUB",treasury_balance_minor=20,organization_status="active",
        resources=[{"stack_id":"owned-stock","resource_type":"flour",
                    "quantity":3,"available_quantity":3,"unit":"units"}],
        local_offers=[],active_orders=[],facility_ids=["owned-facility"],
        local_demand=[{"resource_type":"flour","max_unit_price_minor":125,
                       "desired_units_per_day":3}])
    provider=OwnCashAdaptiveProvider(history,world_id,"flour",95)
    action=provider.decide(request)
    assert action.action=="list"
    assert action.unit_price_minor==90
    assert action.stack_id=="owned-stock"
    assert not action.action=="buy"
    # A preexisting firm's offer must be repriced too, even if the legacy
    # liquidity policy would leave its old 110-minor quote unchanged.
    active=request.model_copy(update={"owned_active_offers":[{
        "offer_id":"our-offer","resource_type":"flour",
        "remaining_quantity":2,"unit_price_minor":110}]})
    reprice=provider.decide(active)
    assert reprice.action=="reprice"
    assert reprice.offer_id=="our-offer"
    assert reprice.unit_price_minor==90
    with pytest.raises(ValueError,match="world"):
        OwnCashAdaptiveProvider(history,"other-world","flour",95).decide(request)
    # The observer-only policy must never alter any ledger account.
    assert FirmCashHistory(store).close(world_id,org,1).cash_reconciles


def test_cash_discipline_requires_builtin_adaptive_provider(tmp_path):
    for opts in (
        {"firm_cash_discipline":True},
        {"adaptive":True,"firm_cash_discipline":True,
         "enterprise_provider":object()},
    ):
        path=tmp_path/("case"+str(len(opts)))
        with pytest.raises(ValueError,match="Firm cash discipline"):
            renewable_trial(output=path,days=2,**opts)
        assert not path.exists()


def test_cash_history_rejects_foreign_world(tmp_path):
    report,store=_world(tmp_path,days=2)
    org=report["firm_cash_history"][0]["firms"][0]["organization_id"]
    with pytest.raises(ValueError,match="cross worlds"):
        FirmCashHistory(store).close("other-world",org,3)

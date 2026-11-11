"""Demand from paid labor, public limited information, conservation and cash flow."""
import json
import pytest

from app.domain.enterprise import EnterpriseDecision
from app.experiments.fortnight_market import fortnight, _material_inventory
from app.experiments.civilization import ExperimentConfig, initialize, audit
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.economy import EconomicEngine
from app.simulation.enterprise import EnterpriseEngine
from app.simulation.household_market import HouseholdDemandMarket


class Seller:
    def __init__(self,model):
        self.model=model
        self.calls=0
        self.successful_responses=0
        self.total_tokens=0
        self.views=[]

    def decide(self,request):
        self.calls+=1
        self.successful_responses+=1
        self.total_tokens+=12
        self.views.append(request.local_demand)
        wanted={d["resource_type"] for d in request.local_demand}
        for r in sorted(request.resources,key=lambda x:x["stack_id"]):
            if r["resource_type"] in wanted and r.get("available_quantity",0)>0:
                return EnterpriseDecision(action="list",stack_id=r["stack_id"],
                                          quantity=1,unit_price_minor=85)
        return EnterpriseDecision(action="no_action")


def test_two_week_trial_has_real_wages_sales_and_material_provenance(tmp_path):
    providers={}
    def factory(model):
        providers[model]=Seller(model)
        return providers[model]
    out=fortnight(output=tmp_path/"fortnight",days=14,models=("fake/a","fake/b"),
                  provider_factory=factory)
    for model in ("fake/a","fake/b"):
        result=out["by_model"][model]
        assert result["attempted_calls"]==28
        assert result["validated_responses"]==28
        assert result["counters"]["labor_orders_completed"]>0
        assert result["counters"]["retail_orders"]>0
        assert result["counters"]["retail_revenue_minor"]>0
        assert result["realized_retail_purchases"]==result["counters"]["retail_orders"]
        assert result["total_account_balance_unchanged"]
        bridge=result["audited_cash_bridge"]
        assert bridge["operating_cash_contribution_minor"]==(
            bridge["sales_minor"]-bridge["payroll_minor"]
            -bridge["procurement_minor"]-bridge["operating_cost_minor"])
        assert bridge["organizational_treasury_delta_minor"]==(
            result["closing_capital_organizations_minor"]
            -result["opening_capital_organizations_minor"])
        assert bridge["other_cash_movement_minor"]==0
        assert not bridge["net_profit_determinable"]
        assert not bridge["opening_stock_cost_basis_available"]
        assert result["counters"]["owned_flour_consumed"]>0
        assert result["physically_consumed_by_type"]["flour:units"]==result["counters"]["owned_flour_consumed"]
        assert sum(x["sales_minor"] for x in result["shop_cash_flows"])>0
        assert sum(x["payroll_minor"] for x in result["shop_cash_flows"])>0
        for k,opening in result["opening_materials"].items():
            assert result["closing_materials"].get(k,0)==(opening+result["production_delta_by_type"].get(k,0)-result["physically_consumed_by_type"].get(k,0))
        assert all(day["day"]==idx+1 for idx,day in enumerate(result["daily"]))
        assert providers[model].views[0]==[
            {"resource_type":"flour","max_unit_price_minor":125,"desired_units_per_day":1}]
    assert out["by_model"]["fake/a"]["counters"]==out["by_model"]["fake/b"]["counters"]
    assert not (tmp_path/"fortnight"/"nonexistent.db").exists()
    text=(tmp_path/"fortnight"/"fortnight-report.json").read_text()
    assert "resident-003" not in text
    assert "buyer_character_id" not in text


def test_no_household_purchases_without_local_public_offer(tmp_path):
    store=SQLiteStore(tmp_path/"world.sqlite3")
    store.initialize()
    world,people,orgs,_=initialize(
        ExperimentConfig(seed=77,residents=12,enterprises=3,days=1),store)
    economy=EconomicEngine(store)
    wallet=economy.create_wallet(world.world_id,people[6].character_id,"RUB")
    households=HouseholdDemandMarket(store)
    households.post_notice(world_id=world.world_id,buyer_id=people[6].character_id,
        location_id="north",resource_type="flour",max_price_minor=200)
    market=EnterpriseEngine(store)
    class Inspect:
        def __init__(self): self.request=None
        def decide(self,req):
            self.request=req
            return EnterpriseDecision(action="no_action")
    observer=Inspect()
    market.decide(orgs[0].organization_id,people[0].character_id,"north",
                  world.simulation_time,observer,"local-demand-check")
    assert observer.request.local_demand==[
        {"resource_type":"flour","max_unit_price_minor":200,"desired_units_per_day":1}]
    assert "buyer_character_id" not in json.dumps(observer.request.local_demand)
    assert households.fill_day(world.world_id,0,world.simulation_time).unfulfilled==1
    assert audit(store,world.world_id)["enterprise_purchases"]==0
    with pytest.raises(ValueError,match="personally reside"):
        households.post_notice(world_id=world.world_id,buyer_id=people[6].character_id,
            location_id="south",resource_type="flour",max_price_minor=200)


def test_trial_reuse_is_refused(tmp_path):
    with pytest.raises(ValueError,match="between two and 28"):
        fortnight(output=tmp_path/"invalid",days=1)
    fortnight(output=tmp_path/"market",days=2,models=("mock/a","mock/b"),
              provider_factory=Seller)
    with pytest.raises(FileExistsError,match="overwrite"):
        fortnight(output=tmp_path/"market",days=2,models=("mock/a","mock/b"),
                  provider_factory=Seller)

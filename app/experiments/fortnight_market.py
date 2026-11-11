"""Two-week wage-funded local demand trial for replaceable ACE firm policies.

A frozen initial SQLite world is cloned per model; after day zero the worlds
are deliberately allowed to diverge through causal firm actions and household
purchases. Workers really perform paid, authorized production. Households
publish non-private local demand and use only wages they genuinely earn.
No model gets access to hidden buyer accounts, remote offers or raw cognition.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from datetime import timedelta
from pathlib import Path
from typing import Callable

from app.domain.inventory import ResourceStack
from app.domain.organization import OrganizationResourceStack
from app.experiments.civilization import ExperimentConfig, audit, initialize
from app.experiments.economic_activity import seed_workplaces, work_opportunities
from app.experiments.paired_enterprise_models import MODELS, _clone_db, _Capture
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.enterprise import EnterpriseEngine
from app.simulation.household_market import HouseholdDemandMarket
from app.simulation.openrouter_provider import ModelBudgetExceeded, ModelProviderFailure, RouterAIEnterpriseProvider


def _material_inventory(store, world_id) -> dict[str,int]:
    """Count personal and company stocks: retail sale is NOT destruction."""
    totals={}
    with store._connect() as c:
        for row in c.execute("SELECT stack_json FROM organization_resources WHERE world_id=?",
                             (world_id,)):
            s=OrganizationResourceStack.model_validate_json(row["stack_json"])
            key=f"{s.resource_type}:{s.unit}"
            totals[key]=totals.get(key,0)+s.quantity
        for row in c.execute("SELECT stack_json FROM resource_stacks WHERE world_id=?",
                             (world_id,)):
            s=ResourceStack.model_validate_json(row["stack_json"])
            key=f"{s.resource_type}:{s.unit}"
            totals[key]=totals.get(key,0)+s.quantity
    return totals


def _prepare(root: Path,seed:int):
    base=root/"opening.sqlite3"
    store=SQLiteStore(base)
    store.initialize()
    world,people,orgs,_=initialize(
        ExperimentConfig(seed=seed,residents=12,enterprises=3,
                         days=14,ticks_per_day=12),store)
    workplaces=seed_workplaces(store,world,people,orgs)
    households=HouseholdDemandMarket(store)
    # Paid workers are *also* the local buyers. Their wages are the sole
    # funding for these households: no artificial customer wallet grants.
    households.post_notice(world_id=world.world_id,buyer_id=workplaces[0].worker_id,
        location_id="north",resource_type="flour",max_price_minor=125)
    households.post_notice(world_id=world.world_id,buyer_id=workplaces[1].worker_id,
        location_id="center",resource_type="ingot",max_price_minor=140)
    return base, world.world_id, [(workplaces[0].organization_id,workplaces[0].manager_id,"north"),
                                  (workplaces[1].organization_id,workplaces[1].manager_id,"center")],workplaces


def fortnight(*,output:Path,seed:int=77,days:int=14,
              models:tuple[str,str]=MODELS,
              provider_factory:Callable|None=None)->dict:
    if not (2<=days<=28 and type(days) is int):
        raise ValueError("Experiment requires between two and 28 daily steps.")
    if (len(models)!=2 or models[0]==models[1]
            or any(not isinstance(m,str) or "/" not in m or len(m)>160 for m in models)):
        raise ValueError("Exactly two distinct provider models are required.")
    if output.exists():
        raise FileExistsError("Refusing to overwrite previous trial.")
    output.mkdir(parents=True)
    base,world_id,shops,jobs=_prepare(output,seed)
    base_hash=hashlib.sha256(base.read_bytes()).hexdigest()
    if provider_factory is None:
        def provider_factory(model):
            return RouterAIEnterpriseProvider(model=model,max_calls=days*len(shops),
                max_total_tokens=70000,max_output_tokens=1024,
                max_format_retries=0,enable_reasoning=False,preserve_reasoning=False)
    outcomes={}
    for index,model in enumerate(models):
        target=output/f"model-{index}.sqlite3"
        _clone_db(base,target)
        store=SQLiteStore(target)
        market=EnterpriseEngine(store)
        households=HouseholdDemandMarket(store)
        world=store.load_world(world_id)
        people=[store.load_character(f"resident-{i:03d}") for i in range(12)]
        if world is None or any(p is None for p in people):
            raise AssertionError("Cloned world lost persistent inhabitants.")
        opened=audit(store,world_id)
        initial_materials=_material_inventory(store,world_id)
        start=world.simulation_time
        provider=provider_factory(model)
        stats=Counter()
        daily=[]
        for day in range(days):
            scheduled=start+timedelta(days=day)
            if world.simulation_time<scheduled:
                world.simulation_time=scheduled
                store.save_world(world)
            # Advance the buyer's own physiological hunger by elapsed virtual
            # day. The checkpoint is idempotent after SQLite process restart.
            stats["buyer_daily_need_updates"]+=households.advance_buyer_needs(
                world_id,day,world.simulation_time)
            people=[store.load_character(f"resident-{i:03d}") for i in range(12)]
            labor=work_opportunities(store,world,people,jobs,day=day)
            stats.update({f"labor_{k}":v for k,v in labor.items()})
            decisions=[]
            for org_id,actor,location in shops:
                probe=_Capture(provider)
                prior_calls=int(getattr(provider,"calls",0))
                try:
                    result=market.decide(org_id,actor,location,world.simulation_time,
                        probe,f"fortnight:{day}:{org_id}")
                    outcome="no_action" if result is None else "executed"
                    error=None
                except ModelProviderFailure as exc:
                    outcome="provider_failure"
                    error=exc.code
                except ModelBudgetExceeded:
                    outcome="provider_failure"
                    error="budget_exhausted"
                except ValueError as exc:
                    outcome="domain_rejected"
                    from app.simulation.enterprise import EnterpriseError
                    error=exc.code if isinstance(exc,EnterpriseError) else "domain_rejection"
                stats[f"decision_{outcome}"]+=1
                if probe.action:
                    stats[f"action_{probe.action}"]+=1
                if error:
                    stats[f"failure_{error}"]+=1
                decisions.append({
                    "shop":"north_flour" if location=="north" else "center_ingot",
                    "status":outcome,"action":probe.action,"error_code":error,
                    "attempted_calls":int(getattr(provider,"calls",0))-prior_calls})
            bought=households.fill_day(world_id,day,world.simulation_time)
            # Only actual purchased, personally owned flour can nourish a
            # worker; money and inventory must have changed first.
            eaten=sum(households.consume_owned_flour(world_id,job.worker_id,
                          day,world.simulation_time) for job in jobs)
            stats.update({"retail_orders":bought.fulfilled,
                          "owned_flour_consumed":eaten,
                          "retail_units":bought.units,
                          "retail_revenue_minor":bought.spent_minor,
                          "personally_owned_flour_eaten":eaten,
                          "retail_unfulfilled":bought.unfulfilled})
            snap=audit(store,world_id)
            if snap["total_account_balance_minor"]!=opened["total_account_balance_minor"]:
                raise AssertionError("Money cannot be created by market exchange.")
            real_stocks=_material_inventory(store,world_id)
            consumed_materials=households.consumed_by_type(world_id)
            all_types=set(initial_materials)|set(real_stocks)|set(snap["production_delta_by_type"])|set(consumed_materials)
            for material in all_types:
                expected=(initial_materials.get(material,0)
                          +snap["production_delta_by_type"].get(material,0)
                          -consumed_materials.get(material,0))
                if real_stocks.get(material,0)!=expected:
                    raise AssertionError(f"Commodity identity violated for {material}.")
            flows=[]
            for org_id,actor,location in shops:
                flow=market.cash_flow(org_id)
                flows.append({
                    "shop":"north_flour" if location=="north" else "center_ingot",
                    "sales_minor":flow.sales_minor,"payroll_minor":flow.payroll_minor,
                    "procurement_minor":flow.procurement_minor,
                    "treasury_minor":flow.treasury_balance_minor,
                    "operating_cash_contribution_minor":flow.sales_minor-flow.payroll_minor-
                        flow.procurement_minor-flow.operating_cost_minor})
            daily.append({"day":day+1,"labor_completed":labor["orders_completed"],
                          "retail_fulfilled":bought.fulfilled,
                          "retail_unfulfilled":bought.unfulfilled,
                          "retail_revenue_minor":bought.spent_minor,
                          "decisions":decisions,"shop_cash_flows":flows})
        after=audit(store,world_id)
        # Reconcile *all* companies, including the non-LLM control firm.
        # Money is known; cost basis of endowed raw material is NOT.
        with store._connect() as c:
            all_firms=[r["organization_id"] for r in c.execute(
                "SELECT organization_id FROM organizations WHERE world_id=? ORDER BY organization_id",
                (world_id,))]
        flows_all=[market.cash_flow(fid) for fid in all_firms]
        operating_bridge={
            "sales_minor":sum(v.sales_minor for v in flows_all),
            "payroll_minor":sum(v.payroll_minor for v in flows_all),
            "procurement_minor":sum(v.procurement_minor for v in flows_all),
            "operating_cost_minor":sum(v.operating_cost_minor for v in flows_all),
        }
        operating_bridge["operating_cash_contribution_minor"]=(
            operating_bridge["sales_minor"]-operating_bridge["payroll_minor"]
            -operating_bridge["procurement_minor"]-operating_bridge["operating_cost_minor"]
        )
        operating_bridge["organizational_treasury_delta_minor"]=(
            after["cash_in_organizations_minor"]-opened["cash_in_organizations_minor"])
        operating_bridge["other_cash_movement_minor"]=(
            operating_bridge["organizational_treasury_delta_minor"]
            -operating_bridge["operating_cash_contribution_minor"])
        operating_bridge["net_profit_determinable"]=False
        operating_bridge["opening_stock_cost_basis_available"]=False
        outcomes[model]={
            "days":days,"attempted_calls":int(getattr(provider,"calls",0)),
            "reported_tokens":int(getattr(provider,"total_tokens",0)),
            "validated_responses":int(getattr(provider,"successful_responses",0)),
            "counters":dict(stats),"daily":daily,
            "opening_capital_organizations_minor":opened["cash_in_organizations_minor"],
            "closing_capital_organizations_minor":after["cash_in_organizations_minor"],
            "realized_retail_purchases":after["enterprise_purchases"],
            "total_account_balance_unchanged":after["total_account_balance_minor"]==
                opened["total_account_balance_minor"],
            "opening_materials":initial_materials,
            "closing_materials":_material_inventory(store,world_id),
            "production_delta_by_type":after["production_delta_by_type"],
            "physically_consumed_by_type":households.consumed_by_type(world_id),
            "shop_cash_flows":daily[-1]["shop_cash_flows"],
            "audited_cash_bridge":operating_bridge,
        }
    report={"protocol":"ACE 14-day wage-funded endogenous-retail-demand comparison v1",
            "seed":seed,"days":days,"models":list(models),
            "initial_world_snapshot_sha256":base_hash,
            "by_model":outcomes,
            "limitations":["Buyer demand is scripted and published locally, not emergent cognition.",
                "Owned flour is physiologically consumed through idempotent transactional personal inventory reduction; ingots remain durable stock.",
                "Initial raw stock is an endowment without cost basis: cash contribution is NOT net profit.",
                "Post-initial observations can diverge because model choices causally change the world.",
                "One seed and two shops; cannot rank general economic intelligence."]}
    (output/"fortnight-report.json").write_text(
        json.dumps(report,sort_keys=True,indent=2,ensure_ascii=False),
        encoding="utf-8")
    return report


def main():
    ap=argparse.ArgumentParser(description="Two-week wage-funded ACE market experiment")
    ap.add_argument("--output",type=Path,required=True)
    ap.add_argument("--days",type=int,default=14)
    ap.add_argument("--seed",type=int,default=77)
    ap.add_argument("--model-a",default=MODELS[0])
    ap.add_argument("--model-b",default=MODELS[1])
    args=ap.parse_args()
    r=fortnight(output=args.output,days=args.days,seed=args.seed,
                models=(args.model_a,args.model_b))
    print(json.dumps({key:{k:v for k,v in value.items() if k!="daily"}
        for key,value in r["by_model"].items()},indent=2))


if __name__=="__main__":
    main()

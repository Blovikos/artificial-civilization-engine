"""Headless ACE world experiment. No API requests unless --provider openrouter.

Example:
    python -m app.experiments.civilization --days 90 --residents 40 --enterprises 8
    python -m app.experiments.civilization --days 2 --provider openrouter --llm-max-calls 2
"""
import argparse
import csv
import hashlib
import json
import platform
import random
import sqlite3
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

from app.domain.models import BodyState, CharacterState, Location, WorldState, WorldObject
from app.domain.economy import EconomicAccountType
from app.domain.organization import OrganizationResourceStack
from app.domain.freight import FreightAgreement, FreightStatus
from app.domain.supply_chain import OrganizationShipment, ShipmentStatus
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.engine import SimulationEngine
from app.simulation.world_scheduler import WorldSimulationScheduler
from app.simulation.economy import EconomicEngine
from app.simulation.organizations import OrganizationEngine
from app.simulation.enterprise import EnterpriseEngine
from app.simulation.enterprise_scheduler import AutonomousEnterpriseScheduler
from app.simulation.enterprise_strategy import RuleBasedEnterpriseProvider, StrategyPolicy
from app.simulation.finance import EnterpriseFinanceEngine
from app.simulation.freight import FreightEngine
from app.simulation.supply_chain import SupplyChainEngine
from app.domain.organization import OrganizationProductionOrder
from app.experiments.economic_activity import seed_workplaces, work_opportunities
from app.experiments.work_attendance import attend_workplaces
from app.experiments.personal_care import attend_basic_needs
from app.simulation.openrouter_provider import DEFAULT_MODEL


@dataclass(frozen=True)
class ExperimentConfig:
    seed: int = 42
    residents: int = 40
    enterprises: int = 8
    days: int = 90
    ticks_per_day: int = 12
    provider: str = "deterministic"
    llm_model: str = DEFAULT_MODEL
    llm_max_calls: int = 25
    llm_max_tokens: int = 100_000
    integrated_economy: bool = False
    all_grain_enterprises: bool = False  # Explicit counterfactual endowment.

    def __post_init__(self):
        if not 3 <= self.residents <= 200 or not 3 <= self.enterprises <= self.residents:
            raise ValueError("Require 3–200 residents and 3–resident_count enterprises.")
        if not 1 <= self.days <= 365 or not 1 <= self.ticks_per_day <= 96:
            raise ValueError("Days and ticks-per-day must be in the supported range.")
        if self.provider not in ("deterministic", "routerai", "openrouter"):
            raise ValueError("Unknown provider.")
        if not isinstance(self.llm_model, str) or not (3 <= len(self.llm_model) <= 160) or "/" not in self.llm_model or any(c.isspace() for c in self.llm_model):
            raise ValueError("Invalid RouterAI model ID.")
        if type(self.all_grain_enterprises) is not bool:
            raise ValueError("All-grain scenario flag must be boolean.")
        if self.integrated_economy and self.residents < 2*self.enterprises:
            raise ValueError("Integrated scenario requires at least two residents per enterprise.")
        if 86400 % self.ticks_per_day:
            raise ValueError("Ticks-per-day must divide 86400 evenly.")


def initialize(config: ExperimentConfig, store: SQLiteStore):
    """Seed explicit actors, property, inventory and money with provenance."""
    rng = random.Random(config.seed)
    locations = {
        "north": Location(location_id="north", name="North village",
                          properties={"exits": ["center"]}),
        "center": Location(location_id="center", name="Central market",
                           properties={"exits": ["north", "south"]}),
        "south": Location(location_id="south", name="South settlement",
                          properties={"exits": ["center"]}),
    }
    provisions={}
    if config.integrated_economy:
        # Explicit, finite public initial endowments, not automatically refilled.
        for town in locations:
            provisions[f"{town}-food"]=WorldObject(
                object_id=f"{town}-food",name=f"Public food at {town}",location_id=town,
                properties={"consumable_type":"food","quantity":config.residents*15,
                            "hunger_relief":0.55,"consumption_duration_seconds":1800})
            provisions[f"{town}-water"]=WorldObject(
                object_id=f"{town}-water",name=f"Public water at {town}",location_id=town,
                properties={"consumable_type":"water","quantity":config.residents*15,
                            "thirst_relief":0.55,"consumption_duration_seconds":900})
    world = WorldState(
        world_id=f"ace-experiment-{config.seed}", name="ACE integrated economy",
        simulation_time=datetime(2035, 1, 1, tzinfo=timezone.utc),
        tick_duration_seconds=86400 // config.ticks_per_day,
        locations=locations,objects=provisions,
        properties={"shipment_seconds_per_edge": 1800},
    )
    store.save_world(world)
    people = []
    for i in range(config.residents):
        town = ("north", "center", "south")[i % 3]
        person = CharacterState(
            character_id=f"resident-{i:03d}", world_id=world.world_id,
            name=f"Resident {i}", body=BodyState(location_id=town),
            traits={"initiative":rng.random()}, skills={"trade":rng.random()},
        )
        people.append(person)
        store.save_character(person)
    economy=EconomicEngine(store)
    orgs=OrganizationEngine(store)
    system=economy.create_system_account(world.world_id,"experiment-explicit-seed","RUB")
    organizations=[]
    policies={}
    for i in range(config.enterprises):
        founder=people[i]
        town=founder.body.location_id
        org=orgs.create_organization(world.world_id,founder.character_id,
            f"Enterprise {i}", "RUB", occurred_at=world.simulation_time)
        fac=orgs.register_facility(org.organization_id,founder.character_id,
            town,f"Site {i}","workshop",occurred_at=world.simulation_time)
        # Explicit audit events and balanced system funding; no silent capital.
        economy._transfer(world.world_id, system.account_id,org.treasury_account_id,
            2500,f"experiment-capital:{i}","experiment-funding",world.simulation_time)
        kind = "grain" if config.all_grain_enterprises or i % 2 == 0 else "ore"
        orgs.issue_resource(org.organization_id,founder.character_id,
            fac.facility_id,kind,kind.title(),20,"units",
            "Initial experiment resource endowment",world.simulation_time)
        organizations.append(org)
        policies[org.organization_id]=StrategyPolicy(
            target_resources={"grain":10,"ore":10,"flour":3,"ingot":3},
            sale_prices_minor={"grain":25,"ore":40,"flour":70,"ingot":90},
            reserve_minor=300, max_offer_quantity=5, max_purchase_quantity=3,
        )
    return world,people,organizations,policies


def audit(store: SQLiteStore, world_id: str) -> dict:
    """Independent, read-only SQL invariant audit after each virtual day."""
    with store._connect() as c:
        accounts=c.execute(
            "SELECT account_id,world_id,account_type,balance_minor,account_json FROM economic_accounts WHERE world_id=?",
            (world_id,),
        ).fetchall()
        account_ids={x["account_id"] for x in accounts}
        if any(x["balance_minor"]<0 for x in accounts if x["account_type"]!="system"):
            raise AssertionError("Negative non-system economic balance.")
        ledger=c.execute(
            """SELECT e.transaction_id,SUM(e.amount_minor) AS net,COUNT(*) AS n
            FROM economic_ledger_entries e WHERE e.world_id=?
            GROUP BY e.transaction_id""",(world_id,),
        ).fetchall()
        if any(x["net"]!=0 or x["n"]!=2 for x in ledger):
            raise AssertionError("Non-balanced or incomplete double-entry transaction.")
        transactions=c.execute("SELECT transaction_id FROM economic_transactions WHERE world_id=?",
                               (world_id,)).fetchall()
        if {x["transaction_id"] for x in transactions}!={x["transaction_id"] for x in ledger}:
            raise AssertionError("Missing transaction ledger entries.")
        stacks=c.execute(
            "SELECT quantity,stack_json FROM organization_resources WHERE world_id=?",
            (world_id,),
        ).fetchall()
        if any(x["quantity"]<0 for x in stacks):
            raise AssertionError("Negative resource inventory.")
        total_stock=sum(x["quantity"] for x in stacks)
        resource_by_type={}
        for row in stacks:
            stack=OrganizationResourceStack.model_validate_json(row["stack_json"])
            key=f"{stack.resource_type}:{stack.unit}"
            resource_by_type[key]=resource_by_type.get(key,0)+stack.quantity
        completed_orders=[
            OrganizationProductionOrder.model_validate_json(row["order_json"])
            for row in c.execute(
                "SELECT order_json FROM organization_production_orders WHERE world_id=? AND status='completed'",
                (world_id,),
            )
        ]
        production_delta_units=sum(
            order.recipe.output_quantity-sum(input.quantity for input in order.recipe.inputs)
            for order in completed_orders
        )
        production_delta_by_type={}
        for order in completed_orders:
            output=f"{order.recipe.output_resource_type}:{order.recipe.output_unit}"
            production_delta_by_type[output]=production_delta_by_type.get(output,0)+order.recipe.output_quantity
            for requirement in order.recipe.inputs:
                key=f"{requirement.resource_type}:{requirement.unit}"
                production_delta_by_type[key]=production_delta_by_type.get(key,0)-requirement.quantity
        if c.execute("SELECT 1 FROM sqlite_master WHERE name='organization_shipments'").fetchone():
            shipments=[OrganizationShipment.model_validate_json(x["shipment_json"])
                       for x in c.execute(
                           "SELECT shipment_json FROM organization_shipments WHERE world_id=?",(world_id,))]
            total_stock+=sum(s.quantity for s in shipments if s.status==ShipmentStatus.IN_TRANSIT)
            for shipment in shipments:
                if shipment.status==ShipmentStatus.IN_TRANSIT:
                    key=f"{shipment.resource_type}:{shipment.unit}"
                    resource_by_type[key]=resource_by_type.get(key,0)+shipment.quantity
        if c.execute("SELECT 1 FROM sqlite_master WHERE name='freight_agreements'").fetchone():
            freight=[FreightAgreement.model_validate_json(x["agreement_json"])
                     for x in c.execute(
                         "SELECT agreement_json FROM freight_agreements WHERE world_id=?",(world_id,))]
            total_stock+=sum(s.quantity for s in freight if s.status==FreightStatus.IN_TRANSIT)
            for shipment in freight:
                if shipment.status==FreightStatus.IN_TRANSIT:
                    key=f"{shipment.resource_type}:{shipment.unit}"
                    resource_by_type[key]=resource_by_type.get(key,0)+shipment.quantity
        persisted_world=SupplyChainEngine._world(c,world_id)
        provisions_remaining={
            object_id:int(obj.properties.get("quantity",0))
            for object_id,obj in persisted_world.objects.items()
            if obj.properties.get("consumable_type") in {"food","water"}
        }
        if any(q<0 for q in provisions_remaining.values()):
            raise AssertionError("Negative public food/water supply.")
        population=c.execute(
            "SELECT COUNT(*) AS n FROM character_snapshots WHERE world_id=?",(world_id,)
        ).fetchone()["n"]
        active_orgs=c.execute(
            "SELECT COUNT(*) AS n FROM organizations WHERE world_id=? AND status='active'",
            (world_id,),
        ).fetchone()["n"]
        return {
            "public_provisions_remaining":provisions_remaining,
            "accounts":len(accounts), "ledger_transactions":len(transactions),
            "total_account_balance_minor":sum(x["balance_minor"] for x in accounts),
            "stock_and_transit_units":total_stock,
            "production_delta_units":production_delta_units,
            "resources_by_type":resource_by_type,
            "production_delta_by_type":production_delta_by_type,
            "completed_production_orders":len(completed_orders),
            "work_records":(
                c.execute("SELECT COUNT(*) AS n FROM work_records WHERE world_id=?", (world_id,)).fetchone()["n"]
                if c.execute("SELECT 1 FROM sqlite_master WHERE name='work_records'").fetchone()
                else 0
            ),
            "enterprise_purchases":c.execute("SELECT COUNT(*) AS n FROM enterprise_purchases WHERE world_id=?", (world_id,)).fetchone()["n"],
            "population":population,"active_enterprises":active_orgs,
            "cash_in_organizations_minor":sum(x["balance_minor"] for x in accounts
                                              if x["account_type"]=="organization"),
        }


def run(config: ExperimentConfig, db_path: Path, output_dir: Path,
        *, restart_midway: bool = True, require_llm_decisions: bool = False) -> dict:
    if db_path.exists():
        raise FileExistsError(f"Experiment database already exists: {db_path}")
    db_path.parent.mkdir(parents=True,exist_ok=True)
    output_dir.mkdir(parents=True,exist_ok=True)
    store=SQLiteStore(db_path)
    store.initialize()
    world,people,organizations,policies=initialize(config,store)
    workplaces=seed_workplaces(store,world,people,organizations) if config.integrated_economy else []
    market=EnterpriseEngine(store)
    if config.provider in ("routerai", "openrouter"):
        from app.simulation.openrouter_provider import RouterAIEnterpriseProvider
        provider=RouterAIEnterpriseProvider(
            model=config.llm_model,max_calls=config.llm_max_calls,max_total_tokens=config.llm_max_tokens
        )
    else:
        provider=RuleBasedEnterpriseProvider(policies)
    enterprise_scheduler=AutonomousEnterpriseScheduler(
        store,market,provider,check_interval_seconds=86400
    )
    def make_scheduler(active_store):
        return WorldSimulationScheduler(
            SimulationEngine(active_store),
            enterprise_scheduler=enterprise_scheduler,
            supply_chain_engine=SupplyChainEngine(active_store,market),
            freight_engine=FreightEngine(active_store,market),
            finance_engine=EnterpriseFinanceEngine(active_store,market),
        )
    scheduler=make_scheduler(store)
    opening=audit(store,world.world_id)
    rows=[]
    enterprise_outcomes={"executed":0,"no_action":0,"rejected":0}
    rejection_reasons={}
    # A world step has an action-specific duration. One tick is NOT a fixed
    # slice of virtual time. Integrated runs terminate by the authoritative
    # clock, never by a guessed number of scheduler cycles.
    from datetime import timedelta
    start_time=world.simulation_time
    end_time=start_time+timedelta(days=config.days)
    work_totals={"work_accepted":0,"work_skipped":0,"orders_completed":0}
    attendance_totals={"commutes_attempted":0,"commutes_accepted":0,"commutes_rejected":0,"voluntary_stays":0,"unknown_routes":0,"health_or_needs":0}
    self_care_totals={"food_consumed":0,"water_consumed":0,"care_rejected":0,"care_skipped":0}
    restarted=False
    last_work_day=-1
    next_checkpoint=1
    scheduler_ticks=0
    tick_limit=(config.days*max(192,config.ticks_per_day*8) if config.integrated_economy
                else config.days*config.ticks_per_day)
    for tick in range(tick_limit):
        elapsed=(world.simulation_time-start_time).total_seconds()
        if config.integrated_economy and world.simulation_time>=end_time:
            break
        if restart_midway and not restarted and (
            (config.integrated_economy and elapsed >= config.days*86400/2)
            or (not config.integrated_economy and tick>=tick_limit//2)
        ):
            store=SQLiteStore(db_path)
            store.initialize()
            world=store.load_world(world.world_id)
            people=[store.load_character(p.character_id) for p in people]
            market=EnterpriseEngine(store)
            enterprise_scheduler=AutonomousEnterpriseScheduler(
                store,market,provider,check_interval_seconds=86400
            )
            scheduler=make_scheduler(store)
            restarted=True
        virtual_day=int((world.simulation_time-start_time).total_seconds()//86400)
        if workplaces and virtual_day!=last_work_day:
            care=attend_basic_needs(store,world,people,workplaces)
            for name,count in care.items():
                self_care_totals[name]=self_care_totals.get(name,0)+count
            attended=attend_workplaces(store,world,people,workplaces)
            for name,count in attended.items():
                attendance_totals[name]+=count
            scheduled=work_opportunities(store,world,people,workplaces,day=virtual_day)
            for name,count in scheduled.items():
                work_totals[name]=work_totals.get(name,0)+count
            last_work_day=virtual_day
        result=scheduler.run_tick(world,people)
        scheduler_ticks+=1
        for outcome in result.enterprise_results:
            enterprise_outcomes[outcome.status]=enterprise_outcomes.get(outcome.status,0)+1
            if outcome.failure_code:
                rejection_reasons[outcome.failure_code]=rejection_reasons.get(outcome.failure_code,0)+1
        elapsed_days=(world.simulation_time-start_time).total_seconds()/86400
        if (config.integrated_economy and elapsed_days>=next_checkpoint) or (
            not config.integrated_economy and (tick+1)%config.ticks_per_day==0
        ):
            snapshot=audit(store,world.world_id)
            for object_id,quantity in snapshot["public_provisions_remaining"].items():
                if quantity>opening["public_provisions_remaining"].get(object_id,0):
                    raise AssertionError("Public provisions appeared without an explicit source.")
            if snapshot["total_account_balance_minor"]!=opening["total_account_balance_minor"]:
                raise AssertionError("Money conservation violated.")
            expected_inventory=(opening["stock_and_transit_units"]
                               +snapshot["production_delta_units"]-opening["production_delta_units"])
            if snapshot["stock_and_transit_units"]!=expected_inventory:
                raise AssertionError("Commodity conservation violated.")
            resource_types=(set(snapshot["resources_by_type"]) | set(opening["resources_by_type"])
                            | set(snapshot["production_delta_by_type"]) | set(opening["production_delta_by_type"]))
            for resource_type in resource_types:
                expected=(opening["resources_by_type"].get(resource_type,0)
                          +snapshot["production_delta_by_type"].get(resource_type,0)
                          -opening["production_delta_by_type"].get(resource_type,0))
                if snapshot["resources_by_type"].get(resource_type,0)!=expected:
                    raise AssertionError("Resource conservation violated for a specific type and unit.")
            day_label=(int(elapsed_days) if config.integrated_economy
                       else (tick+1)//config.ticks_per_day)
            rows.append({
                "day":day_label,
                "virtual_time":world.simulation_time.isoformat(),
                "world_tick":world.simulation_tick,
                "virtual_days_elapsed":round(elapsed_days,3),
                **snapshot,
            })
            next_checkpoint=int(elapsed_days)+1
    if config.integrated_economy and world.simulation_time<end_time:
        raise RuntimeError("World tick safety cap reached before virtual-time horizon.")
    if config.integrated_economy and (world.simulation_time-end_time).total_seconds()>86400:
        raise RuntimeError("Integrated experiment overshot requested horizon by more than one day.")
    if not rows:
        raise RuntimeError("Experiment produced no daily world checkpoints.")
    valid_model_responses=getattr(provider,"successful_responses",0)
    live_failed=(require_llm_decisions and (
        config.provider not in ("routerai", "openrouter") or valid_model_responses==0
    ))
    # CSV contains canonical JSON for the nested per-resource accounting fields.
    for row in rows:
        row["resources_by_type"]=json.dumps(row["resources_by_type"],sort_keys=True)
        row["production_delta_by_type"]=json.dumps(row["production_delta_by_type"],sort_keys=True)
        row["public_provisions_remaining"]=json.dumps(row["public_provisions_remaining"],sort_keys=True)
    columns=list(rows[0])
    with (output_dir/"daily_metrics.csv").open("w",newline="",encoding="utf-8") as fp:
        writer=csv.DictWriter(fp,fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)
    summary={
        "scenario":"ACE seeded 3-settlement economy smoke and prolonged systems run",
        "config":asdict(config), "python":platform.python_version(),
        "initial":opening, "final":rows[-1],
        "provider_model":getattr(provider,"model",None),
        "provider_calls":getattr(provider,"calls",0),
        "provider_reported_tokens":getattr(provider,"total_tokens",0),
        "enterprise_decision_outcomes":enterprise_outcomes,
        "enterprise_rejection_codes":rejection_reasons,
        "integrated_work_outcomes":work_totals,
        "attendance_outcomes":attendance_totals,
        "basic_needs_outcomes":self_care_totals,
        "scheduler_ticks_executed":scheduler_ticks,
        "actual_virtual_days":round((world.simulation_time-start_time).total_seconds()/86400,3),
        "restart_performed":restarted,
        "validated_model_responses":valid_model_responses,
        "model_format_retry_attempts":getattr(provider,"format_retries",0),
        "model_recovered_format_errors":getattr(provider,"recovered_format_errors",0),
        "model_failed_format_attempts":getattr(provider,"failed_format_attempts",0),
        "model_empty_content_attempts":getattr(provider,"empty_content_attempts",0),
        "model_empty_content_retries":getattr(provider,"empty_content_retries",0),
        "model_recovered_empty_content":getattr(provider,"recovered_empty_content",0),
        "model_empty_finish_reasons":getattr(provider,"empty_finish_reasons",{}),
        "model_reported_reasoning_tokens":getattr(provider,"reported_reasoning_tokens",0),
        "caveat":"System experiment, not proof of sustainable autonomous civilization.",
    }
    (output_dir/"manifest.json").write_text(
        json.dumps(summary,ensure_ascii=False,indent=2),encoding="utf-8"
    )
    if live_failed:
        raise RuntimeError(
            "Live experiment returned no validated model decisions; "
            f"attempted_calls={summary['provider_calls']}; "
            f"rejection_codes={json.dumps(rejection_reasons,sort_keys=True)}. "
            "See sanitized manifest artifact."
        )
    return summary


def main() -> None:
    parser=argparse.ArgumentParser(description="ACE reproducible world economy experiment")
    parser.add_argument("--days",type=int,default=90)
    parser.add_argument("--residents",type=int,default=40)
    parser.add_argument("--enterprises",type=int,default=8)
    parser.add_argument("--ticks-per-day",type=int,default=12)
    parser.add_argument("--seed",type=int,default=42)
    parser.add_argument("--integrated-economy",action="store_true",help="Enable staffed production, wages and economic activity.")
    parser.add_argument("--provider",choices=("deterministic","routerai","openrouter"),default="deterministic")
    parser.add_argument("--llm-model",default=DEFAULT_MODEL,
                        help="RouterAI model ID, e.g. qwen/qwen3-30b-a3b-instruct-2507.")
    parser.add_argument("--llm-max-calls",type=int,default=25)
    parser.add_argument("--llm-max-tokens",type=int,default=100000)
    parser.add_argument("--require-llm-decisions",action="store_true",
                        help="Fail unless a live RouterAI response yields a validated decision.")
    parser.add_argument("--database",type=Path,default=Path("data/civilization.sqlite3"))
    parser.add_argument("--output",type=Path,default=Path("data/civilization_report"))
    args=parser.parse_args()
    cfg=ExperimentConfig(seed=args.seed,residents=args.residents,
        enterprises=args.enterprises,days=args.days,ticks_per_day=args.ticks_per_day,
        provider=args.provider,llm_model=args.llm_model,integrated_economy=args.integrated_economy,
        llm_max_calls=args.llm_max_calls,
        llm_max_tokens=args.llm_max_tokens)
    print(json.dumps(run(cfg,args.database,args.output,
                         require_llm_decisions=args.require_llm_decisions),
                     ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()

"""Reproducible multi-day, renewable-input wage-to-food experiment (offline).

Explicit deterministic scenario policies, not autonomous learned consumption.
The physical and financial audit intentionally reports failures, not forced success.
"""
from __future__ import annotations

from dataclasses import dataclass

import argparse
import json
from inspect import signature
from collections import Counter
from datetime import timedelta
from math import ceil
from pathlib import Path

from app.experiments.civilization import ExperimentConfig, audit, initialize
from app.domain.enterprise import EnterpriseRequest, EnterpriseDecisionProvider
from app.domain.models import WorldObject
from app.experiments.economic_activity import seed_workplaces, work_opportunities
from app.experiments.fortnight_market import _material_inventory
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.enterprise import EnterpriseEngine
from app.simulation.household_market import HouseholdDemandMarket
from app.simulation.organizations import OrganizationEngine
from app.simulation.economic_bottleneck_audit import classify_food_access, summarize_access_days
from app.simulation.renewable_resources import RenewableResourceEngine
from app.simulation.enterprise_cash_bridge import enterprise_cash_bridge
from app.simulation.firm_cash_resilience import FirmCashHistory, OwnCashAdaptiveProvider
from app.simulation.own_firm_recovery import OwnFirmRecoveryProvider
from app.experiments.circulation_diagnostics import food_purchase_reachability, summarize_circulation
from app.experiments.work_food_pipeline import WorkFoodPipelineAudit, summarize_work_food_pipeline
from app.experiments.care_clock_audit import CareClockAudit, rotated_care_order, summarize_care_clock
from app.experiments.local_food_purchase_order import afternoon_buyers, summarize_purchase_roles
from app.experiments.nutrition_readiness_audit import nutrition_readiness_snapshot, summarize_nutrition_readiness
from app.experiments.food_supply_phases import flour_supply_snapshot, summarize_flour_supply_phases
from app.experiments.physiology_supply_audit import workforce_snapshot, summarize_physiology_supply
from app.simulation.enterprise_production_continuity import ProductionContinuity
from app.simulation.resident_experience import FoodAccessExperience, ResidentExperienceEngine
from app.simulation.autonomous_households import (AutonomousHouseholdScheduler,
    FoodReservePlanningProvider)
from app.simulation.individual_economic_agency import IndividualHarvestScheduler
from app.simulation.labor_discipline import LaborDiscipline
from app.simulation.daily_personal_recovery import DailyPersonalRecovery
from app.simulation.manager_service_pay import VerifiedManagerServicePay
from app.simulation.local_vacancy_response import LocalVacancyResponse
from app.simulation.economy import EconomicEngine
from app.simulation.employment import EmploymentEngine
from app.experiments.paid_timed_harvest import VoluntaryPaidHarvestScheduler
from app.experiments.paired_market_opportunities import PairedMarketOrder
from app.experiments.strict_study_clock import StrictStudyClock
from app.simulation.causal_time import V3_OPT_IN_PROPERTY
from app.experiments.paid_harvest_economic_audit import (
    matched_pre_offer_manifest, committed_economic_stages,
    attest_rc3_raw_preoffer_references,
)
from app.domain.models import PhysicalConditionState
from app.simulation.paid_work_commitment import PaidWorkCommitment
from app.simulation.livelihood_planning import PrivateLivelihoodPlanner
from app.simulation.local_adaptive_economy import (
    AdaptiveEnterpriseProvider, LocalSourceView, choose_local_harvest,
)


class _FreshFlourRetail:
    """Apply the built-in pricing policy to newly produced local stock."""

    def __init__(self, provider: EnterpriseDecisionProvider, stack_ids: set[str]):
        self.provider = provider
        self.stack_ids = stack_ids

    def decide(self, request: EnterpriseRequest):
        return self.provider.decide(request.model_copy(update={
            "resources": [stock for stock in request.resources
                          if stock["stack_id"] in self.stack_ids],
            "owned_active_offers": [],
        }))


@dataclass(frozen=True)
class SixFirmTimeFixture:
    """Persisted six-firm entry-point state; not a certified 30-day run."""
    store: SQLiteStore
    world: object
    residents: list
    jobs: list
    sources: list
    invited_buyers: frozenset[str]
    paired_order: PairedMarketOrder
    harvest_fee_minor: int = 0

    def dispatcher(self):
        from app.experiments.v3_dispatch import StudyDispatcher
        return StudyDispatcher(self)


def _paired_provider_fingerprint(provider, *, default: str) -> dict:
    """Require explicit safe public config for an injected paired-arm provider.

    Never serialize provider.__dict__: it may contain memory, prompts or keys.
    """
    if provider is None:
        return {"implementation": default, "configuration": "built-in"}
    method = getattr(provider, "paired_policy_fingerprint", None)
    if not callable(method):
        raise ValueError("Injected P0/P20 providers require paired_policy_fingerprint().")
    declared = method()
    if not isinstance(declared, str) or not declared.strip():
        raise ValueError("Public paired_policy_fingerprint must be a nonempty string.")
    return {
        "implementation": f"{type(provider).__module__}.{type(provider).__qualname__}",
        "public_fingerprint": declared,
    }


def renewable_trial(*, output: Path, seed: int=77, days: int=30,
                    adaptive: bool=False, regeneration_per_day: int=2,
                    individual_households: bool=False,
                    individual_work_and_harvest: bool=False,
                    learn_paid_work: bool=False,
                    learn_livelihood_plans: bool=False,
                    harvest_feasibility_audit: bool=False,
                    work_food_pipeline_audit: bool=False,
                    nutrition_readiness_audit: bool=False,
                    care_clock_audit: bool=False,
                    harvest_reserve_batches: int=1,
                    food_capacity_profile: str='baseline',
                    study_food_invites: int | None=None,
                    timed_harvest_fee_minor: int | None=None,
                    recovery_order: str='sorted',
                    enforce_attendance: bool=False, individual_recovery: bool=False,
                    initial_fatigue: bool=False, finite_community_food: bool=False,
                    coordinated_labor_market: bool=False,
                    workforce_departure_day: int | None=None,
                    sequential_care: bool=False,
                    community_meals_per_location: int=24,
                    paid_morning_care: bool=False,
                    paid_food_world_time: bool=False,
                    paid_food_postmeal_rest: bool=False,
                    afternoon_paid_meals: bool=False,
                    prework_paid_market: bool=False,
                    learn_local_food_shortages: bool=False,
                    prework_flour_listing: bool=False,
                    keep_afternoon_flour_listing: bool=False,
                    afternoon_fresh_flour_only: bool=False,
                    postpayroll_paid_market: bool=False,
                    household_food_reserve_days: int=0,
                    household_protected_cash_minor: int=0,
                    adaptive_initial_price_minor: int=95,
                    afternoon_purchase_order: str='sorted',
                    afternoon_purchase_role_audit: bool=False,
                    opening_flour_per_mill: int=0,
                    opening_wallet_minor: int=0,
                    adaptive_flour_price_minor: int | None=None,
                    enterprise_provider=None,
                    resident_provider=None,
                    firm_cash_discipline: bool=False,
                    firm_crisis_management: bool=False,
                    strict_persisted_clock: bool=False,
                    transactional_world_time_setup: bool=False):
    if type(strict_persisted_clock) is not bool or (strict_persisted_clock and (
            days != 30 or timed_harvest_fee_minor is None)):
        raise ValueError("Strict persisted-clock mode requires a thirty-day paid timed-harvest study.")
    if type(transactional_world_time_setup) is not bool or (transactional_world_time_setup and (
            days != 30 or timed_harvest_fee_minor is None or study_food_invites is None)):
        raise ValueError("The transactional clock setup requires the thirty-day six-firm research fixture.")
    # Freeze the ENTIRE public experiment call before initialization and before
    # any treatment-dependent action. Only output path and fee are excluded.
    invocation = locals().copy()
    pre_offer_scenario_policy = None
    if timed_harvest_fee_minor is not None:
        pre_offer_scenario_policy = {
            name: invocation[name]
            for name in signature(renewable_trial).parameters
            if name not in ("output", "timed_harvest_fee_minor",
                            "enterprise_provider", "resident_provider")
        }
        pre_offer_scenario_policy["providers"] = {
            "resident": _paired_provider_fingerprint(
                resident_provider,
                default="NeedsAwareHarvestProvider + built-in household/care",
            ),
            "enterprise": _paired_provider_fingerprint(
                enterprise_provider,
                default="OwnCashAdaptiveProvider/OwnFirmRecoveryProvider (scenario selected)",
            ),
        }
    if (type(firm_crisis_management) is not bool or
            (firm_crisis_management and not firm_cash_discipline)):
        raise ValueError("Autonomous crisis policy requires opt-in firm cash discipline.")
    if type(firm_cash_discipline) is not bool or (firm_cash_discipline and
            (not adaptive or enterprise_provider is not None)):
        raise ValueError("Firm cash discipline needs adaptive mode and the built-in enterprise strategy.")
    if resident_provider is not None and not (
            individual_work_and_harvest and individual_households and individual_recovery
            and household_food_reserve_days == 0):
        raise ValueError('Resident provider requires individual work, households and recovery without scripted reserve planning.')
    if resident_provider is not None and not callable(getattr(resident_provider, 'decide', None)):
        raise ValueError('Resident provider must implement decide(request).')
    if enterprise_provider is not None and not adaptive:
        raise ValueError('External enterprise decision provider requires adaptive mode.')
    if enterprise_provider is not None and not callable(getattr(enterprise_provider, 'decide', None)):
        raise ValueError('Enterprise provider must implement decide(request).')
    if (type(adaptive_initial_price_minor) is not int or
            not 1<=adaptive_initial_price_minor<=125 or
            (adaptive_initial_price_minor!=95 and not adaptive)):
        raise ValueError('Experimental retail price must be 1-125 and requires adaptive mode.')
    if (type(household_food_reserve_days) is not int or
            not 0<=household_food_reserve_days<=3 or
            type(household_protected_cash_minor) is not int or
            household_protected_cash_minor<0 or
            (household_food_reserve_days>0 and not (
                individual_households and paid_morning_care and paid_food_world_time)) or
            (household_food_reserve_days==0 and household_protected_cash_minor!=0)):
        raise ValueError("Food reserve planning needs paid timed morning care, 0-3 reserve days and valid cash.")
    if type(afternoon_purchase_role_audit) is not bool or (
        afternoon_purchase_role_audit and not (
            individual_households and coordinated_labor_market
            and not prework_paid_market and not postpayroll_paid_market
        )
    ):
        raise ValueError("Role-level purchase audit requires a single postwork market window.")
    if afternoon_purchase_order not in ('sorted', 'workers-first') or (
        afternoon_purchase_order == 'workers-first' and not (
            individual_households and individual_work_and_harvest
            and coordinated_labor_market and paid_morning_care
            and paid_food_world_time and adaptive
            and not prework_paid_market and not postpayroll_paid_market
        )
    ):
        raise ValueError("Workers-first retail ordering needs postwork individual paid-food economy.")
    if type(afternoon_fresh_flour_only) is not bool or (
        afternoon_fresh_flour_only and not keep_afternoon_flour_listing
    ):
        raise ValueError("Fresh flour listing requires the afternoon flour window.")
    if type(keep_afternoon_flour_listing) is not bool or (
        keep_afternoon_flour_listing and not prework_flour_listing
    ):
        raise ValueError("Keeping afternoon flour listing requires prework flour listing.")
    if type(prework_flour_listing) is not bool or (prework_flour_listing and not (
        adaptive and paid_morning_care and enterprise_provider is None
        and not firm_crisis_management
    )):
        raise ValueError("Prework flour listing requires built-in adaptive retail and paid morning care.")
    if type(learn_local_food_shortages) is not bool or (learn_local_food_shortages and (
        not prework_paid_market or resident_provider is not None or household_food_reserve_days
    )):
        raise ValueError("Food shortage learning requires prework shopping and reactive households.")
    if type(prework_paid_market) is not bool or (prework_paid_market and not (
            paid_morning_care and paid_food_world_time and individual_households)):
        raise ValueError("Prework paid market requires timed morning paid household care.")
    if type(postpayroll_paid_market) is not bool or (postpayroll_paid_market and (
        prework_paid_market or not (
            paid_morning_care and paid_food_world_time and individual_households
        )
    )):
        raise ValueError("Post-payroll market requires timed paid care and its own market window.")
    if type(afternoon_paid_meals) is not bool or (
        afternoon_paid_meals and not (
            individual_households and paid_morning_care and paid_food_world_time
        )
    ):
        raise ValueError("Afternoon paid meals require timed individual paid care.")
    if type(nutrition_readiness_audit) is not bool or (
        nutrition_readiness_audit and not (
            individual_households and paid_morning_care and paid_food_world_time
        )
    ):
        raise ValueError("Nutrition observer requires timed individual paid care.")
    if (type(paid_food_world_time) is not bool or
            type(paid_food_postmeal_rest) is not bool or
            (paid_food_world_time and not paid_morning_care) or
            (paid_food_postmeal_rest and not paid_food_world_time)):
        raise ValueError('Timed paid food and post-meal rest require paid morning care.')
    if type(paid_morning_care) is not bool or (paid_morning_care and not (
            individual_households and individual_recovery and sequential_care)):
        raise ValueError('Paid morning care needs households and sequential personal recovery.')
    if (type(community_meals_per_location) is not int or
            not 0<=community_meals_per_location<=240 or
            (not finite_community_food and community_meals_per_location!=24)):
        raise ValueError('Community food requires finite endowment and 0-240 meals per location.')
    if type(sequential_care) is not bool or (sequential_care and not individual_recovery):
        raise ValueError('Sequential care needs individual recovery.')
    if workforce_departure_day is not None and (
            type(workforce_departure_day) is not int or
            not 1<=workforce_departure_day<days-1 or not coordinated_labor_market):
        raise ValueError('Workforce shock requires coordinated mode and an interior day.')
    if type(coordinated_labor_market) is not bool or (
        coordinated_labor_market and not individual_work_and_harvest):
        raise ValueError("Coordinated manager income and vacancies require individual work.")
    if type(initial_fatigue) is not bool or type(finite_community_food) is not bool:
        raise ValueError("Physical stress and community food options must be boolean.")
    if type(individual_recovery) is not bool or (
        individual_recovery and not individual_work_and_harvest):
        raise ValueError("Individual rest requires individual work and harvesting.")
    if type(days) is not int or not 2<=days<=90:
        raise ValueError("Renewable trial requires 2–90 days.")
    if food_capacity_profile not in ('baseline', 'balanced-mills', 'dense-meals'):
        raise ValueError("Unknown food capacity profile.")
    dense_meals = food_capacity_profile == 'dense-meals'
    balanced_mills = food_capacity_profile != 'baseline'
    # A new six-firm fixture for #96/#98: invitation only, not automatic buying.
    # A separate opt-in engineering path enables the reviewed Core/Bio gateway.
    # Do NOT interpret these arms as Research #101: time/body physics and
    # initial physical-condition profiles require prospective amendment.
    if timed_harvest_fee_minor is not None and (
        type(timed_harvest_fee_minor) is not int
        or timed_harvest_fee_minor not in (0, 20)
        or study_food_invites is None
        or harvest_reserve_batches != 4
        or not individual_work_and_harvest
    ):
        raise ValueError(
            "Paid timed harvest needs the H6/H12 six-firm fixture, "
            "four-batch local buffer and an explicit 0/20 service fee."
        )
    if timed_harvest_fee_minor is not None and (
        resident_provider is not None or learn_livelihood_plans
        or learn_local_food_shortages
    ):
        # Unreviewed policies may sort raw UUIDs. Do not certify them as paired.
        raise ValueError("Unverified resident offer tie policy in paired study.")
    # Existing three-firm historical experiments remain byte-for-byte equivalent
    # in their default configuration. This still uses *instant/unpaid* harvest.
    if study_food_invites is not None and (
        type(study_food_invites) is not int
        or study_food_invites not in (6, 12)
        or not dense_meals
        or not (adaptive and individual_households and individual_work_and_harvest
                and coordinated_labor_market and firm_cash_discipline
                and individual_recovery and sequential_care and paid_morning_care
                and paid_food_world_time and finite_community_food)
        or community_meals_per_location != 0
        or opening_wallet_minor != 100 or opening_flour_per_mill != 0
        or regeneration_per_day not in (0, 6)
    ):
        raise ValueError(
            "Six-firm food invitations require the agreed six-firm economic "
            "fixture (dense meals, 100-minor treasury-funded wallets, finite "
            "zero public food, and 0/6 ecological regeneration)."
        )
    if balanced_mills and not (
        adaptive and individual_households and individual_work_and_harvest
        and coordinated_labor_market and firm_cash_discipline and
        individual_recovery and sequential_care and paid_morning_care
        and paid_food_world_time and finite_community_food
        and community_meals_per_location == 0
    ):
        raise ValueError("Balanced mills require actual local paid work and food.")
    if type(regeneration_per_day) is not int or not 0 <= regeneration_per_day <= (6 if dense_meals else 4 if balanced_mills else 2):
        raise ValueError("Regeneration rate exceeds the ecological profile.")
    if type(enforce_attendance) is not bool or (enforce_attendance and not individual_work_and_harvest):
        raise ValueError("Discipline requires individual work choices.")
    if type(learn_livelihood_plans) is not bool or (learn_livelihood_plans and (
        not individual_work_and_harvest or not individual_households
        or not individual_recovery or not paid_morning_care
        or not paid_food_world_time or not prework_paid_market
        or resident_provider is not None or learn_paid_work
        or learn_local_food_shortages or household_food_reserve_days
    )):
        raise ValueError("Private livelihood planning needs offline individual paid care, market and work.")
    if type(learn_paid_work) is not bool or (learn_paid_work and (
        not individual_work_and_harvest or resident_provider is not None
    )):
        raise ValueError("Paid work learning requires built-in individual work choices.")
    if type(harvest_feasibility_audit) is not bool or (
        harvest_feasibility_audit and not individual_work_and_harvest
    ):
        raise ValueError('Harvest opportunity audit requires individual harvesting.')
    if type(work_food_pipeline_audit) is not bool or (
        work_food_pipeline_audit and not individual_work_and_harvest
    ):
        raise ValueError('Work-food observer requires individual work decisions.')
    if type(care_clock_audit) is not bool or (care_clock_audit and not (
        individual_work_and_harvest and individual_recovery
        and paid_morning_care and paid_food_world_time
    )):
        raise ValueError('Care-clock audit needs individual work and real timed personal care.')
    if (type(harvest_reserve_batches) is not int or
        not 1<=harvest_reserve_batches<=12 or
        (harvest_reserve_batches!=1 and not individual_work_and_harvest) or
        harvest_reserve_batches * (6 if dense_meals else 4 if balanced_mills else 2) > 30):
        raise ValueError('Finite recipe buffer needs individual harvest and 1-12 batches.')
    if recovery_order not in ('sorted', 'workers-first', 'rotating') or (
        recovery_order != 'sorted' and not individual_recovery
    ):
        raise ValueError('Workers-first recovery needs individual recovery.')
    if type(individual_work_and_harvest) is not bool:
        raise ValueError('Individual economic agency option must be boolean.')
    if type(individual_households) is not bool:
        raise ValueError("Individual household option must be boolean.")
    if type(adaptive) is not bool:
        raise ValueError("Adaptive option must be boolean.")
    if adaptive_flour_price_minor is not None and (
        type(adaptive_flour_price_minor) is not int
        or not 1 <= adaptive_flour_price_minor <= 125
        or not adaptive or enterprise_provider is not None
    ):
        raise ValueError("A flour quote requires built-in adaptive mode and 1–125 minor RUB.")
    if (type(opening_flour_per_mill) is not int
            or not 0 <= opening_flour_per_mill <= 12
            or (opening_flour_per_mill and not adaptive)):
        raise ValueError("Opening flour requires adaptive mode and 0–12 units per mill.")
    if (type(opening_wallet_minor) is not int
            or not 0 <= opening_wallet_minor <= 125
            or (opening_wallet_minor and not coordinated_labor_market)):
        raise ValueError("Opening wallet allocation requires coordinated labor and 0–125 minor RUB.")
    if output.exists():
        raise FileExistsError("Experiment cannot overwrite existing output.")
    output.mkdir(parents=True)
    store=SQLiteStore(output/"renewable.sqlite3")
    store.initialize()
    world,people,organizations,_=initialize(
        ExperimentConfig(seed=seed,residents=12,
                         enterprises=6 if study_food_invites is not None else 3,days=days,
                         ticks_per_day=12,all_grain_enterprises=balanced_mills),store)
    jobs=seed_workplaces(store,world,people,organizations,
        all_flour=balanced_mills,flour_batch_output=2 if balanced_mills else 1,
        grain_per_flour=3 if dense_meals else 2)
    if transactional_world_time_setup:
        # Only this opt-in entry point adopts the approved Core 60s v3 clock.
        # The legacy scenario retains its historical tick and day driver.
        world.tick_duration_seconds = 60
        world.properties[V3_OPT_IN_PROPERTY] = True
        # Explicitly require a same-writer domain clock for ALL v3 actions.
        # A bare SimulationEngine cannot bypass economic due events.
        world.properties["v3_transactional_domain_time_v1"] = (
            "ace.six_firm_transactional_time.v1"
        )
        store.save_world(world)
    paired_offer_order = (
        PairedMarketOrder({job.organization_id: job.manager_id for job in jobs})
        if timed_harvest_fee_minor is not None else None
    )
    if transactional_world_time_setup:
        from app.experiments.v3_dispatch import CALENDAR_VERSION, WINDOWS
        pre_offer_scenario_policy["appointment_calendar"] = {
            "version": CALENDAR_VERSION, "daily_utc_windows": list(WINDOWS),
            "care_order": "ascending public resident slot",
        }
    if paired_offer_order is not None:
        pre_offer_scenario_policy["paired_market_public_order"] = (
            paired_offer_order.public_policy()
        )
        pre_offer_scenario_policy["paired_buyer_initiative_order"] = {
            "first_purchase": "sorted invited resident IDs",
            "afternoon": afternoon_purchase_order,
        }
    if timed_harvest_fee_minor is not None:
        # An explicit experimental physical starting profile is needed by Bio
        # #106. This is a fixture change versus Research #101's frozen design,
        # NOT a silently approved preregistered treatment.
        for person in people:
            person.body.weight_kg = 70.0
            person.body.physical_condition = PhysicalConditionState(
                skeletal_muscle_mass_kg=25.0, fat_mass_kg=15.0,
                strength_capacity=0.5, endurance_capacity=0.5,
            )
            store.save_character(person)
        world.properties["timed_harvest_epoch_utc_v1"] = (
            world.simulation_time.isoformat()
        )
        world.properties["timed_harvest_physics_v1"] = {
            "grain|units": {
                "seconds_per_unit": 600, "max_duration_seconds": 3600,
                "labor_intensity": 0.5, "minimum_health": 0.3,
                "minimum_energy": 0.1, "maximum_hunger": 0.9,
                "maximum_thirst": 0.9, "maximum_acute_fatigue": 0.9,
            },
        }
        store.save_world(world)
    if study_food_invites is None:
        invited_food_buyers = {cid for job in jobs
                               for cid in (job.manager_id, job.worker_id)}
    else:
        # All twelve retain jobs, earnings, bodies and wallets in both arms.
        # H6 invites the first local firm at each of three locations; H12
        # invites all six firms' workers and managers. An invitation is
        # never a purchase or an eating action.
        selected = jobs[:3] if study_food_invites == 6 else jobs
        invited_food_buyers = {cid for job in selected
                               for cid in (job.manager_id, job.worker_id)}
        if (len(jobs) != 6 or len(invited_food_buyers) != study_food_invites
                or len({people[i].body.location_id for i in range(3)}) != 3
                or len({cid for job in jobs
                        for cid in (job.manager_id, job.worker_id)}) != 12):
            raise AssertionError("Research fixture must employ twelve distinct local residents.")
    if dense_meals:
        world.properties["paid_flour_hunger_relief"]=0.85
        store.save_world(world)
    paid_work_commitment = PaidWorkCommitment(store, world.world_id) if learn_paid_work else None
    livelihood_planner = (PrivateLivelihoodPlanner(store, world.world_id)
                          if learn_livelihood_plans else None)
    management=(VerifiedManagerServicePay(store,fee_minor=100 if balanced_mills else 20)
                if coordinated_labor_market else None)
    recruitment=LocalVacancyResponse(store) if coordinated_labor_market else None
    if coordinated_labor_market:
        economy=EconomicEngine(store)
        # Wallets contain zero funds at creation. There is no scripted income.
        with store._connect() as c:
            existing={row["owner_id"] for row in c.execute("""SELECT owner_id
                FROM economic_accounts WHERE world_id=? AND account_type='character'
                AND currency='RUB'""",(world.world_id,))}
        for person in people:
            if person.character_id not in existing:
                economy.create_wallet(world.world_id,person.character_id,"RUB")
    opening_wallet_transfer_minor = 0
    if opening_wallet_minor:
        with store._connect() as c:
            wallets = {
                row["owner_id"]: row["account_id"]
                for row in c.execute(
                    """SELECT owner_id, account_id FROM economic_accounts
                       WHERE world_id=? AND account_type='character' AND currency='RUB'""",
                    (world.world_id,),
                )
            }
        treasuries = {org.organization_id: org.treasury_account_id for org in organizations}
        for job in jobs:
            for resident_id in (job.manager_id, job.worker_id):
                receipt = economy._transfer(
                    world.world_id, treasuries[job.organization_id], wallets[resident_id],
                    opening_wallet_minor, f"opening-wallet:{resident_id}",
                    "scenario_opening_wallet_allocation", world.simulation_time,
                )
                opening_wallet_transfer_minor += receipt.amount_minor
    if initial_fatigue:
        # Explicit exogenous physical initial condition, equal in the paired
        # control/response trials. There is no energy grant during the run.
        for person in people:
            if person.character_id in {
                    cid for job in jobs for cid in (job.manager_id,job.worker_id)}:
                person.body.energy=0.15
                store.save_character(person)
    if finite_community_food:
        # Finite initial public pantry; authoritative eat action decreases it.
        # No replenishment and no cash creation. Baseline has the same stock.
        for location in world.locations:
            key=f"{location}-community-food"
            world.objects[key]=WorldObject(object_id=key,
                name=f"Community food at {location}",location_id=location,
                properties={"consumable_type":"food","quantity":community_meals_per_location,
                    "hunger_relief":0.55,"consumption_duration_seconds":1800})
        store.save_world(world)
    recovery=DailyPersonalRecovery(
        store,provider=resident_provider or livelihood_planner,
    ) if individual_recovery else None
    if recovery is not None:
        # Scenario parameter: a two-hour nap gives 0.25 energy only through
        # real SimulationEngine.sleep, advancing everybody's physical clock.
        world.properties["sleep_duration_seconds"]=2*3600
        world.properties["sleep_energy_recovery"]=0.25
        store.save_world(world)
    discipline=LaborDiscipline(store) if enforce_attendance else None
    if discipline:
        for job in jobs:
            discipline.schedule(job.contract_id,job.manager_id,list(range(days)),world.simulation_time)
    # Public notices reveal desired commodities but not individual accounts.
    household=HouseholdDemandMarket(
        store, offer_order=(paired_offer_order.sort_offers
                            if paired_offer_order is not None else None)
    )
    for job in jobs:
        if job.worker_id not in invited_food_buyers:
            continue
        household.post_notice(world_id=world.world_id,buyer_id=job.worker_id,
            location_id=next(p.body.location_id for p in people
                             if p.character_id==job.worker_id),
            resource_type=job.recipe.output_resource_type,max_price_minor=125)
    if coordinated_labor_market:
        # Managers also become independent consumers, but only from their own
        # real wallet income. Their demand notices expose no private balances.
        for job in jobs:
            if job.manager_id not in invited_food_buyers:
                continue
            household.post_notice(world_id=world.world_id,buyer_id=job.manager_id,
                location_id=next(p.body.location_id for p in people
                    if p.character_id==job.manager_id),
                resource_type="flour",max_price_minor=125)
    planning_provider=(FoodReservePlanningProvider(
        reserve_days=household_food_reserve_days,
        minimum_cash_minor=household_protected_cash_minor,
        offer_order=(paired_offer_order.sort_offers
                     if paired_offer_order is not None else None))
        if household_food_reserve_days else None)
    food_access_experience = FoodAccessExperience(store) if learn_local_food_shortages else None
    self_directed = (AutonomousHouseholdScheduler(
        store, provider=resident_provider or livelihood_planner or planning_provider,
        food_access_experience=food_access_experience,
        offer_order=(paired_offer_order.sort_offers
                     if paired_offer_order is not None else None),
    ) if individual_households else None)
    natural=RenewableResourceEngine(store)
    own_harvest=(IndividualHarvestScheduler(
        store,provider=resident_provider,audit=harvest_feasibility_audit,
    ) if individual_work_and_harvest and timed_harvest_fee_minor is None else None)
    paid_timed_harvest = (
        VoluntaryPaidHarvestScheduler(
            store, fee_minor=timed_harvest_fee_minor, provider=resident_provider,
        ) if timed_harvest_fee_minor is not None else None
    )
    sources=[]
    with store._connect() as c:
        for job in jobs:
            location=c.execute("SELECT location_id FROM organization_facilities WHERE facility_id=?",
                (job.facility_id,)).fetchone()["location_id"]
            resource=job.recipe.inputs[0]
            source=natural.create_source(world.world_id,location,resource.resource_type,
                resource.unit,capacity=12 if dense_meals else 8 if balanced_mills else 6,
                initial_quantity=6 if dense_meals else 4 if balanced_mills else 2,
                regeneration_per_day=regeneration_per_day)
            sources.append((job,source.source_id))
    if opening_flour_per_mill:
        organizations_engine = OrganizationEngine(store)
        for job in jobs:
            if job.recipe.output_resource_type == "flour":
                organizations_engine.issue_resource(
                    job.organization_id, job.manager_id, job.facility_id,
                    "flour", "Opening retail flour", opening_flour_per_mill,
                    "units", "renewable_trial_opening_flour", world.simulation_time,
                )
    paired_pre_offer = (
        matched_pre_offer_manifest(
            store, world, jobs, sources, invited_food_buyers,
            fee_minor=timed_harvest_fee_minor, planned_days=days,
            harvest_reserve_batches=harvest_reserve_batches,
            policy_configuration=pre_offer_scenario_policy,
            market_order=paired_offer_order,
        ) if timed_harvest_fee_minor is not None else None
    )
    if paired_pre_offer is not None:
        if transactional_world_time_setup:
            # Bind true independent raw handles BEFORE day-0 ecology/any action.
            # The canonical cross-arm matching hash intentionally omits UUIDs.
            attest_rc3_raw_preoffer_references(
                store, world.world_id, paired_pre_offer,
            )
        (output / "paid-harvest-pre-offer.json").write_text(
            json.dumps(paired_pre_offer, sort_keys=True, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
    if transactional_world_time_setup:
        # #140's immutable pre-fee baseline must be captured *before* even the
        # first audited zero-growth ecological day opening checkpoint.
        for _, source_id in sources:
            natural.advance_day(source_id, 0, world.simulation_time)
        return SixFirmTimeFixture(
            store=store, world=world,
            residents=[store.load_character(f"resident-{i:03d}") for i in range(12)],
            jobs=jobs, sources=sources,
            invited_buyers=frozenset(invited_food_buyers),
            paired_order=paired_offer_order,
            harvest_fee_minor=timed_harvest_fee_minor,
        )
    market=EnterpriseEngine(store)
    firm_history=FirmCashHistory(store) if firm_cash_discipline else None
    def produced_flour_stacks() -> set[str]:
        with store._connect() as connection:
            return {row["stack_id"] for row in connection.execute(
                """SELECT s.stack_id
                   FROM organization_resources s
                   JOIN organization_production_costs p
                     ON p.output_stack_id = s.stack_id
                    AND p.world_id = s.world_id
                    AND p.organization_id = s.organization_id
                   WHERE s.world_id = ? AND s.resource_type = 'flour'""",
                (world.world_id,),
            )}

    def decide_adaptive(job, day, *, before_work=False, fresh_stack_ids=None):
        initial_quote = (
            adaptive_flour_price_minor
            if job.recipe.output_resource_type == "flour"
            and adaptive_flour_price_minor is not None
            else adaptive_initial_price_minor
        )
        provider=(enterprise_provider if enterprise_provider is not None else
            OwnFirmRecoveryProvider(firm_history,world.world_id,
                job.recipe.output_resource_type,initial_quote,
                paired_order=paired_offer_order)
            if firm_crisis_management else
            OwnCashAdaptiveProvider(firm_history,world.world_id,
                job.recipe.output_resource_type,initial_quote,
                paired_order=paired_offer_order)
            if firm_history is not None else
            AdaptiveEnterpriseProvider(job.recipe.output_resource_type,
                initial_price_minor=initial_quote,
                paired_order=paired_offer_order))
        if fresh_stack_ids is not None:
            provider = _FreshFlourRetail(provider, fresh_stack_ids)
        manager = store.load_character(job.manager_id)
        return market.decide(
            job.organization_id, job.manager_id, manager.body.location_id,
            world.simulation_time, provider,
            (f"prework-adaptive:{day}:{job.organization_id}"
             if before_work and keep_afternoon_flour_listing
             else f"adaptive:{day}:{job.organization_id}"),
        )

    firm_closes=[]
    crisis_actions=[]
    opened=audit(store,world.world_id)
    public_opening=dict(opened["public_provisions_remaining"])
    public_previous=dict(public_opening)
    initial_material=_material_inventory(store,world.world_id)
    strict_clock = (
        StrictStudyClock(store, world.world_id, evidence_path=output/"strict-clock-audit.json")
        if strict_persisted_clock else None
    )
    start=world.simulation_time
    daily=[]
    experience=(ResidentExperienceEngine(store)
                if resident_provider is not None or livelihood_planner is not None else None)
    if experience is not None and callable(getattr(resident_provider, "attach_experience", None)):
        resident_provider.attach_experience(experience,world.world_id)
    recorded_experiences=0
    for day in range(days):
        voluntary_departures=0
        scheduled=start+timedelta(days=day)
        if strict_clock is not None:
            strict_clock.checkpoint(day, "start", world)
            if day == 0:
                strict_clock.require_rejection_tick_contract(world)
        if world.simulation_time<scheduled:
            world.simulation_time=scheduled
            store.save_world(world)
        consumed_at_day_start=household.consumed_by_type(world.world_id).get('flour:units',0)
        care_started_at=world.simulation_time
        clock_audit = (CareClockAudit(store, world.world_id,
            {job.worker_id for job in jobs}) if care_clock_audit else None)
        care_start_ready = (clock_audit.count_ready(clock_audit.snapshot())
            if clock_audit else None)
        if recovery is not None:
            recovery_actors = (
                [job.worker_id for job in jobs] + [job.manager_id for job in jobs]
                if recovery_order == 'workers-first'
                else [p for job in jobs for p in (job.manager_id,job.worker_id)]
            )
            if recovery_order == 'rotating':
                recovery_actors = rotated_care_order(recovery_actors, day)
            care=recovery.run_day(
                world,day,recovery_actors,sequential_care=sequential_care,
                actor_order='provided' if recovery_order != 'sorted' else 'sorted',
                clock_audit=clock_audit,
            )
        else:
            from app.simulation.daily_personal_recovery import RecoveryDay
            care=RecoveryDay(slept=0,ate=0,declined=0,rejected=0)
        ready_after_recovery = (clock_audit.count_ready(clock_audit.snapshot())
            if clock_audit else None)
        # This already elapsed interval has been applied to everybody by
        # SimulationEngine.step; the food-only daily needs checkpoint must
        # charge only the rest of the virtual day.
        already_elapsed=min(86400,int((world.simulation_time-care_started_at).total_seconds()))
        regenerated=harvested=0
        skipped_extraction=0
        harvest_wages_minor=harvest_actions=harvest_worker_refusals=0
        harvest_manager_refusals=harvest_domain_denials=0
        harvest_schedule_denials=harvest_source_unavailable=0
        harvest_offers=harvest_worker_acceptances=0
        for job,source_id in sources:
            # Actual virtual-day checkpoint for opt-in time-bearing actions.
            # The old instantaneous fixture retains its original day cadence.
            if paid_timed_harvest is not None:
                actual_day = int((world.simulation_time-start).total_seconds()//86400)
                if actual_day > day:
                    # Keep sequential ecological checkpoints; never invent time
                    # or treat a skipped scenario day as a completed action.
                    prior_day = natural.get_source(source_id).last_advanced_day
                    for checkpoint_day in range(prior_day+1, actual_day+1):
                        regenerated += natural.advance_day(
                            source_id, checkpoint_day, world.simulation_time,
                        )
                elif actual_day == day:
                    regenerated += natural.advance_day(
                        source_id, day, world.simulation_time,
                    )
                if actual_day != day:
                    skipped_extraction += 1
                    continue
                if strict_clock is not None:
                    strict_clock.preflight_seconds(day, 3600, world)
                attempt = paid_timed_harvest.run(
                    world, job, source_id, day,
                    desired_local_quantity=job.recipe.inputs[0].quantity*harvest_reserve_batches,
                )
                harvested += attempt.harvested
                harvest_wages_minor += attempt.wage_minor
                harvest_actions += int(attempt.accepted)
                harvest_worker_refusals += int(attempt.worker_declined)
                harvest_manager_refusals += int(attempt.manager_declined)
                harvest_domain_denials += int(attempt.domain_rejected)
                harvest_schedule_denials += int(attempt.schedule_denied)
                harvest_source_unavailable += int(attempt.source_unavailable)
                harvest_offers += int(attempt.offered)
                harvest_worker_acceptances += int(attempt.worker_accepted)
                skipped_extraction += int(not attempt.accepted)
                continue
            regenerated+=natural.advance_day(source_id,day,world.simulation_time)
            amount=2
            if own_harvest is not None:
                amount=own_harvest.run(source_id,job.organization_id,job.manager_id,
                    job.facility_id,day,world.simulation_time,
                    desired_local_quantity=(job.recipe.inputs[0].quantity * harvest_reserve_batches))
                harvested+=amount
                if not amount:
                    skipped_extraction+=1
                continue
            if adaptive:
                source=natural.get_source(source_id)
                # Only ecological source at the firm's workplace and its own
                # locally available raw material. No distant market omniscience.
                with store._connect() as c:
                    owned=c.execute("""SELECT COALESCE(SUM(quantity),0) total
                        FROM organization_resources WHERE organization_id=?
                        AND location_id=? AND resource_type=?""",
                        (job.organization_id,source.location_id,source.resource_type)).fetchone()["total"]
                amount=choose_local_harvest(
                    LocalSourceView(source_id,source.location_id,source.resource_type,
                                    source.available_quantity),
                    source.location_id,owned,target_units=2)
            if amount:
                receipt=natural.harvest(source_id,job.organization_id,job.manager_id,
                    job.facility_id,day,amount,world.simulation_time)
                harvested+=receipt.quantity
            else:
                skipped_extraction+=1
        if paid_timed_harvest is not None:
            # Core already charged every resident for elapsed harvest intervals.
            # Prevent the daily checkpoint from charging that same time twice.
            already_elapsed=min(86400,int((world.simulation_time-care_started_at).total_seconds()))
        if strict_clock is not None:
            strict_clock.require_fully_charged_day(day, already_elapsed, world)
            needs = 0
        else:
            needs=household.advance_buyer_needs(
                world.world_id, day, world.simulation_time,
                already_elapsed_seconds=already_elapsed,
                resident_ids=(
                    tuple(sorted(person.character_id for person in people))
                    if study_food_invites is not None else None
                ),
            )
        # Eat individually purchased, locally retained food only after the
        # already elapsed day's hunger has been accounted for, but before
        # today's employment offer. Otherwise the same daily hunger tick
        # immediately cancels the nutritional relief before the work choice.
        offers = rejected_offers = prework_offer_decisions = 0
        if prework_flour_listing:
            for job in jobs:
                if job.recipe.output_resource_type != "flour":
                    continue
                try:
                    if decide_adaptive(job, day, before_work=True) is not None:
                        offers += 1
                        prework_offer_decisions += 1
                except ValueError:
                    rejected_offers += 1
        before_prework_flour=flour_supply_snapshot(store,world.world_id)
        paid_food_step_started_at=world.simulation_time
        early_market_outcomes: Counter[str] = Counter()
        morning_buyers = sorted(invited_food_buyers)
        nutrition_prework = (
            nutrition_readiness_snapshot(
                store,world.world_id,
                [self_directed._request(world.world_id,cid,day) for cid in morning_buyers],
                {job.worker_id for job in jobs},
            ) if nutrition_readiness_audit else None
        )
        opening_paid_flour = (
            sum(self_directed._request(world.world_id, cid, day).owned_paid_flour
                for cid in morning_buyers)
            if paid_morning_care else None
        )
        early_market_purchases=(self_directed.run_prework_paid_market(
            world.world_id,day,world.simulation_time,
            morning_buyers, observe=lambda outcome: early_market_outcomes.update((outcome,)))
            if prework_paid_market else None)
        if paid_morning_care:
            paid_morning_meals=self_directed.run_morning_paid_meals(
                world.world_id,day,world.simulation_time,
                morning_buyers,
                world=world if paid_food_world_time else None,
                clock_audit=clock_audit)
        else:
            paid_morning_meals=0
        paid_food_step_elapsed_seconds=int((world.simulation_time-paid_food_step_started_at).total_seconds())
        paid_postmeal_sleep=0
        if paid_food_postmeal_rest and recovery is not None:
            # Consent and paid food receipt are individually verified by the
            # recovery authority; this loop creates no sleep outcome directly.
            with store._connect() as c:
                actual_eaters=[row['buyer_character_id'] for row in c.execute(
                    """SELECT buyer_character_id FROM household_food_consumption
                       WHERE world_id=? AND local_day=? AND resource_type='flour'
                       ORDER BY buyer_character_id""",
                    (world.world_id,day)).fetchall()]
            for eater in actual_eaters:
                paid_postmeal_sleep+=recovery.rest_after_paid_meal(
                    world,day,eater,clock_audit=clock_audit)
        if day==workforce_departure_day:
            # Paired exogenous departure, never an invented decision by a resident.
            # The authoritative service releases the public job and preserves wages.
            leaving=jobs[0]
            labor_engine=EmploymentEngine(store,EconomicEngine(store))
            current=labor_engine.get_contract(leaving.contract_id)
            if current is not None and current.status.value=='active':
                labor_engine.terminate(current.contract_id,leaving.worker_id,
                    world.simulation_time)
                voluntary_departures=1
        persons=[store.load_character(f"resident-{i:03d}") for i in range(12)]
        prework_capacity=workforce_snapshot(persons,jobs)
        ready_before_work = (clock_audit.count_ready(clock_audit.snapshot())
            if clock_audit else None)
        flour_before_labor = produced_flour_stacks() if afternoon_fresh_flour_only else set()
        work_audit = WorkFoodPipelineAudit(store, world.world_id) if work_food_pipeline_audit else None
        labor=work_opportunities(store,world,persons,jobs,day=day,
            individual_work=individual_work_and_harvest,
            work_provider=resident_provider,discipline=discipline,
            paid_work_commitment=paid_work_commitment,
            livelihood_planner=livelihood_planner,
            manager_pay=management, work_audit=work_audit)
        fresh_flour_stacks = (
            produced_flour_stacks() - flour_before_labor if afternoon_fresh_flour_only else None
        )
        postpayroll_flour = None
        if postpayroll_paid_market:
            postpayroll_flour = flour_supply_snapshot(store, world.world_id)
            early_market_purchases = self_directed.run_prework_paid_market(
                world.world_id, day, world.simulation_time, morning_buyers,
                observe=lambda outcome: early_market_outcomes.update((outcome,)),
            )
        if early_market_purchases is not None and (
            sum(early_market_outcomes.values()) != len(morning_buyers)
            or early_market_outcomes["bought"] != early_market_purchases.fulfilled
        ):
            raise AssertionError("Early market decisions must reconcile with household outcomes.")
        if recruitment is not None:
            old_workers={job.worker_id for job in jobs}
            recruiting=recruitment.run_day(world,persons,jobs,
                discipline=discipline,day=day,horizon=days)
            jobs=recruiting.workplaces
            for job in jobs:
                if job.worker_id not in old_workers:
                    # A newly employed resident can announce local needs
                    # in their own name. No private funds are publicly leaked.
                    person=next(p for p in persons if p.character_id==job.worker_id)
                    household.post_notice(world_id=world.world_id,
                        buyer_id=person.character_id,
                        location_id=person.body.location_id,
                        resource_type=job.recipe.output_resource_type,
                        max_price_minor=125)
        else:
            recruiting=None
        afternoon_flour_offer_decisions = 0
        for job in jobs:
            if adaptive:
                flour_retailer = job.recipe.output_resource_type == "flour"
                if flour_retailer and prework_flour_listing and not keep_afternoon_flour_listing:
                    continue
                try:
                    result = decide_adaptive(
                        job, day, fresh_stack_ids=fresh_flour_stacks if flour_retailer else None,
                    )
                    if isinstance(result, ProductionContinuity):
                        crisis_actions.append({"day":day+1,
                            "organization_id":job.organization_id,
                            "manager_paused":result.manager_paused,
                            "revision":result.revision})
                    elif result is not None:
                        offers += 1
                        afternoon_flour_offer_decisions += int(flour_retailer)
                except ValueError:
                    rejected_offers += 1
                continue
            # Only the produced output type, never hidden buyer accounts.
            with store._connect() as c:
                stock=c.execute("""SELECT stack_id,stack_json FROM organization_resources
                    WHERE organization_id=? AND resource_type=? ORDER BY rowid DESC LIMIT 1""",
                    (job.organization_id,job.recipe.output_resource_type)).fetchone()
            if stock and labor["orders_completed"]>0:
                from app.domain.organization import OrganizationResourceStack
                available=OrganizationResourceStack.model_validate_json(stock["stack_json"])
                if available.quantity>0:
                    try:
                        market.post_offer(job.organization_id,job.manager_id,
                            available.stack_id,available.quantity,95,world.simulation_time,
                            idempotency_key=f"renewable:{day}:{job.organization_id}")
                        offers+=1
                    except ValueError:
                        # Existing offers can reserve an entire stack. A failure
                        # is visible, never converted into a successful sale.
                        pass
        after_listing_flour=flour_supply_snapshot(store,world.world_id)
        purchase_reachability=(food_purchase_reachability([
            self_directed._request(world.world_id,cid,day)
            for cid in sorted(
                invited_food_buyers if study_food_invites is not None
                else {job.worker_id for job in jobs} |
                    ({job.manager_id for job in jobs} if coordinated_labor_market else set())
            )])
            if self_directed is not None else None)
        if self_directed is not None:
            buyers=[cid for cid in afternoon_buyers(
                jobs, afternoon_purchase_order,
                include_managers=coordinated_labor_market,
            ) if cid in invited_food_buyers]
            bought=self_directed.run_day(
                world.world_id,day,world.simulation_time,buyers,
                retain_paid_food=paid_morning_care,
                actor_order='provided' if afternoon_purchase_order=='workers-first' else 'sorted',
            )
            afternoon_people = sorted(invited_food_buyers)
            nutrition_afternoon = (
                nutrition_readiness_snapshot(
                    store,world.world_id,
                    [self_directed._request(world.world_id,cid,day) for cid in afternoon_people],
                    {job.worker_id for job in jobs},
                ) if nutrition_readiness_audit else None
            )
            afternoon_started_at = world.simulation_time
            paid_afternoon_meals = (
                self_directed.run_afternoon_paid_meals(
                    world.world_id,day,afternoon_people,world=world,
                    clock_audit=clock_audit
                ) if afternoon_paid_meals else 0
            )
            afternoon_meal_elapsed_seconds = int(
                (world.simulation_time-afternoon_started_at).total_seconds()
            )
            eaten=household.consumed_by_type(world.world_id).get("flour:units",0)-consumed_at_day_start
        else:
            nutrition_afternoon = None
            paid_afternoon_meals = 0
            afternoon_meal_elapsed_seconds = 0
            bought=household.fill_day(world.world_id,day,world.simulation_time)
            eaten=sum(household.consume_owned_flour(world.world_id,job.worker_id,day,
                       world.simulation_time) for job in jobs)
        afternoon_paid_role_counts = (
            summarize_purchase_roles(store, world.world_id, day, jobs)
            if afternoon_purchase_role_audit else None
        )
        if afternoon_paid_role_counts is not None and (
            afternoon_paid_role_counts["total"] != bought.fulfilled
        ):
            raise AssertionError("Completed afternoon purchases must match real role-group receipts.")
        after_household_flour=flour_supply_snapshot(store,world.world_id)
        snap=audit(store,world.world_id)
        public_remaining=snap["public_provisions_remaining"]
        if any(available<0 or available>public_previous.get(key,0)
               for key,available in public_remaining.items()):
            raise AssertionError("Finite public provisions increased during the run.")
        public_eaten=sum(public_previous.get(key,0)-public_remaining.get(key,0)
                         for key in public_previous)
        if public_eaten!=care.ate:
            raise AssertionError("Every public food debit needs a real eating action.")
        public_previous=dict(public_remaining)
        if snap["total_account_balance_minor"]!=opened["total_account_balance_minor"]:
            raise AssertionError("Renewable trial minted or destroyed money.")
        material=_material_inventory(store,world.world_id)
        harvested_by_type={}
        for _,sid in sources:
            totals=natural.audit_source(sid)
            key=f"{totals['resource_type']}:{totals['unit']}"
            harvested_by_type[key]=harvested_by_type.get(key,0)+totals["harvested_quantity"]
        consumed=household.consumed_by_type(world.world_id)
        for key in set(initial_material)|set(material)|set(harvested_by_type)|set(snap["production_delta_by_type"])|set(consumed):
            expected=(initial_material.get(key,0)+harvested_by_type.get(key,0)
                +snap["production_delta_by_type"].get(key,0)-consumed.get(key,0))
            if material.get(key,0)!=expected:
                raise AssertionError(f"Physical conservation failed for {key}")
        closing_requests = (
            [self_directed._request(world.world_id, cid, day) for cid in sorted(
                {person for job in jobs for person in (job.manager_id, job.worker_id)}
                | (set(morning_buyers) if paid_morning_care else set())
            )]
            if self_directed is not None else []
        )
        active_buyers = {person for job in jobs for person in (job.manager_id, job.worker_id)}
        active_requests = [request for request in closing_requests
                           if request.character_id in active_buyers]
        closing_paid_flour = (
            sum(request.owned_paid_flour for request in closing_requests)
            if paid_morning_care else None
        )
        food_reserve_units = (
            sum(request.owned_paid_flour for request in active_requests)
            if household_food_reserve_days else 0
        )
        access = classify_food_access(
            active_requests, protected_cash_minor=household_protected_cash_minor,
        )
        if experience is not None:
            recorded_experiences+=experience.record_day(
                world.world_id,day,world.simulation_time,
                sorted({cid for job in jobs for cid in (job.worker_id,job.manager_id)}))
        if firm_history is not None:
            closes=[firm_history.close(world.world_id,job.organization_id,day)
                    for job in jobs]
            firm_closes.append({"day":day+1,
                "firms":[close.model_dump(mode="json") for close in closes]})
        # The H6 control continues observing all twelve bodies, including
        # residents not invited to a purchase decision. Receipts, not offers,
        # determine the meal count; no one gets a cash or food grant here.
        closing_population = [store.load_character(f"resident-{i:03d}")
                              for i in range(12)]
        if any(person is None for person in closing_population):
            raise AssertionError("Every resident must have a persisted body.")
        with store._connect() as c:
            paid_eaters_12 = int(c.execute(
                """SELECT COUNT(DISTINCT buyer_character_id) AS n
                   FROM household_food_consumption
                   WHERE world_id=? AND local_day=? AND resource_type='flour'""",
                (world.world_id, day),
            ).fetchone()["n"])
        daily.append({"day":day+1,"renewed":regenerated,"harvested":harvested,
                       "timed_harvest_actions":harvest_actions,
                       "harvest_wages_paid_minor":harvest_wages_minor,
                       "harvest_worker_refusals":harvest_worker_refusals,
                       "harvest_manager_refusals":harvest_manager_refusals,
                       "harvest_core_denials":harvest_domain_denials,
                       "harvest_schedule_denials":harvest_schedule_denials,
                       "harvest_source_unavailable":harvest_source_unavailable,
                       "harvest_service_offers":harvest_offers,
                       "harvest_service_worker_acceptances":harvest_worker_acceptances,
                      "invited_food_buyers":len(invited_food_buyers),
                      "observed_residents":len(closing_population),
                      "severe_hunger_residents_12":sum(
                          person.body.hunger > 0.9 for person in closing_population),
                      "paid_eaters_12":paid_eaters_12,
                       "harvest_feasibility": (
                           own_harvest.audit.summarize_day(world.world_id,day)
                           if own_harvest is not None and own_harvest.audit is not None
                           else None),
                       "flour_supply_phases":{"before_prework":before_prework_flour,
                           "after_listing":after_listing_flour,
                           "after_household_market":after_household_flour},
                      "purchase_reachability":purchase_reachability,
                      "prework_market_outcomes": dict(early_market_outcomes) if prework_paid_market else None,
                      "postpayroll_market_outcomes": dict(early_market_outcomes) if postpayroll_paid_market else None,
                      "postpayroll_flour_supply": postpayroll_flour,
                      "prework_capacity":prework_capacity,
                      "care_clock": (clock_audit.summary(
                          ready_at_start=care_start_ready,
                          ready_after_recovery=ready_after_recovery,
                          ready_before_work=ready_before_work)
                          if clock_audit else None),
                      "work_food_feasibility":work_audit.summary() if work_audit else None,
                      "food_reserve_units":food_reserve_units,
                      "opening_carried_paid_flour_units": opening_paid_flour,
                      "closing_carried_paid_flour_units": closing_paid_flour,
                      "prework_offer_decisions": prework_offer_decisions,
                      "afternoon_flour_offer_decisions": afternoon_flour_offer_decisions,
                      "afternoon_paid_purchase_roles": afternoon_paid_role_counts,
                      "household_access":access,
                      "skipped_extraction":skipped_extraction,
                      "personal_sleep_actions":care.slept,
                      "personal_public_meals":care.ate,
                      "paid_morning_meals":paid_morning_meals,
                      "paid_afternoon_meals":paid_afternoon_meals,
                      "afternoon_meal_elapsed_seconds":afternoon_meal_elapsed_seconds,
                      "nutrition_readiness": (
                          {"before_morning_market":nutrition_prework,
                           "after_afternoon_market":nutrition_afternoon}
                          if nutrition_readiness_audit else None
                      ),
                      "prework_paid_orders": early_market_purchases.fulfilled if prework_paid_market else 0,
                      "prework_paid_revenue_minor": early_market_purchases.spent_minor if prework_paid_market else 0,
                      "postpayroll_paid_orders": early_market_purchases.fulfilled if postpayroll_paid_market else 0,
                      "postpayroll_paid_revenue_minor": early_market_purchases.spent_minor if postpayroll_paid_market else 0,
                      "paid_postmeal_sleep_actions":paid_postmeal_sleep,
                      "paid_food_step_elapsed_seconds":paid_food_step_elapsed_seconds,
                      "rest_refusals":care.declined,
                      "rejected_rest_actions":care.rejected,
                      "rejected_offers":rejected_offers,
                      "work_completed":labor["orders_completed"],
                      "paid_manager_services":labor["paid_manager_services"],
                      "unpaid_manager_services":labor["unpaid_manager_services"],
                      "local_vacancy_applications":recruiting.applications if recruiting else 0,
                      "local_rehires":recruiting.hires if recruiting else 0,
                      "voluntary_departures":voluntary_departures,
                      "voluntary_work_declines":labor["voluntary_work_declines"],
                      "work_opportunities_issued":labor["work_opportunities_issued"],
                      "work_refusal_physiology":labor["work_refusal_physiology"],
                      "work_refusal_other":labor["work_refusal_other"],
                      "work_choices_reinforced_by_pay": labor["work_choices_reinforced_by_pay"],
                      "reinforced_work_committed": labor["reinforced_work_committed"],
                      "livelihood_plan_counts": (
                          livelihood_planner.day_counts(day)
                          if livelihood_planner is not None else None),
                      "livelihood_work_overrides": labor["livelihood_work_overrides"],
                      "livelihood_work_committed": labor["livelihood_work_committed"],
                      "production_unavailable":labor["production_unavailable"],
                      "insufficient_treasury":labor["insufficient_treasury"],
                      "disciplinary_warnings":labor["disciplinary_warnings"],
                      "disciplinary_dismissals":labor["disciplinary_dismissals"],
                      "excused_absences":labor["excused_absences"],
                      "paid_orders":bought.fulfilled+(early_market_purchases.fulfilled if early_market_purchases else 0),
                      "flour_eaten":eaten,
                      "fulfilled_revenue_minor":bought.spent_minor+(early_market_purchases.spent_minor if early_market_purchases else 0),
                      "unfulfilled_household_orders":bought.unfulfilled,
                      "new_offers":offers,"need_updates":needs})
        if strict_clock is not None:
            strict_clock.checkpoint(day, "end", world)
    strict_certificate = strict_clock.certify(world) if strict_clock is not None else None
    access_summary=summarize_access_days(daily)
    final=audit(store,world.world_id)
    source_audits=[natural.audit_source(sid) for _,sid in sources]
    # Observer-only maximum throughput; it is not provider knowledge or a
    # guarantee that consent, health, treasury or sale opportunities exist.
    food_jobs=[job for job in jobs if job.recipe.output_resource_type=='flour']
    initial_grain=int(initial_material.get('grain:units',0))
    grain_sources=[source for source in source_audits if source['resource_type']=='grain']
    potential_grain=(initial_grain+sum(source['opening_quantity'] for source in grain_sources)
                     +len(grain_sources)*regeneration_per_day*max(0,days-1))
    capacity_per_day=sum(job.recipe.output_quantity for job in food_jobs)
    consumers=len({cid for job in jobs for cid in (job.worker_id,job.manager_id)})
    grain_per_portion=food_jobs[0].recipe.inputs[0].quantity//food_jobs[0].recipe.output_quantity
    if any(job.recipe.inputs[0].quantity != grain_per_portion*job.recipe.output_quantity for job in food_jobs):
        raise AssertionError("Food recipe cannot have mismatched material nutrient accounting.")
    relief=float(world.properties.get("paid_flour_hunger_relief",0.55))
    from app.simulation.needs import NeedsEngine
    daily_hunger=24*NeedsEngine().rates.hunger_per_hour
    min_portions=ceil(round(daily_hunger / relief,10))
    needed_portions=consumers*min_portions
    food_livelihood_bounds={
        'daily_consumers':consumers,
        'invited_paid_food_buyers':len(invited_food_buyers),
        'daily_hunger_gain':daily_hunger,
        'hunger_relief_per_meal':relief,
        'minimum_portions_per_person_day':min_portions,
        'daily_required_portions':needed_portions,
        'daily_flour_work_capacity':capacity_per_day,
        'daily_grain_regeneration_units':len(grain_sources)*regeneration_per_day,
        'daily_grain_needed_at_full_work':sum(job.recipe.inputs[0].quantity for job in food_jobs),
        'grain_per_food_portion':grain_per_portion,
        'theoretical_period_flour_max':min(capacity_per_day*days,potential_grain//grain_per_portion)
            +opening_flour_per_mill*len(food_jobs),
        'physically_sufficient_throughput_if_all_choose_to_act':(
            min_portions == 1  # Existing authority allows one paid meal/person/day.
            and capacity_per_day >= needed_portions
            and len(grain_sources)*regeneration_per_day >= grain_per_portion*needed_portions),
    }
    balances=[enterprise_cash_bridge(market,job.organization_id) for job in jobs]
    harvest_committed_stages = (
        committed_economic_stages(store, world.world_id)
        if timed_harvest_fee_minor is not None else None
    )
    report={
        "pre_offer_matching": paired_pre_offer,
        "harvest_committed_economic_stages": harvest_committed_stages,
        "protocol":"ACE finite renewable input and paid household demand v1",
        "seed":seed,"days":days,"adaptive":adaptive,
        "food_capacity_profile":food_capacity_profile,
        "study_food_invites":study_food_invites,
        "timed_harvest_fee_minor":timed_harvest_fee_minor,
        "timed_harvest_research_status":(
            "engineering_only_pending_biology_research_protocol_signoff"
            if timed_harvest_fee_minor is not None else None
        ),
        "invited_paid_food_buyers":len(invited_food_buyers),
        "resident_population":12,
        "food_livelihood_bounds":food_livelihood_bounds,
        "adaptive_initial_price_minor":adaptive_initial_price_minor,
        "afternoon_purchase_order": afternoon_purchase_order,
        "afternoon_purchase_role_audit": afternoon_purchase_role_audit,
        "adaptive_flour_price_minor":adaptive_flour_price_minor,
        "opening_flour_per_mill": opening_flour_per_mill,
        "opening_wallet_minor": opening_wallet_minor,
        "opening_wallet_transfer_minor": opening_wallet_transfer_minor,
        "firm_cash_discipline":firm_cash_discipline,
        "firm_crisis_management":firm_crisis_management,
        "firm_crisis_actions":crisis_actions,
        "firm_cash_history":firm_closes,
        "enterprise_provider_mode":"injected" if enterprise_provider is not None else "deterministic",
        "enterprise_provider_calls":int(getattr(enterprise_provider,"calls",0) or 0),
        "enterprise_provider_tokens":int(getattr(enterprise_provider,"total_tokens",0) or 0),
        "resident_provider_mode":"injected" if resident_provider is not None else "deterministic",
        "resident_experiences_recorded":recorded_experiences,
        "food_shortage_learning": (
            {"observations_recorded": food_access_experience.observations_recorded,
             "anticipatory_purchases": food_access_experience.anticipatory_purchases}
            if food_access_experience is not None else None
        ),
        "resident_provider_calls":int(getattr(resident_provider,"calls",0) or 0),
        "resident_provider_tokens":int(getattr(resident_provider,"total_tokens",0) or 0),
        "resident_provider_accepted":dict(getattr(resident_provider,"accepted",{})),
        "resident_provider_fallbacks":dict(getattr(resident_provider,"fallbacks",{})),
        "household_access_summary":access_summary,
        "wage_food_circulation":(summarize_circulation(daily)
            if individual_households else None),
        "physiology_supply_chain":summarize_physiology_supply(daily),
        "work_food_pipeline":summarize_work_food_pipeline(daily) if work_food_pipeline_audit else None,
        "nutrition_readiness":summarize_nutrition_readiness(daily) if nutrition_readiness_audit else None,
        "care_clock_summary":summarize_care_clock(daily) if care_clock_audit else None,
        "flour_supply_phase_summary":summarize_flour_supply_phases(daily),
        "individual_households":individual_households,
        "individual_work_and_harvest":individual_work_and_harvest,
        "learn_paid_work": learn_paid_work,
        "learn_livelihood_plans": learn_livelihood_plans,
        "harvest_feasibility_audit": harvest_feasibility_audit,
        "work_food_pipeline_audit": work_food_pipeline_audit,
        "nutrition_readiness_audit": nutrition_readiness_audit,
        "care_clock_audit": care_clock_audit,
        "harvest_reserve_batches": harvest_reserve_batches,
        "harvest_target_per_local_source_units": 2 * harvest_reserve_batches,
        "recovery_order": recovery_order,
        "enforce_attendance":enforce_attendance,
        "individual_recovery":individual_recovery,
        "sequential_care":sequential_care,
        "paid_morning_care":paid_morning_care,
        "paid_food_world_time":paid_food_world_time,
        "paid_food_postmeal_rest":paid_food_postmeal_rest,
        "afternoon_paid_meals":afternoon_paid_meals,
        "prework_paid_market":prework_paid_market,
        "prework_flour_listing":prework_flour_listing,
        "keep_afternoon_flour_listing": keep_afternoon_flour_listing,
        "afternoon_fresh_flour_only": afternoon_fresh_flour_only,
        "postpayroll_paid_market":postpayroll_paid_market,
        "household_food_reserve_days":household_food_reserve_days,
        "household_protected_cash_minor":household_protected_cash_minor,
        "initial_fatigue":initial_fatigue,
        "finite_community_food":finite_community_food,
        "community_meals_per_location":community_meals_per_location,
        "coordinated_labor_market":coordinated_labor_market,
        "workforce_departure_day":workforce_departure_day,
        "opening_public_provisions":public_opening,
        "closing_public_provisions":final["public_provisions_remaining"],
        "regeneration_per_day":regeneration_per_day,
        "funding_during_run_minor":0,
        "opening_world_cash_minor":opened["total_account_balance_minor"],
        "closing_world_cash_minor":final["total_account_balance_minor"],
        "money_conserved":opened["total_account_balance_minor"]==final["total_account_balance_minor"],
        "daily":daily,"sources":source_audits,
        "enterprise_cash_bridges":[b.model_dump(mode="json") for b in balances],
        "opening_materials":initial_material,"closing_materials":_material_inventory(store,world.world_id),
        "production_delta_by_type":final["production_delta_by_type"],
        "consumed_by_type":household.consumed_by_type(world.world_id),
        "limitations":[
            "Adaptive policy is deterministic and observes only own local stock, treasury and public local demand.",
            "Attendance and household notice fulfillment remain scenario-managed, not fully autonomous behavior.",
            "Natural growth is a bounded scenario parameter, not emergent climate or ecology.",
            "Harvesting transfers public regenerative deposits without an attributed wage; harvested stock has unknown economic cost.",
            "Six-firm invitation fixture is only pre-integration economics: time-bearing paid harvest and preregistered 30-day arms remain blocked on #95/#97.",
            "Household purchases and daily needs are deterministic scenario policies, not freely planned individual cognition.",
            "The experiment has initial company capital and endowments; no claim of zero-capital or profitable sustainability.",
            "Work uses ordinary validated contracts and simulation actions. Enterprise decisions may optionally use a bounded replaceable proposal provider; deterministic mode never calls an API.",
        ],
    }
    if strict_certificate is not None:
        report["strict_persisted_clock"] = strict_certificate
    (output/"renewable-report.json").write_text(
        json.dumps(report,sort_keys=True,indent=2,ensure_ascii=False),encoding="utf-8")
    return report


def main():
    parser=argparse.ArgumentParser(description="Offline bounded renewable ACE economy")
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--seed",type=int,default=77)
    parser.add_argument("--days",type=int,default=30)
    parser.add_argument("--strict-persisted-clock",action="store_true",
                        help="Reject missing persisted UTC days instead of padding")
    parser.add_argument("--timed-harvest-fee-minor",type=int,choices=(0,20))
    parser.add_argument("--adaptive",action="store_true")
    parser.add_argument("--enterprise-provider",choices=("deterministic","routerai"),default="deterministic")
    parser.add_argument("--resident-provider",choices=("deterministic","routerai"),default="deterministic")
    parser.add_argument("--resident-llm-max-calls",type=int,default=6)
    parser.add_argument("--llm-model",default="qwen/qwen3-30b-a3b-instruct-2507")
    parser.add_argument("--llm-max-calls",type=int,default=6)
    parser.add_argument("--adaptive-initial-price-minor",type=int,default=95)
    parser.add_argument("--firm-cash-discipline",action="store_true")
    parser.add_argument("--firm-crisis-management",action="store_true")
    parser.add_argument("--individual-households",action="store_true")
    parser.add_argument("--individual-work-and-harvest",action="store_true")
    parser.add_argument("--learn-paid-work", action="store_true")
    parser.add_argument("--learn-livelihood-plans", action="store_true")
    parser.add_argument("--audit-harvest-feasibility", action="store_true")
    parser.add_argument("--harvest-reserve-batches", type=int, default=1)
    parser.add_argument("--recovery-order", choices=("sorted", "workers-first"), default="sorted")
    parser.add_argument("--enforce-attendance",action="store_true")
    parser.add_argument("--individual-recovery",action="store_true")
    parser.add_argument("--sequential-care",action="store_true")
    parser.add_argument("--paid-morning-care",action="store_true")
    parser.add_argument("--prework-flour-listing", action="store_true")
    parser.add_argument("--keep-afternoon-flour-listing", action="store_true")
    parser.add_argument("--afternoon-fresh-flour-only", action="store_true")
    parser.add_argument("--paid-food-world-time",action="store_true")
    parser.add_argument("--paid-food-postmeal-rest",action="store_true")
    early_market = parser.add_mutually_exclusive_group()
    early_market.add_argument("--prework-paid-market", action="store_true")
    early_market.add_argument("--postpayroll-paid-market", action="store_true")
    parser.add_argument("--learn-local-food-shortages", action="store_true")
    parser.add_argument("--household-food-reserve-days",type=int,default=0)
    parser.add_argument("--household-protected-cash-minor",type=int,default=0)
    parser.add_argument("--initial-fatigue",action="store_true")
    parser.add_argument("--finite-community-food",action="store_true")
    parser.add_argument("--community-meals-per-location",type=int,default=24)
    parser.add_argument("--coordinated-labor-market",action="store_true")
    parser.add_argument("--workforce-departure-day",type=int)
    parser.add_argument("--regeneration-per-day",type=int,default=2)
    parser.add_argument("--study-food-invites",type=int,choices=(6,12),
                        help="Opt-in six-firm local food fixture: invite 6 or all 12 residents")
    args=parser.parse_args()
    external_provider=None
    if args.enterprise_provider=="routerai":
        if not args.adaptive:
            parser.error("--enterprise-provider routerai requires --adaptive")
        if not 1<=args.llm_max_calls<=30:
            parser.error("--llm-max-calls must be between 1 and 30")
        from app.simulation.openrouter_provider import RouterAIEnterpriseProvider
        external_provider=RouterAIEnterpriseProvider(model=args.llm_model,
            max_calls=args.llm_max_calls,max_total_tokens=20000,
            max_output_tokens=768,max_format_retries=0,
            enable_reasoning=False,preserve_reasoning=False)
    personal_provider=None
    if args.resident_provider=="routerai":
        if not (args.individual_work_and_harvest and args.individual_households and args.individual_recovery):
            parser.error("LLM residents need individual work, household and recovery modes")
        if not 1<=args.resident_llm_max_calls<=30:
            parser.error("--resident-llm-max-calls must be between 1 and 30")
        from app.simulation.llm_resident_provider import RouterAIResidentProvider
        personal_provider=RouterAIResidentProvider(model=args.llm_model,
            max_calls=args.resident_llm_max_calls,max_total_tokens=20000,
            max_output_tokens=768)
    report=renewable_trial(output=args.output,seed=args.seed,days=args.days,
        adaptive=args.adaptive,regeneration_per_day=args.regeneration_per_day,
        adaptive_initial_price_minor=args.adaptive_initial_price_minor,
        firm_cash_discipline=args.firm_cash_discipline,
        firm_crisis_management=args.firm_crisis_management,
        enterprise_provider=external_provider,
        resident_provider=personal_provider,
        individual_households=args.individual_households,
        individual_work_and_harvest=args.individual_work_and_harvest,
        learn_paid_work=args.learn_paid_work,
        learn_livelihood_plans=args.learn_livelihood_plans,
        harvest_feasibility_audit=args.audit_harvest_feasibility,
        harvest_reserve_batches=args.harvest_reserve_batches,
        recovery_order=args.recovery_order,
        enforce_attendance=args.enforce_attendance,
        individual_recovery=args.individual_recovery,
        sequential_care=args.sequential_care,
        paid_morning_care=args.paid_morning_care,
        paid_food_world_time=args.paid_food_world_time,
        paid_food_postmeal_rest=args.paid_food_postmeal_rest,
        prework_paid_market=args.prework_paid_market,
        learn_local_food_shortages=args.learn_local_food_shortages,
        prework_flour_listing=args.prework_flour_listing,
        keep_afternoon_flour_listing=args.keep_afternoon_flour_listing,
        afternoon_fresh_flour_only=args.afternoon_fresh_flour_only,
        postpayroll_paid_market=args.postpayroll_paid_market,
        household_food_reserve_days=args.household_food_reserve_days,
        household_protected_cash_minor=args.household_protected_cash_minor,
        initial_fatigue=args.initial_fatigue,
        finite_community_food=args.finite_community_food,
        community_meals_per_location=args.community_meals_per_location,
        coordinated_labor_market=args.coordinated_labor_market,
        workforce_departure_day=args.workforce_departure_day,
        study_food_invites=args.study_food_invites,
        timed_harvest_fee_minor=args.timed_harvest_fee_minor,
        strict_persisted_clock=args.strict_persisted_clock)
    print(json.dumps({"seed":report["seed"],"days":report["days"],
        "paid_orders":sum(d["paid_orders"] for d in report["daily"]),
        "work_completed":sum(d["work_completed"] for d in report["daily"]),
        "money_conserved":report["money_conserved"],
        "unfulfilled_orders":sum(d["unfulfilled_household_orders"] for d in report["daily"]),
        "skipped_extraction":sum(d["skipped_extraction"] for d in report["daily"]),
        "regeneration_per_day":report["regeneration_per_day"],
        "adaptive":report["adaptive"],
        "enterprise_provider_mode":report["enterprise_provider_mode"],
        "enterprise_provider_calls":report["enterprise_provider_calls"],
        "enterprise_provider_tokens":report["enterprise_provider_tokens"],
        "resident_provider_mode":report["resident_provider_mode"],
        "resident_provider_calls":report["resident_provider_calls"],
        "resident_provider_tokens":report["resident_provider_tokens"],
        "resident_provider_fallbacks":report["resident_provider_fallbacks"],
        "adaptive_initial_price_minor":report["adaptive_initial_price_minor"],
        "firm_cash_discipline":report["firm_cash_discipline"],
        "firm_crisis_management":report["firm_crisis_management"],
        "firm_crisis_actions":len(report["firm_crisis_actions"]),
        "individual_work_and_harvest":report["individual_work_and_harvest"],
        "individual_households":report["individual_households"],
        "individual_recovery":report["individual_recovery"],
        "sequential_care":report["sequential_care"],
        "paid_morning_care":report["paid_morning_care"],
        "paid_food_world_time":report["paid_food_world_time"],
        "paid_food_postmeal_rest":report["paid_food_postmeal_rest"],
        "prework_paid_market":report["prework_paid_market"],
        "prework_paid_orders":sum(d["prework_paid_orders"] for d in report["daily"]),
        "household_food_reserve_days":report["household_food_reserve_days"],
        "household_protected_cash_minor":report["household_protected_cash_minor"],
        "food_reserve_units":report["daily"][-1]["food_reserve_units"],
        "paid_postmeal_sleep_actions":sum(d["paid_postmeal_sleep_actions"] for d in report["daily"]),
        "personal_sleep_actions":sum(d["personal_sleep_actions"] for d in report["daily"]),
        "personal_public_meals":sum(d["personal_public_meals"] for d in report["daily"]),
        "initial_fatigue":report["initial_fatigue"],
        "finite_community_food":report["finite_community_food"],
        "community_meals_per_location":report["community_meals_per_location"],
        "coordinated_labor_market":report["coordinated_labor_market"],
        "voluntary_departures":sum(d["voluntary_departures"] for d in report["daily"]),
        "manager_service_payments":sum(x["paid_manager_services"] for x in report["daily"]),
        "local_rehires":sum(x["local_rehires"] for x in report["daily"]),
        "voluntary_work_declines":sum(d["voluntary_work_declines"] for d in report["daily"]),
        "disciplinary_warnings":sum(d["disciplinary_warnings"] for d in report["daily"]),
        "disciplinary_dismissals":sum(d["disciplinary_dismissals"] for d in report["daily"]),
        "enforce_attendance":report["enforce_attendance"]},indent=2))


if __name__=="__main__":
    main()

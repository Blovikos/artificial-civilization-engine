"""#231 bounded offline B D30/D90 driver; no LLM, grants during run or science claim.

All fixture preferences are explicit, not autonomous mental decisions. Only
ResidentActivityLifecycleV1 commits any post-enrollment world transition.
No standalone edits to bodies, offers, cash, source stock or world clock.
"""
from __future__ import annotations

import argparse
from datetime import timedelta
import json
import re
from pathlib import Path

from app.domain.models import BodyState, CharacterState, Location, WorldObject, WorldState
from app.domain.production import ProductionRecipe, ResourceRequirement
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.b_livelihood_horizon_v1 import (
    enroll_b_horizon_90_v1, authoritative_b_horizon_end_v1,
)
from app.simulation.causal_time import V3_START_UTC
from app.simulation.core_b_time_coverage_v1 import certify_b_physical_time_v1
from app.simulation.core_b_physical_effect_v2 import enroll_b_physical_effect_v2
from app.simulation.core_b_physical_effect_verify_v2 import certify_b_physical_effect_v2
from app.simulation.economy import EconomicEngine
from app.simulation.employment import EmploymentEngine
from app.simulation.enterprise import EnterpriseEngine
from app.simulation.harvest_compensation import HarvestCompensationEngine
from app.simulation.renewable_resources import RenewableResourceEngine
from app.simulation.organizations import OrganizationEngine
from app.simulation.resident_activity_biology_v1 import BiologyPhysicalTimeAdapterV1
from app.simulation.resident_activity_economy_v1 import EconomyDueV1
from app.simulation.resident_activity_lifecycle import (
    ActivityBoundaryV1, ResidentActivityLifecycleV1,
    LIFECYCLE_PROPERTY, PHYSICAL_PROPERTY, RESOURCE_PROPERTY, DUE_PROPERTY,
)
from app.simulation.resident_livelihood_binding_v1 import (
    BiologyLivelihoodCompletionV1, BiologyLivelihoodResourcesV1,
)
from app.simulation.resident_livelihood_dispatcher_v1 import (
    ExplicitOfflineLivelihoodFixtureV1, ResidentLivelihoodDispatcherV1,
)


DRIVER_CONTRACT = "core.b_livelihood_offline_d30_d90.v1"
# Declared fixture endowments; finite/paid, not automatic daily replacement.
OPENING_TREASURY_MINOR = 2_500
OPENING_WALLET_MINOR = 100
OPENING_GRAIN_KG_PER_FIRM = 10
OPENING_FLOUR_UNITS_PER_FIRM = 2
FIRM_COUNT = 6


def open_b_livelihood_world_v1(
    db_path: Path, *, days: int, seed: int = 77,
    fatigued: bool = False, fault=None,
    test_opening_physical_assets: bool = False,
    retail_arm: str | None = None,
    grain_cycle: str | None = None,
    fee_arm: int | None = None,
    milling_arm: str | None = None,
    lean_stock: bool = False,
):
    """Build an audited six-firm/12-resident opening using owner APIs only."""
    if type(days) is not int or days not in (30, 90):
        raise ValueError("Only exactly 30 or 90 UTC-day B scenarios are supported")
    if type(seed) is not int or type(fatigued) is not bool:
        raise ValueError("Seed and fatigue must be explicit typed fixture inputs")
    if retail_arm is not None and (
        retail_arm not in ("withheld", "listed") or test_opening_physical_assets
    ):
        raise ValueError("Invalid paired retail arm or altered opening assets")
    if grain_cycle is not None and (
        grain_cycle not in ("finite", "renewing") or retail_arm != "listed"
    ):
        raise ValueError("Grain pair requires listed retail and a known cycle")
    if fee_arm is not None and (
        type(fee_arm) is not int or fee_arm not in (20, 100) or grain_cycle != "renewing"
    ):
        raise ValueError("Access pair requires renewing fields and fee 20 or 100")
    if milling_arm is not None and (
        milling_arm not in ("control", "specialized") or fee_arm != 100
    ):
        raise ValueError("Milling comparison requires explicit renewing fee 100")
    if type(lean_stock) is not bool or (lean_stock and milling_arm is None):
        raise ValueError("Lean stock requires a milling comparison")
    if db_path.exists():
        raise ValueError("Refuse to overwrite persisted B scenario or replay history")
    store = SQLiteStore(db_path)
    store.initialize()  # Existing persisted snapshot/event schema before owner services.
    world = WorldState(
        world_id=f"b-livelihood-s{seed}-d{days}-{'e015' if fatigued else 'e100'}",
        name="Explicit bounded B livelihood fixture",
        simulation_time=V3_START_UTC,
        locations={f"site-{i}": Location(
            location_id=f"site-{i}", name=f"Finite firm site {i}",
        ) for i in range(FIRM_COUNT)},
        properties={
            "core_b_offline_driver_v1": DRIVER_CONTRACT,
            "core_b_offline_scenario_v1": {
                "seed": seed, "days": days,
                "initial_condition": "fatigued" if fatigued else "rested",
            },
        },
    )
    if retail_arm is not None:
        world.world_id += f"-retail-v1-{retail_arm}"
        world.properties["core_b_offline_scenario_v1"]["retail_arm"] = retail_arm
    if grain_cycle is not None:
        from app.experiments.b_grain_cycle_v1 import configure_opening
        configure_opening(world, grain_cycle)
    if fee_arm is not None:
        world.world_id += f"-access-v1-{fee_arm}"
        world.properties["core_b_offline_scenario_v1"]["manager_fee_minor"] = fee_arm
    if milling_arm is not None:
        if lean_stock:
            world.world_id += "-lean"
        world.properties["core_b_offline_scenario_v1"]["lean_stock"] = lean_stock
        world.world_id += f"-milling-v1-{milling_arm}"
        world.properties["core_b_offline_scenario_v1"]["milling_arm"] = milling_arm
    # Negative/integration tests may opt into finite, explicit opening assets.
    # False for all D30/D90 scenarios: neither scientific cohort receives
    # free water or beds after enrollment.
    if type(test_opening_physical_assets) is not bool:
        raise ValueError("Physical test endowments flag must be a boolean")
    if test_opening_physical_assets:
        world.objects["test-bed-0"] = WorldObject(
            object_id="test-bed-0", name="Owned opening test bed",
            location_id="site-0", properties={
                "sleep_asset_type": "bed", "sleep_capacity_slots": 1,
                "sleep_access_policy": "public",
            })
        world.objects["test-water-0"] = WorldObject(
            object_id="test-water-0", name="Finite opening test water",
            location_id="site-0", properties={
                "consumable_type": "water",
                "water_quantity_ml": 250, "water_capacity_ml": 250,
                "water_portion_ml": 250, "water_duration_seconds": 60,
                "water_thirst_relief": 0.2,
                "water_origin_receipt": "signed-test-opening-water-250ml",
                "water_access_policy": "public",
            })
    store.save_world(world)
    people = []
    for i in range(12):
        person = CharacterState(
            world_id=world.world_id, character_id=f"resident-{i:03d}",
            name=f"Resident {i}", body=BodyState(
                location_id=f"site-{i % 6}", energy=0.15 if fatigued else 1.0,
            ),
            skills={"milling": 0.8},
        )
        if grain_cycle is not None:
            from app.domain.models import PhysicalConditionState
            person.body.weight_kg = 70.0
            person.body.physical_condition = PhysicalConditionState(
                skeletal_muscle_mass_kg=25.0, fat_mass_kg=15.0,
                strength_capacity=0.5, endurance_capacity=0.5)
        store.save_character(person)
        people.append(person)

    economy = EconomicEngine(store)
    employment = EmploymentEngine(store, economy)
    orgs = OrganizationEngine(store)
    enterprise = EnterpriseEngine(store)
    # Register owner-observable empty finite-source/service ledgers. This
    # creates schema only, never harvests or replenishes one resource.
    RenewableResourceEngine(store)
    HarvestCompensationEngine(store)
    opening_source = economy.create_system_account(
        world.world_id, "explicit-opening-endowments", "RUB",
    )
    for person in people:
        wallet = economy.create_wallet(world.world_id, person.character_id, "RUB")
        economy._transfer(
            world.world_id, opening_source.account_id, wallet.account_id,
            OPENING_WALLET_MINOR, f"b-opening-wallet:{person.character_id}",
            "system_funding", V3_START_UTC,
        )
    for i in range(FIRM_COUNT):
        # Both #267 arms rotate organizational authority by one site. No
        # resident moves. All physical work remains local to the applicant.
        manager = people[(i + 1) % FIRM_COUNT] if milling_arm else people[i]
        worker = people[i + FIRM_COUNT]
        site = worker.body.location_id
        org = orgs.create_organization(
            world.world_id, manager.character_id, f"Finite mill {i}",
            "RUB", occurred_at=V3_START_UTC,
        )
        from app.domain.organization import OrganizationRole
        orgs.add_member(
            org.organization_id, manager.character_id,
            worker.character_id, OrganizationRole.WORKER, V3_START_UTC,
        )
        facility = orgs.register_facility(
            org.organization_id, manager.character_id, site,
            f"Mill {i}", "mill", occurred_at=V3_START_UTC,
        )
        orgs.issue_resource(
            org.organization_id, manager.character_id, facility.facility_id,
            "grain", "Finite opening grain", OPENING_GRAIN_KG_PER_FIRM,
            "kg", "declared opening resource not regenerated", V3_START_UTC,
        )
        flour = orgs.issue_resource(
            org.organization_id, manager.character_id, facility.facility_id,
            "flour", "Finite opening flour", OPENING_FLOUR_UNITS_PER_FIRM,
            "units", "declared opening retail stock", V3_START_UTC,
        )
        enterprise.post_offer(
            org.organization_id, manager.character_id, flour.stack_id,
            OPENING_FLOUR_UNITS_PER_FIRM, 50, V3_START_UTC,
            idempotency_key=f"b-opening-offer:{i}",
        )
        economy._transfer(
            world.world_id, opening_source.account_id, org.treasury_account_id,
            OPENING_TREASURY_MINOR, f"b-opening-capital:{i}",
            "system_funding", V3_START_UTC,
        )
        def hire(applicant):
            job = employment.post_job(
                world, manager.character_id, org.treasury_account_id,
                f"Miller {i}", 3600, "RUB", required_skills={"milling": 0.5},
                employer_organization_id=org.organization_id,
                workplace_location_id=site,
            )
            application = employment.apply(
                world.world_id, applicant.character_id, job.job_id, V3_START_UTC,
            )
            return employment.decide_application(
                application.application_id, manager.character_id, True, V3_START_UTC,
            )

        contract = hire(worker)
        if milling_arm:
            orgs.add_member(org.organization_id, manager.character_id,
                            people[i].character_id, OrganizationRole.WORKER, V3_START_UTC)
            hire(people[i])
        if grain_cycle is not None:
            from app.experiments.b_grain_cycle_v1 import open_fields
            open_fields(store, world, org, facility, manager, worker, contract, grain_cycle)
        recipe = ProductionRecipe(
            recipe_id="flour" if retail_arm is None else "portion-mill-v1", name="Flour",
            inputs=[ResourceRequirement(resource_type="grain", quantity=10, unit="kg")],
            output_resource_type="flour", output_name="Flour",
            output_quantity=8, output_unit="kg" if retail_arm is None else "units",
            duration_seconds=100, required_facility_type="mill",
        )
        orgs.start_production(
            org.organization_id, manager.character_id, facility.facility_id,
            recipe, required_labor_seconds=100,
            idempotency_key=f"b-opening-order:{i}", occurred_at=V3_START_UTC,
        )

    physical = BiologyPhysicalTimeAdapterV1()
    resource = BiologyLivelihoodResourcesV1()
    due = EconomyDueV1(store)
    completion = BiologyLivelihoodCompletionV1(store, manager_fee_minor=fee_arm or 20)
    world.properties.update({
        LIFECYCLE_PROPERTY: 1,
        PHYSICAL_PROPERTY: physical.contract_version,
        RESOURCE_PROPERTY: resource.contract_version,
        DUE_PROPERTY: due.contract_version,
        "biology_finite_drink_contract": "biology.finite_drink.v1",
        "biology_owned_food_contract": "biology.owned_food_eat.v1",
        "core_resident_livelihood_dispatcher_v1": 1,
    })
    store.save_world(world)  # Allowed only before signed Core enrollment.
    core = ResidentActivityLifecycleV1(
        store, resource, physical, due, completion, fault=fault,
    )
    core.install_schema(world)
    if days == 90:
        enroll_b_horizon_90_v1(core, world, people)
    return store, world, people, core


def advance_b_days_v1(store, world, people, core, *, days: int, seed: int = 77,
                      fatigued: bool = False, source_sha: str = "unprovided"):
    """Complete exact UTC days with invited offline choices and owner receipts.

    A no-action day is a genuine positive physical interval; the policy never
    injects food, time, cash, energy, payroll or invented successful actions.
    """
    if (type(days) is not int or days not in (30, 90)
            or type(seed) is not int or type(fatigued) is not bool
            or world.simulation_time != V3_START_UTC):
        raise ValueError("Driver requires typed D30/D90 and fresh B UTC t0")
    initial_condition = "fatigued" if fatigued else "rested"
    if world.properties.get("core_b_offline_scenario_v1") != {
        "seed": seed, "days": days, "initial_condition": initial_condition,
    }:
        raise ValueError("Scenario provenance differs from signed opening world")
    if not isinstance(source_sha, str) or re.fullmatch(r"[0-9a-f]{40}", source_sha) is None:
        raise ValueError("Source SHA must be a full exact 40-hex code commit")
    expected_end = V3_START_UTC + timedelta(days=days)
    with store._connect() as c:
        c.execute("BEGIN")
        if authoritative_b_horizon_end_v1(c, world) != expected_end:
            raise ValueError("Driver horizon does not match enrolled world")
    if days == 30:
        # Explicit driver-only v2 opt-in at t0. Existing B30 fixture and
        # historical scenario remain unchanged until a driver is invoked.
        enroll_b_physical_effect_v2(core, world, people)
    dispatcher = ResidentLivelihoodDispatcherV1(core)
    target = V3_START_UTC + timedelta(days=days)
    while world.simulation_time < target:
        # Every invitation is an explicit offline fixture decision with
        # actor-private observation, never a scripted mandatory action.
        # An actor's own hunger can make owned-food preflight lawful;
        # do not request a completion while Biology says not hungry.
        for actor in sorted(people, key=lambda p: p.character_id):
            observation = dispatcher.observe(world, people, actor.character_id)
            preferences = (("eat", "work", "buy") if observation.own_hunger >= 0.4
                           else ("work", "buy"))
            dispatcher.invite(
                world, people, actor.character_id,
                ExplicitOfflineLivelihoodFixtureV1(preference=preferences),
            )
        request = ActivityBoundaryV1(
            world.world_id, f"b-offline:{world.simulation_tick}",
            world.simulation_time, world.simulation_tick, target,
        )
        core.advance_to_next_boundary(request, world, people)
    certified = certify_b_physical_time_v1(
        store, world.world_id, required_days=days,
    )
    effect_certified = certify_b_physical_effect_v2(
        store, world.world_id, required_days=days,
    )
    if world.simulation_time != target:
        raise RuntimeError("Authoritative B driver ended at wrong UTC horizon")
    if len(certified["complete_day_end_checkpoints"]) != days:
        raise RuntimeError("Incomplete day-end B evidence")
    if set(certified["charged_seconds_per_resident"].values()) != {days * 86400}:
        raise RuntimeError("Uncharged or double-charged resident physical time")

    # Read-only opening lineage counts. Research/Economist define scientific
    # denominators/joins; a Core witness alone is NOT a survival result.
    with store._connect() as c:
        c.execute("BEGIN")
        work = c.execute(
            "SELECT COUNT(*) FROM core_activity_paid_receipts_v1 WHERE world_id=?",
            (world.world_id,),
        ).fetchone()[0]
        purchases = c.execute(
            "SELECT COUNT(*) FROM enterprise_purchases WHERE world_id=?",
            (world.world_id,),
        ).fetchone()[0]
        eats = c.execute(
            "SELECT COUNT(*) FROM economy_b_eat_debits_v1 WHERE world_id=?",
            (world.world_id,),
        ).fetchone()[0]
    return {
        "driver_contract": DRIVER_CONTRACT,
        "world_id": world.world_id, "seed": seed,
        "initial_energy": 0.15 if fatigued else 1.0,
        "source_sha": source_sha, "declared_virtual_days": days,
        "actual_elapsed_seconds": days * 86400,
        "opening_endowments": {
            "firms": FIRM_COUNT, "wallet_minor_per_resident": OPENING_WALLET_MINOR,
            "firm_capital_minor": OPENING_TREASURY_MINOR,
            "grain_kg_per_firm": OPENING_GRAIN_KG_PER_FIRM,
            "retail_flour_units_per_firm": OPENING_FLOUR_UNITS_PER_FIRM,
            "opening_public_water_ml": 0, "opening_public_bed_slots": 0,
        },
        "work_receipts": work, "paid_purchases": purchases, "owned_food_debits": eats,
        "physical_certificate": certified,
        "physical_effect_certificate_v2": effect_certified,
        "scientific_claim": False,
        "economist_reporting_status": "owner_226_read_only_join_pending",
        "economist_bridge_request": {
            "world_id": world.world_id, "source_sha": source_sha,
            "scenario": {
                "family": "B", "version": "livelihood_b_v1",
                "initial_condition": initial_condition,
                "seed": seed, "days": days,
            },
            "report_contract": "economy.b_economic_truth_report.v1",
            "observer_provenance_status": "external_checkout_attestation_required",
        },
    }


def main():
    parser = argparse.ArgumentParser(description="Engineering-only signed B30/B90 offline driver")
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--days", type=int, choices=(30, 90), required=True)
    parser.add_argument("--seed", type=int, default=77)
    parser.add_argument("--fatigued", action="store_true")
    parser.add_argument("--source-sha", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    store, world, people, core = open_b_livelihood_world_v1(
        args.db, days=args.days, seed=args.seed, fatigued=args.fatigued,
    )
    report = advance_b_days_v1(
        store, world, people, core, days=args.days, seed=args.seed,
        fatigued=args.fatigued, source_sha=args.source_sha,
    )
    if args.output.exists():
        raise ValueError("Refuse to replace existing source-specific report")
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()

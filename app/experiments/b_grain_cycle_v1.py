"""Finite versus daily renewing plots in the opt-in B retail fixture."""
from datetime import timedelta

from app.domain.models import WorldObject
from app.domain.organization import OrganizationProductionOrder, OrganizationResourceStack
from app.simulation.causal_time import V3_START_UTC
from app.simulation.harvest_compensation import HarvestCompensationEngine
from app.simulation.organizations import OrganizationEngine
from app.simulation.production_starter import verify_production_starter_in_transaction
from app.simulation.renewable_resources import RenewableResourceEngine

PLOTS_PER_SITE = 4
WATER_ML = 150_000


def configure_opening(world, arm):
    world.world_id += f"-fields-v1-{arm}"
    world.properties["core_b_offline_scenario_v1"]["grain_cycle"] = arm
    world.properties["timed_harvest_epoch_utc_v1"] = V3_START_UTC.isoformat()
    world.properties["timed_harvest_physics_v1"] = {"grain|kg": {
        "seconds_per_unit": 900, "max_duration_seconds": 14400,
        "labor_intensity": 0.5, "minimum_health": 0.3, "minimum_energy": 0.1,
        "maximum_hunger": 0.9, "maximum_thirst": 0.9, "maximum_acute_fatigue": 0.9,
    }}
    for i in range(12):
        owner = f"resident-{i:03d}"
        for kind, properties in (
            ("bed", {"sleep_asset_type": "bed", "sleep_capacity_slots": 1}),
            ("water", {"consumable_type": "water", "water_quantity_ml": WATER_ML,
                       "water_capacity_ml": WATER_ML, "water_portion_ml": 250,
                       "water_duration_seconds": 60, "water_thirst_relief": 0.2,
                       "water_origin_receipt": f"opening-cistern-{owner}"}),
        ):
            key = f"{kind}-{owner}"
            world.objects[key] = WorldObject(
                object_id=key, name=kind, location_id=f"site-{i % 6}",
                owner_character_id=owner, properties=properties)


def open_fields(store, world, org, facility, manager, worker, contract, arm):
    resources = RenewableResourceEngine(store)
    services = HarvestCompensationEngine(store)
    for _ in range(PLOTS_PER_SITE):
        source = resources.create_source(
            world.world_id, facility.location_id, "grain", "kg", 1, 1, int(arm == "renewing"))
        resources.advance_day(source.source_id, 0, world.simulation_time)
        agreement = services.offer(
            organization_id=org.organization_id, source_id=source.source_id,
            facility_id=facility.facility_id, manager_id=manager.character_id,
            worker_id=worker.character_id, employment_contract_id=contract.contract_id,
            fee_minor=20, occurred_at=world.simulation_time)
        services.accept(agreement.agreement_id, worker.character_id, world.simulation_time)


def grow_at_midnight(store, world, people, core):
    elapsed = world.simulation_time - V3_START_UTC
    if elapsed.seconds or elapsed.microseconds:
        return
    resources = RenewableResourceEngine(store)
    with store._connect() as c:
        c.execute("BEGIN IMMEDIATE")
        core._cas(c, world, people)
        rows = c.execute(
            "SELECT source_id FROM renewable_sources WHERE world_id=? ORDER BY source_id",
            (world.world_id,)).fetchall()
        if len(rows) != 6 * PLOTS_PER_SITE:
            raise ValueError("Incomplete field registry")
        for row in rows:
            resources.advance_day(row["source_id"], elapsed.days, world.simulation_time,
                                  _connection=c)


def mill_decisions(store, world, people, core):
    """Manager-side inventory and funding. No firm balances sent to workers."""
    terms = world.properties["core_b_offline_scenario_v1"]
    fee = terms.get("manager_fee_minor", 20)
    lean = terms.get("lean_stock", False)
    if lean:
        from app.experiments.b_livelihood_days_v1 import OPENING_TREASURY_MINOR
    harvest_floor = OPENING_TREASURY_MINOR if lean else 0
    if core.completion.manager_fee_minor != fee:
        raise ValueError("Changed manager terms on restart")
    orders = []
    harvest_sites = set()
    with store._connect() as c:
        c.execute("BEGIN")
        core._cas(c, world, people)
        rows = c.execute("""
            SELECT o.order_json, a.balance_minor, f.location_id FROM
              organization_production_orders o
            JOIN organization_facilities f ON f.facility_id=o.facility_id
                AND f.world_id=o.world_id AND f.organization_id=o.organization_id
            JOIN economic_accounts a ON a.world_id=o.world_id
                AND a.owner_id=o.organization_id AND a.currency='RUB'
            WHERE o.world_id=? AND o.idempotency_key LIKE 'b-opening-order:%'
            ORDER BY o.idempotency_key
        """, (world.world_id,)).fetchall()
        if len(rows) != 6:
            raise ValueError("Expected one opening order and treasury per site")
        for row in rows:
            opening = OrganizationProductionOrder.model_validate_json(row["order_json"])
            oid = opening.organization_id
            prior = c.execute("""SELECT order_id, status FROM organization_production_orders
                WHERE world_id=? AND organization_id=? ORDER BY rowid DESC LIMIT 1""",
                (world.world_id, oid)).fetchone()
            if prior["status"] != "completed":
                continue
            stocks = [OrganizationResourceStack.model_validate_json(r["stack_json"])
                      for r in c.execute("""SELECT stack_json FROM organization_resources
                          WHERE world_id=? AND organization_id=? AND location_id=?""",
                          (world.world_id, oid, row["location_id"]))]
            grain = sum(s.quantity for s in stocks if s.resource_type == "grain" and s.unit == "kg")
            flour = sum(s.quantity for s in stocks if s.resource_type == "flour" and s.unit == "units")
            if grain < 10:
                if row["balance_minor"] >= harvest_floor + 20:
                    harvest_sites.add(row["location_id"])
            elif flour <= (0 if lean else 2) and row["balance_minor"] >= 100 + fee:
                binding = verify_production_starter_in_transaction(
                    c, world_id=world.world_id, order_id=opening.order_id)
                orders.append((opening, binding.starter_character_id, prior["order_id"]))
    if orders:
        engine = OrganizationEngine(store)
        for opening, manager, previous in orders:
            engine.start_production(
                opening.organization_id, manager, opening.facility_id, opening.recipe,
                required_labor_seconds=opening.required_labor_seconds,
                idempotency_key=f"repeat-after:{previous}", occurred_at=world.simulation_time)
    return harvest_sites


def cycle_preferences(view, remaining, head, invited, retail):
    choices = []
    if view.own_thirst >= 0.4:
        choices.append("drink")
    if view.own_energy < 0.35:
        choices.append("sleep")
    choices.extend(retail)
    midnight = V3_START_UTC + timedelta(days=(head - V3_START_UTC).days + 1)
    if (invited and view.own_energy >= 0.35 and view.own_hunger < 0.8
            and view.own_thirst < 0.8 and head + timedelta(seconds=900) < midnight):
        choices.append("harvest")
    # The observation deadline may prevent admission, never change the choice.
    # Match the dispatcher's first visible handle in preference order.
    selected = next((o for k in choices for o in view.opportunities if o.kind == k), None)
    if selected is None or selected.duration_seconds > remaining:
        return ()
    return (selected.kind,)

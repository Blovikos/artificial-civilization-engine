"""Engineering pair for #259. Isolate sale of a finite portion batch."""
from __future__ import annotations

import argparse
from datetime import timedelta
import json
from pathlib import Path
import re

from app.domain.organization import OrganizationProductionOrder
from app.experiments.b_economic_truth_report_v1 import certify_b_economic_report_v1
from app.experiments.b_livelihood_days_v1 import open_b_livelihood_world_v1
from app.simulation.causal_time import V3_START_UTC
from app.simulation.core_b_physical_effect_v2 import enroll_b_physical_effect_v2
from app.simulation.enterprise import EnterpriseEngine
from app.simulation.production_starter import verify_production_starter_in_transaction
from app.simulation.resident_activity_lifecycle import ActivityBoundaryV1
from app.simulation.resident_livelihood_dispatcher_v1 import (
    ExplicitOfflineLivelihoodFixtureV1, ResidentLivelihoodDispatcherV1,
)


def _post_batches(store, world):
    """Single offline writer. Retry after completion or partial posting is safe."""
    if world.properties["core_b_offline_scenario_v1"].get("retail_arm") != "listed":
        return
    pending = []
    with store._connect() as c:
        c.execute("BEGIN")
        persisted = c.execute(
            "SELECT state_json FROM world_snapshots WHERE world_id=?", (world.world_id,)
        ).fetchone()
        if persisted is None or persisted["state_json"] != world.model_dump_json():
            raise ValueError("Stale retail head")
        # Wait for the opening offer to clear. Only one public choice per
        # site, so UUID ordering cannot determine the sale source.
        rows = c.execute("""
            SELECT o.*, p.output_stack_id, r.receipt_json, w.action_id
            FROM organization_production_orders o
            JOIN organization_production_costs p
              ON p.order_id=o.order_id AND p.world_id=o.world_id
             AND p.organization_id=o.organization_id
            JOIN core_activity_paid_work_v1 w
              ON w.world_id=o.world_id AND w.production_order_id=o.order_id
            JOIN core_activity_paid_receipts_v1 r
              ON r.world_id=w.world_id AND r.action_id=w.action_id
            WHERE o.world_id=? AND o.status='completed'
              AND EXISTS (
                SELECT 1 FROM enterprise_offers opening WHERE opening.world_id=o.world_id
                AND opening.seller_organization_id=o.organization_id
                AND opening.idempotency_key LIKE 'b-opening-offer:%'
                AND opening.status='sold')
              AND NOT EXISTS (
                SELECT 1 FROM enterprise_offers e WHERE e.world_id=o.world_id
                AND e.seller_organization_id=o.organization_id
                AND (e.status='active' OR e.stack_id=p.output_stack_id))
            ORDER BY o.idempotency_key
        """, (world.world_id,))
        for row in rows:
            order = OrganizationProductionOrder.model_validate_json(row["order_json"])
            paid = json.loads(row["receipt_json"])
            starter = verify_production_starter_in_transaction(
                c, world_id=world.world_id, order_id=row["order_id"])
            stack = EnterpriseEngine._stack(c, row["output_stack_id"])
            if not (
                order.world_id == stack.world_id == world.world_id == paid["world_id"]
                and order.order_id == row["order_id"] == paid["order_id"]
                and order.organization_id == starter.organization_id
                == row["organization_id"] == stack.organization_id
                and order.status.value == "completed"
                and order.completed_at <= world.simulation_time
                and order.recipe.recipe_id == "portion-mill-v1"
                and paid["action_id"] == row["action_id"]
                and paid["production_completed"] is True and paid["paid_minor"] > 0
                and stack.resource_type == order.recipe.output_resource_type == "flour"
                and stack.unit == order.recipe.output_unit == "units"
                and stack.quantity == order.recipe.output_quantity == 8
                and stack.stack_id == row["output_stack_id"]
            ):
                raise ValueError("Unverified paid mill output")
            pending.append((order, starter.starter_character_id, stack))
    if pending:
        market = EnterpriseEngine(store)
        for order, manager, stock in pending:
            market.post_offer(
                order.organization_id, manager, stock.stack_id, stock.quantity,
                50, world.simulation_time, idempotency_key=f"retail-v1:{order.order_id}",
            )


def _preferences(view, remaining=None):
    """Keep at most one paid portion. Only the actor's public/local view."""
    choices = []
    if view.own_hunger >= 0.55:
        choices.append("eat")
    choices.append("work")
    if not view.own_paid_food_stack_ids:
        offer = next((o for o in view.opportunities if o.kind == "buy"), None)
        if offer is not None:
            terms = dict(offer.public_terms)
            balance = dict(view.own_wallet_minor or ()).get(terms["currency"], 0)
            if balance >= int(terms["price_minor"]):
                choices.append("buy")
    return tuple(kind for kind in choices if any(
        o.kind == kind and (remaining is None or o.duration_seconds <= remaining) for o in view.opportunities
    ))


def _cycle_choice(view, remaining, head, invited, arm):
    from app.experiments.b_grain_cycle_v1 import cycle_preferences

    preferences = _preferences(view)
    if arm is not None:
        # Fixed personal fixture preferences. Only the original field
        # workers signed harvest agreements. Never substitute after refusal.
        manager = view.actor_id in {f"resident-{i:03d}" for i in range(6)}
        invited = invited and not manager
        if manager != (arm == "specialized"):
            preferences = tuple(k for k in preferences if k != "work")
    return cycle_preferences(view, remaining, head, invited, preferences)


def _step(store, world, people, core, target, *, declines=frozenset()):
    cycle = world.properties["core_b_offline_scenario_v1"].get("grain_cycle")
    if cycle:
        from app.experiments.b_grain_cycle_v1 import (
            grow_at_midnight, mill_decisions,
        )
        grow_at_midnight(store, world, people, core)
        sites = mill_decisions(store, world, people, core)
    _post_batches(store, world)
    dispatcher = ResidentLivelihoodDispatcherV1(core)
    remaining = int((target - world.simulation_time).total_seconds())
    for person in sorted(people, key=lambda p: p.character_id):
        view = dispatcher.observe(world, people, person.character_id)
        if not view.occupied:
            if cycle:
                preferences = _cycle_choice(
                    view, remaining, world.simulation_time,
                    view.own_location_id in sites,
                    world.properties["core_b_offline_scenario_v1"].get("milling_arm"))
            else:
                preferences = _preferences(view, remaining)
            dispatcher.invite(world, people, person.character_id,
                              ExplicitOfflineLivelihoodFixtureV1(
                                  preference=preferences, decline_actor_ids=declines))
    # Bound waiting for the next private meal decision even on an idle day.
    # Core still stops at earlier completions, due times and UTC midnight.
    head = world.simulation_time
    request = ActivityBoundaryV1(
        world.world_id, f"retail-v1:{world.simulation_tick}", head,
        world.simulation_tick, min(target, head + timedelta(hours=4)),
    )
    return core.advance_to_next_boundary(request, world, people)


def _run_arm(path, arm, *, days, seed, fatigued, source_sha, fee_arm=None,
             milling_arm=None, lean_stock=False):
    cycle = arm if arm in ("finite", "renewing") else None
    state = open_b_livelihood_world_v1(
        path, days=days, seed=seed, fatigued=fatigued,
        retail_arm="listed" if cycle else arm, grain_cycle=cycle, fee_arm=fee_arm,
        milling_arm=milling_arm, lean_stock=lean_stock)
    store, world, people, core = state
    if days == 30:
        enroll_b_physical_effect_v2(core, world, people)
    target = V3_START_UTC + timedelta(days=days)
    samples = []
    while world.simulation_time < target:
        _step(*state, target)
        if world.simulation_time == V3_START_UTC + timedelta(days=len(samples) + 1):
            samples.append({p.character_id: p.body.hunger for p in people})
    scenario = dict(world.properties["core_b_offline_scenario_v1"],
                    family="B", version="livelihood_b_v1")
    report = certify_b_economic_report_v1(
        store, world.world_id, source_sha=source_sha, scenario=scenario)
    if len(samples) != days or len(report["daily"]) != days:
        raise ValueError("Missing UTC hunger census")
    for day, sample in zip(report["daily"], samples, strict=True):
        if (len(sample) != 12 or sample.keys() != samples[0].keys()
                or not all(0 <= h <= 1 for h in sample.values())
                or sum(h > 0.9 for h in sample.values()) != day["day_end_severe_hunger_gt_0_9"]):
            raise ValueError("Invalid or divergent UTC hunger census")
    return report, samples


def run_pair(output: Path, *, days: int, seed: int, fatigued: bool, source_sha: str,
             grain_pair: bool = False):
    if not isinstance(source_sha, str) or not re.fullmatch("[0-9a-f]{40}", source_sha):
        raise ValueError("Exact source SHA required")
    output.mkdir(exist_ok=False)
    summary = {}
    control, treatment = ("finite", "renewing") if grain_pair else ("withheld", "listed")
    for arm in (control, treatment):
        report, samples = _run_arm(output / f"{arm}.sqlite", arm, days=days, seed=seed,
                          fatigued=fatigued, source_sha=source_sha)
        with (output / f"{arm}.json").open("x", encoding="utf-8") as f:
            json.dump(report, f, sort_keys=True, indent=2)
        daily = report["daily"]
        summary[arm] = {
            "report_sha256": report["report_sha256"],
            "severe_person_days": sum(d["day_end_severe_hunger_gt_0_9"] for d in daily),
            "denominator": 12 * days,
            "paid_eaten": report["totals"]["genuine_eaten_flour_units"],
            "last_ten_eaten": sum(d["genuine_eaten_flour_units"] for d in daily[-10:]),
            "last_work_day": report["last_work_day"],
            "harvest_kg": report["totals"]["harvest_units"],
            "paid_harvest_minor": report["totals"]["harvest_wages_minor"],
            "completed_batches": sum(d["completed_production_orders"] for d in daily),
            "last_ten_harvest_kg": sum(d["harvest_units"] for d in daily[-10:]),
            "severe_days_by_resident": {
                actor: sum(sample[actor] > 0.9 for sample in samples) for actor in samples[0]
            },
            "utc_day_end_hunger": samples,
        }
    result = {
        "contract": "engineering.b_grain_cycle.v1" if grain_pair else "engineering.b_mill_retail.v1", "scientific_claim": False,
        "source_sha": source_sha, "days": days, "seed": seed, "fatigued": fatigued,
        "threshold": "hunger > 0.9 at UTC day end", "continuous_hunger_seconds": None,
        "arms": summary,
        f"{treatment}_minus_{control}_person_days": (
            summary[treatment]["severe_person_days"] - summary[control]["severe_person_days"]
        ),
    }
    with (output / "pair.json").open("x", encoding="utf-8") as f:
        json.dump(result, f, sort_keys=True, indent=2)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--source-sha", required=True)
    parser.add_argument("--days", type=int, choices=(30, 90), required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--fatigued", action="store_true")
    parser.add_argument("--grain-pair", action="store_true")
    run_pair(**vars(parser.parse_args()))

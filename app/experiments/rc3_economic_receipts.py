"""Issue #160: read-only RC3 settlement joins; never a replacement for Core history.

Provenance is intentionally stage-level. A harvest grain unit is NOT assigned
to a particular consumed flour unit without a real inventory lineage receipt.
"""
from __future__ import annotations

import json

from app.experiments.paid_harvest_economic_audit import committed_economic_stages
from app.simulation.renewable_resources import RenewableResourceEngine, RenewableHarvest


SCHEMA = "ace.rc3_economic_joins.v1"


def audited_rc3_economic_joins(store, world_id: str) -> dict:
    """Fail closed on missing finite material, personal payment or timed eating.

    The caller must use this on the authoritative v3 SQLite world, not an
    outcome summary or a rebuilt body snapshot. Ordinary refusals/zero sales
    are valid and yield empty receipt arrays.
    """
    stages = committed_economic_stages(store, world_id)
    natural = RenewableResourceEngine(store)
    with store._connect() as c:
        sources = [row["source_id"] for row in c.execute(
            "SELECT source_id FROM renewable_sources WHERE world_id=? ORDER BY source_id",
            (world_id,),
        )]
    if len(sources) != 6:
        raise AssertionError("RC3 economic joins require six persisted finite sources")
    conservation = [natural.audit_source(source_id) for source_id in sources]
    physical = {r["source_id"]: r for r in conservation}
    harvested_by_source = {r["source_id"]: 0 for r in conservation}
    material = []
    with store._connect() as c:
        for r in stages["harvest_receipts"]:
            receipt = c.execute(
                "SELECT harvest_json FROM renewable_harvests WHERE harvest_id=?",
                (r["harvest_id"],),
            ).fetchone()
            payment = c.execute(
                "SELECT receipt_json FROM harvest_service_payments_v1 WHERE action_id=?",
                (r["action_id"],),
            ).fetchone()
            if receipt is None or payment is None:
                raise AssertionError("Accepted harvest lacks physical or wage service receipt")
            h = RenewableHarvest.model_validate_json(receipt["harvest_json"])
            p = json.loads(payment["receipt_json"])
            event = c.execute(
                "SELECT event_json FROM world_events WHERE event_id=? AND world_id=?",
                (p["harvest_event_id"], world_id),
            ).fetchone()
            e = json.loads(event["event_json"]) if event else None
            if (h.world_id != world_id or h.source_id != r["source_id"]
                    or h.organization_id != r["organization_id"]
                    or h.quantity != r["material_quantity"]
                    or e is None or e["actor_character_id"] != r["worker_id"]
                    or e["payload"].get("stack_id") != h.resulting_stack_id
                    or e["payload"].get("organization_id") != h.organization_id
                    or e["payload"].get("quantity") != h.quantity
                    or h.source_id not in physical):
                raise AssertionError("Harvest event does not attest company-owned material")
            harvested_by_source[h.source_id] += h.quantity
            material.append({
                "action_id": r["action_id"], "agreement_id": r["agreement_id"],
                "harvest_id": h.harvest_id, "source_id": h.source_id,
                "organization_id": h.organization_id,
                "firm_stack_id": h.resulting_stack_id,
                "quantity": h.quantity, "fee_minor": r["fee_minor"],
                "wage_transaction_id": r["transaction_id"],
                "harvest_event_id": p["harvest_event_id"],
            })
        for source_id, counted in harvested_by_source.items():
            if physical[source_id]["harvested_quantity"] != counted:
                raise AssertionError("Finite source journal and paid harvest receipts disagree")

        purchases = {}
        for p in stages["purchase_receipts"]:
            row = c.execute(
                "SELECT purchase_json FROM enterprise_purchases WHERE purchase_id=? AND world_id=?",
                (p["purchase_id"], world_id),
            ).fetchone()
            if row is None:
                raise AssertionError("Missing personal purchase receipt")
            purchase = json.loads(row["purchase_json"])
            if purchase["received_stack_id"] in purchases:
                raise AssertionError("Personal purchase stack reused")
            purchases[purchase["received_stack_id"]] = {
                **p, "paid_stack_id": purchase["received_stack_id"],
                "occurred_at": purchase["occurred_at"],
            }

        slots = c.execute(
            """SELECT r.local_day,r.phase,r.ordinal,r.action_id,r.receipt_ids_json,
                      p.actor_id
               FROM v3_economic_slot_results r
               JOIN v3_economic_slot_plan p ON
                    p.world_id=r.world_id AND p.phase=r.phase AND p.ordinal=r.ordinal
               WHERE r.world_id=? AND p.operation='eat' AND r.status='committed'
               ORDER BY r.local_day,r.phase,r.ordinal""", (world_id,),
        ).fetchall()
        meals = []
        covered = set()
        for slot in slots:
            key = (slot["actor_id"], slot["local_day"])
            if key in covered:
                raise AssertionError("A resident ate twice in one UTC study day")
            covered.add(key)
            receipt = c.execute(
                """SELECT quantity,resource_type FROM household_food_consumption
                   WHERE world_id=? AND buyer_character_id=? AND local_day=?""",
                (world_id, *key),
            ).fetchone()
            result = c.execute(
                "SELECT result_json FROM action_results WHERE action_id=? AND world_id=?",
                (slot["action_id"], world_id),
            ).fetchone()
            action = json.loads(result["result_json"]) if result else None
            if (receipt is None or receipt["quantity"] != 1
                    or receipt["resource_type"] != "flour"
                    or action is None or action["action_id"] != slot["action_id"]
                    or action.get("accepted") is not True
                    or len(action.get("resulting_event_ids", [])) != 1):
                raise AssertionError("Paid consumption lacks accepted timed eat action")
            eid = action["resulting_event_ids"][0]
            erow = c.execute(
                "SELECT event_json FROM world_events WHERE event_id=? AND world_id=?",
                (eid, world_id),
            ).fetchone()
            event = json.loads(erow["event_json"]) if erow else None
            payload = event["payload"] if event else {}
            stack_id = payload.get("stack_id")
            purchase = purchases.get(stack_id)
            ids = json.loads(slot["receipt_ids_json"])
            if (event is None or event["actor_character_id"] != slot["actor_id"]
                    or payload.get("action_id") != slot["action_id"]
                    or payload.get("action_type") != "eat_owned_flour"
                    or payload.get("local_day") != slot["local_day"]
                    or payload.get("quantity") != 1
                    or payload.get("duration_seconds") != 1800
                    or purchase is None or purchase["buyer_id"] != slot["actor_id"]
                    or "event:" + eid not in ids
                    or f"paid-consumption:{key[0]}:{key[1]}" not in ids):
                raise AssertionError("Paid-and-eaten flour lacks purchase/stack/event chain")
            meals.append({
                "day": slot["local_day"], "resident_slot": slot["actor_id"],
                "purchase_id": purchase["purchase_id"],
                "payment_transaction_id": purchase["transaction_id"],
                "paid_stack_id": stack_id, "eat_action_id": slot["action_id"],
                "eat_event_id": eid, "duration_seconds": 1800,
                "quantity": 1,
            })
        consumed = {
            (row["buyer_character_id"], row["local_day"]) for row in c.execute(
                "SELECT buyer_character_id,local_day FROM household_food_consumption WHERE world_id=?",
                (world_id,),
            )
        }
        if consumed != covered or len(meals) != len(stages["meal_receipts"]):
            raise AssertionError("Unattested food consumption cannot count as a paid meal")
    return {
        "schema": SCHEMA,
        "source_conservation": conservation,
        "finite_harvest_joins": material,
        "production_receipts": stages["production_receipts"],
        "personal_purchase_joins": list(purchases.values()),
        "paid_and_eaten_joins": meals,
        "wages_minor": stages["harvest_wage_minor"],
        "lineage_limit": "Only stage joins; no one-to-one grain-unit to eaten-flour genealogy",
    }

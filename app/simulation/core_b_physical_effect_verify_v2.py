"""Read-only verification of the Core/Biology effect-v2 causal state chain.

A v1 UTC coverage report alone is deliberately not sufficient. All reads here
run in one SQLite snapshot. Neither reports nor JSON become a state writer.
"""
from __future__ import annotations

from contextlib import nullcontext
import sqlite3

from app.simulation.core_b_audit_snapshot_v1 import validate_borrowed_audit_snapshot_v1

from datetime import datetime, timedelta, timezone
import json

from app.domain.enterprise import EnterprisePurchase
from app.domain.models import BodyState, CharacterState, WorldState
from app.simulation.causal_time import V3_RESIDENTS, V3_START_UTC, _body_hash, _utc_second
from app.simulation.core_b_physical_effect_v2 import (
    EFFECT_CONTRACT_V2, ENROLL_TABLE, BOUNDARY_TABLE, RECEIPT_TABLE,
    PhysicalEffectBlocked, _require, _hash, _json, canonical_profile_v2,
)
from app.simulation.physical_time_v1 import PhysicalTimeCarryV1, PhysicalTimeEngineV1
from app.simulation.b_livelihood_horizon_v1 import authoritative_b_horizon_end_v1


def _obj(raw):
    try:
        value = json.loads(raw)
    except (TypeError, ValueError) as exc:
        raise PhysicalEffectBlocked("Malformed persisted physical evidence") from exc
    _require(isinstance(value, dict), "Physical evidence must be object")
    return value


def _utc(raw):
    try:
        value = datetime.fromisoformat(raw)
    except (ValueError, TypeError) as exc:
        raise PhysicalEffectBlocked("Malformed v2 UTC instant") from exc
    _require(_utc_second(value), "Untrusted UTC precision/timezone")
    return value


def _row(c, sql, args, label):
    row = c.execute(sql, args).fetchone()
    _require(row is not None, "Missing authoritative " + label)
    return row


def _as_body(raw, label):
    try:
        return BodyState.model_validate_json(raw)
    except ValueError as exc:
        raise PhysicalEffectBlocked("Invalid typed " + label) from exc


def _as_carry(raw):
    try:
        return PhysicalTimeCarryV1.model_validate_json(raw)
    except ValueError as exc:
        raise PhysicalEffectBlocked("Invalid typed v2 carry") from exc


def _needs(body):
    return {key: getattr(body, key)
            for key in ("hunger", "thirst", "energy", "age_days")}


def _equal(actual, expected, label):
    _require(actual.model_dump(mode="json") == expected.model_dump(mode="json"),
             "Body mismatch: " + label)


def _receipt_v1(c, world_id, boundary_id, actor_id, v2, before, passive, carry):
    row = _row(c, """SELECT receipt_json FROM core_activity_physical_receipts_v1
        WHERE world_id=? AND boundary_id=? AND actor_id=?""",
        (world_id, boundary_id, actor_id), "Biology v1 interval")
    r = _obj(row["receipt_json"])
    _require(r.get("receipt_id") == v2["v1_receipt_id"]
             and r.get("contract_version") == "biology.physical_time.v1"
             and r.get("world_id") == world_id and r.get("actor_id") == actor_id
             and r.get("boundary_id") == boundary_id
             and r.get("from_utc") == v2["from_utc"]
             and r.get("to_utc") == v2["to_utc"]
             and r.get("elapsed_seconds") == v2["elapsed_seconds"]
             and r.get("body_before_sha256") == _hash(before.model_dump_json())
             and r.get("body_after_sha256") == _hash(passive.model_dump_json())
             and r.get("carry_after") == carry.model_dump(mode="json"),
             "Biology v1 hash/carry does not match authentic v2 state")
    return r["receipt_id"]


def _terminal_actions(c, world_id, boundary_id, actor_id, record, endpoint):
    rows = c.execute("""SELECT action_id,kind,started_at,ends_at,status,
        terminal_receipt FROM core_activity_actions_v1
        WHERE world_id=? AND actor_id=? AND terminal_id = (? || action_id)
        ORDER BY action_id""",
        (world_id, actor_id, "boundary:" + boundary_id + ":")).fetchall()
    actual = [
        {"action_id": r["action_id"], "kind": r["kind"],
         "started_at": r["started_at"], "ends_at": r["ends_at"],
         "status": r["status"], "terminal": _obj(r["terminal_receipt"])}
        for r in rows
    ]
    _require(actual == record["terminals"], "Missing/orphan/forged terminal link")
    for action in actual:
        t = action["terminal"]
        aid = action["action_id"]
        _require(action["status"] in ("completed", "cancelled")
                 and action["ends_at"] == endpoint.isoformat()
                 and _utc(action["started_at"]) < endpoint
                 and t.get("world_id") == world_id
                 and t.get("action_id") == aid
                 and t.get("status") == action["status"]
                 and t.get("operation_id") == "boundary:" + boundary_id + ":" + aid
                 and t.get("at_utc") == endpoint.isoformat(),
                 "Forged completion identity or non-due action")
        _require(isinstance(t.get("domain_receipt_ids"), list),
                 "Terminal missing authoritative owner receipt list")
        if action["status"] == "cancelled":
            _require(not t["domain_receipt_ids"], "Cancelled action minted settlement")
    return actual


def _same_typed_food_debit(owner, persisted):
    """Pydantic UTC 'Z' and owner datetime.isoformat('+00:00') are equivalent."""
    from app.simulation.owned_food_eat_v1 import TrustedOwnedFoodDebitV1
    try:
        return (TrustedOwnedFoodDebitV1.model_validate(owner) ==
                TrustedOwnedFoodDebitV1.model_validate(persisted))
    except (TypeError, ValueError):
        return False


def _completion(c, world_id, action, body, world_start, water_deltas, actor,
                causal_food_start_worlds):
    """Recompute only the terminal Biology delta; never re-run an economy writer."""
    aid, kind = action["action_id"], action["kind"]
    ids = action["terminal"]["domain_receipt_ids"]
    if action["status"] == "cancelled":
        return
    endpoint = _utc(action["ends_at"])
    elapsed = int((endpoint - _utc(action["started_at"])).total_seconds())
    if kind == "sleep":
        _require(elapsed == 7200 and len(ids) == 1, "Forged 7200-second sleep")
        row = _row(c, """SELECT receipt_id,receipt_json FROM
            core_activity_biology_completions_v1 WHERE world_id=? AND action_id=?""",
            (world_id, aid), "sleep completion")
        r = _obj(row["receipt_json"])
        next_energy = min(1.0, body.energy + 0.25)
        _require(ids == [row["receipt_id"]]
                 and r.get("action_id") == aid and r.get("kind") == "sleep"
                 and r.get("completed_at") == action["ends_at"]
                 and r.get("details", {}).get("elapsed_seconds") == 7200
                 and r["details"].get("energy_before") == body.energy
                 and r["details"].get("energy_after") == next_energy
                 and r["details"].get("energy_credit") == next_energy - body.energy,
                 "Unbacked sleep energy settlement")
        body.energy = next_energy
    elif kind == "drink":
        _require(len(ids) == 1, "Unbacked drink receipt")
        row = _row(c, """SELECT receipt_id,receipt_json FROM
            core_activity_biology_completions_v1 WHERE world_id=? AND action_id=?""",
            (world_id, aid), "finite drink completion")
        r = _obj(row["receipt_json"])
        d = r.get("details", {})
        reservation = _row(c, """SELECT reservation_json FROM
            core_activity_drink_reservations_v1 WHERE world_id=? AND action_id=?""",
            (world_id, aid), "finite water reservation")
        reserved = _obj(reservation["reservation_json"])
        src = d.get("source_object_id")
        _require(src in world_start.objects, "Drink source absent from prior world")
        # Recheck Biology's effective source policy as well as the signed hold.
        from app.simulation.finite_drink_v1 import FiniteDrinkReservationV1, _parameters
        try:
            FiniteDrinkReservationV1.model_validate(reserved)
            capacity, _, portion, duration, relief, origin = _parameters(
                world_start.objects[src])
        except (ValueError, TypeError) as exc:
            raise PhysicalEffectBlocked("Unverifiable signed water source policy") from exc
        _require(ids == [row["receipt_id"]]
                 and r.get("action_id") == aid and r.get("kind") == "drink"
                 and r.get("completed_at") == action["ends_at"]
                 and d.get("action_id") == aid and _utc(d.get("completed_at")) == endpoint
                 and reserved.get("world_id") == world_id
                 and reserved.get("actor_id") == actor.character_id
                 and reserved.get("action_id") == aid
                 and reserved.get("source_object_id") == src
                 and reserved.get("source_owner_id") == world_start.objects[src].owner_character_id
                 and reserved.get("location_id") == world_start.objects[src].location_id
                 and reserved.get("origin_receipt") == d.get("origin_receipt") == origin
                 and reserved.get("volume_ml") == d.get("volume_ml") == portion
                 and reserved.get("source_capacity_ml") == capacity
                 and reserved.get("duration_seconds") == duration == elapsed
                 and reserved.get("thirst_relief") == d.get("thirst_relief") == relief
                 and reserved.get("access_kind") == d.get("access_kind")
                 and reserved.get("grant_id") == d.get("grant_id")
                 and _utc(reserved.get("due_at")) == endpoint
                 and _utc(reserved.get("started_at")) == _utc(action["started_at"])
                 and d.get("thirst_before") == body.thirst
                 and d.get("thirst_after") == max(0.0, body.thirst - d.get("thirst_relief", -1))
                 and type(d.get("volume_ml")) is int and d["volume_ml"] > 0
                 and d.get("stock_before_ml") - d.get("stock_after_ml") == d["volume_ml"],
                 "Unbacked finite-water debit or thirst relief")
        water_deltas[src] = water_deltas.get(src, 0) + d["volume_ml"]
        body.thirst = d["thirst_after"]
    elif kind == "eat":
        _require(elapsed == 1800 and len(ids) == 2,
                 "Unbacked 1800-second paid food completion")
        row = _row(c, """SELECT receipt_json,actor_id,stack_id FROM
            economy_b_eat_debits_v1 WHERE world_id=? AND action_id=?""",
            (world_id, aid), "Economist actual eaten-food debit")
        debit = _obj(row["receipt_json"])
        owner = _obj(_row(c, """SELECT receipt_json FROM
            core_activity_livelihood_receipts_v1 WHERE world_id=? AND action_id=?""",
            (world_id, aid), "Biology/Economist owner join")["receipt_json"])
        b = owner.get("biology", {})
        from app.simulation.owned_food_eat_v1 import (
            OwnedFoodCompletionV1, OwnedFoodReservationV1, _configuration,
        )
        try:
            biology = OwnedFoodCompletionV1.model_validate(b)
        except (TypeError, ValueError) as exc:
            raise PhysicalEffectBlocked("Untrusted typed eaten-food Biology completion") from exc
        _require(owner.get("kind") == "eat" and owner.get("action_id") == aid
                 and owner.get("domain_receipt_ids") == ids
                 and _same_typed_food_debit(owner.get("economy"), debit)
                 and debit.get("debit_receipt_id") == ids[0]
                 and ids[1] == "biology:b-owned-food:" + aid
                 and debit.get("world_id") == world_id
                 and debit.get("actor_id") == actor.character_id
                 and row["actor_id"] == actor.character_id
                 and row["stack_id"] == debit.get("stack_id")
                 and debit.get("consumed_units") == 1
                 and debit.get("quantity_before_units") - debit.get("quantity_after_units") == 1
                 and _utc(debit.get("completed_at")) == endpoint
                 and b.get("action_id") == aid
                 and b.get("debit_receipt_id") == ids[0]
                 and b.get("purchase_id") == debit.get("purchase_id")
                 and b.get("purchase_transaction_id") == debit.get("purchase_transaction_id")
                 and b.get("hunger_before") == body.hunger
                 and b.get("hunger_after") == max(0.0, body.hunger - biology.hunger_relief)
                 and _utc(b.get("completed_at")) == endpoint,
                 "Food relief is not linked to an actual paid one-unit stock debit")
        purchase = _row(c, """SELECT * FROM enterprise_purchases
            WHERE world_id=? AND purchase_id=?""",
            (world_id, debit["purchase_id"]), "original paid enterprise purchase")
        try:
            paid = EnterprisePurchase.model_validate_json(purchase["purchase_json"])
        except ValueError as exc:
            raise PhysicalEffectBlocked("Food source has no genuine paid origin transaction") from exc
        # Eaten stock may legitimately reach zero and disappear from inventory.
        # Validate the historical purchase and signed action, not current stock.
        _require(paid.purchase_id == purchase["purchase_id"]
                 and paid.world_id == world_id == purchase["world_id"]
                 and paid.offer_id == purchase["offer_id"]
                 and paid.idempotency_key == purchase["idempotency_key"]
                 and paid.buyer_character_id == actor.character_id
                 and paid.buyer_organization_id is None
                 and paid.quantity == 1
                 and paid.received_stack_id == debit["stack_id"]
                 and paid.transaction_id == debit["purchase_transaction_id"]
                 and paid.idempotency_key.startswith("economy-b-buy:"),
                 "Food source has no genuine paid origin transaction")
        buy_action = paid.idempotency_key[len("economy-b-buy:"):]
        _require(bool(buy_action), "Food source has no genuine paid origin transaction")
        signed_buy = _row(c, """SELECT * FROM economy_b_purchase_receipts_v1
            WHERE world_id=? AND action_id=?""",
            (world_id, buy_action), "signed original B purchase")
        buy_receipt = _obj(signed_buy["receipt_json"])
        _require(signed_buy["actor_id"] == actor.character_id
                 and signed_buy["offer_id"] == paid.offer_id
                 and buy_receipt.get("receipt_id") == "economy:b-buy:" + buy_action
                 and buy_receipt.get("purchase_id") == paid.purchase_id
                 and buy_receipt.get("transaction_id") == paid.transaction_id
                 and buy_receipt.get("received_stack_id") == paid.received_stack_id
                 and buy_receipt.get("amount_minor") == paid.amount_minor,
                 "Food source has no genuine paid origin transaction")
        claim = _row(c, """SELECT * FROM economy_b_eat_claims_v1
            WHERE world_id=? AND action_id=?""",
            (world_id, aid), "consumed paid-food reservation")
        _require(claim["actor_id"] == actor.character_id
                 and claim["stack_id"] == debit["stack_id"]
                 and claim["purchase_id"] == paid.purchase_id
                 and claim["state"] == "consumed"
                 and _utc(claim["started_at"]) == _utc(action["started_at"])
                 and _utc(claim["ends_at"]) == endpoint,
                 "Food source has no genuine paid origin transaction")
        # Reuse Economist's read-only proof: enterprise-sale kind and amount,
        # actual buyer/seller accounts, and both balanced signed postings.
        from app.simulation.b_livelihood_economy_v1 import EconomyBLivelihoodOwnerV1
        try:
            EconomyBLivelihoodOwnerV1._verify_purchase(
                c, world_id, actor.character_id, paid)
        except (ValueError, TypeError, KeyError) as exc:
            raise PhysicalEffectBlocked(
                "Food source has no genuine paid origin transaction") from exc
        # The signed Biology start hold is independent of the Economy debit.
        # A clamped hunger_after cannot authenticate claimed nutrition/identity.
        hold = _row(c, """SELECT reservation_json FROM
            core_activity_owned_food_biology_v1 WHERE world_id=? AND action_id=?""",
            (world_id, aid), "signed owned-food reservation")
        intent = _row(c, """SELECT actor_id,kind,fingerprint,terms_json,
            start_world_json,start_actor_json FROM core_activity_livelihood_intents_v1
            WHERE world_id=? AND action_id=?""",
            (world_id, aid), "original B food start intent")
        started = _row(c, """SELECT world_id,actor_id,kind,fingerprint,
            started_at,ends_at FROM core_activity_actions_v1
            WHERE world_id=? AND action_id=?""",
            (world_id, aid), "original food action identity")
        # The intent is not a source of its own nutrition authority: a forged
        # start_world_json can agree with both owner and hold after hunger clamps.
        # Bind the complete original JSON to Core's independently persisted v2
        # opening/ordered boundary world at the action's actual UTC start.
        _require(intent["start_world_json"] ==
                 causal_food_start_worlds.get(action["started_at"]),
                 "Biology food start world disagrees with v2 causal world at action start")
        try:
            reserved = OwnedFoodReservationV1.model_validate_json(hold["reservation_json"])
            start_world = WorldState.model_validate_json(intent["start_world_json"])
            start_actor = CharacterState.model_validate_json(intent["start_actor_json"])
            duration, relief = _configuration(start_world)
            expected_biology = OwnedFoodCompletionV1(
                action_id=aid, actor_id=actor.character_id,
                stack_id=debit["stack_id"], purchase_id=debit["purchase_id"],
                purchase_transaction_id=debit["purchase_transaction_id"],
                debit_receipt_id=debit["debit_receipt_id"],
                quantity_before_units=debit["quantity_before_units"],
                quantity_after_units=debit["quantity_after_units"],
                consumed_units=1, hunger_before=body.hunger,
                hunger_after=max(0.0, body.hunger - reserved.hunger_relief),
                hunger_relief=reserved.hunger_relief,
                started_at=_utc(action["started_at"]), completed_at=endpoint,
            )
        except (TypeError, ValueError, KeyError) as exc:
            raise PhysicalEffectBlocked("Unverifiable Biology owned-food start policy") from exc
        terms = _obj(intent["terms_json"])
        _require(
            started["world_id"] == world_id
            and started["actor_id"] == actor.character_id
            and started["kind"] == intent["kind"] == "eat"
            and started["fingerprint"] == intent["fingerprint"]
            and started["started_at"] == action["started_at"]
            and started["ends_at"] == action["ends_at"]
            and intent["actor_id"] == actor.character_id
            and terms.get("stack_id") == debit["stack_id"]
            and start_world.world_id == world_id
            and start_world.simulation_time == _utc(action["started_at"])
            and start_actor.world_id == world_id
            and start_actor.character_id == actor.character_id
            and start_actor.body.location_id == reserved.location_id
            and actor.body.location_id == reserved.location_id
            and reserved.world_id == world_id and reserved.action_id == aid
            and reserved.actor_id == actor.character_id
            and reserved.stack_id == debit["stack_id"]
            and reserved.purchase_id == debit["purchase_id"]
            and reserved.purchase_transaction_id == debit["purchase_transaction_id"]
            and reserved.location_id == debit["location_id"]
            and reserved.resource_type == debit["resource_type"]
            and reserved.unit == debit["unit"]
            and reserved.portion_units == debit["consumed_units"] == 1
            and reserved.quantity_at_start_units >= debit["quantity_before_units"]
            and reserved.duration_seconds == duration == elapsed
            and reserved.started_at == _utc(action["started_at"])
            and reserved.due_at == endpoint
            and reserved.hunger_relief == relief
            and biology == expected_biology,
            "Biology food completion or nutrition disagrees with signed start reservation")
        body.hunger = biology.hunger_after
    elif kind == "harvest":
        _require(len(ids) == 2, "Unbacked harvest receipt")
        owner = _obj(_row(c, """SELECT receipt_json FROM
            core_activity_livelihood_receipts_v1 WHERE world_id=? AND action_id=?""",
            (world_id, aid), "Economist harvest settlement")["receipt_json"])
        actual = _row(c, """SELECT receipt_json FROM economy_b_harvest_receipts_v1
            WHERE world_id=? AND action_id=?""", (world_id, aid), "harvest resource/payment receipt")
        intent = _row(c, """SELECT policy_json,authorization_json FROM
            core_activity_livelihood_intents_v1 WHERE world_id=? AND action_id=?""",
            (world_id, aid), "signed physical harvest policy")
        from app.simulation.timed_harvest import TimedHarvestAuthorization
        from app.simulation.timed_renewable_harvest import HarvestPhysicalPolicy
        from app.simulation.harvest_body_completion_v1 import complete_harvest_exertion
        auth = TimedHarvestAuthorization.model_validate_json(intent["authorization_json"])
        policy = HarvestPhysicalPolicy.model_validate_json(intent["policy_json"])
        clone = actor.model_copy(deep=True)
        clone.body = body.model_copy(deep=True)
        computed = complete_harvest_exertion(
            clone, signed_policy=policy, authorization=auth, action_id=aid,
            started_at=_utc(action["started_at"]), completed_at=_utc(action["ends_at"]))
        _require(owner.get("kind") == "harvest"
                 and owner.get("domain_receipt_ids") == ids
                 and owner.get("biology") == computed.model_dump(mode="json")
                 and owner.get("economy") == _obj(actual["receipt_json"])
                 and ids[1] == "biology:b-harvest-body:" + aid,
                 "Harvest exercise requires actual owner settlement")
        body.__dict__.update(clone.body.__dict__)
    elif kind == "work":
        _require(len(ids) == 1 and ids[0] == "economy:paid-work:" + aid,
                 "Work not linked to paid labor")
        row = _row(c, """SELECT receipt_id,receipt_json FROM
            core_activity_paid_receipts_v1 WHERE world_id=? AND action_id=?""",
            (world_id, aid), "actual payroll receipt")
        r = _obj(row["receipt_json"])
        _require(row["receipt_id"] == ids[0]
                 and r.get("action_id") == aid
                 and type(r.get("paid_minor")) is int
                 and r["paid_minor"] >= 0
                 and r.get("transaction_id") is not None
                 and c.execute("""SELECT 1 FROM economic_transactions WHERE
                    world_id=? AND transaction_id=?""",
                    (world_id, r["transaction_id"])).fetchone() is not None,
                 "Work cannot settle without real payment")
    elif kind == "buy":
        _require(len(ids) == 1, "Unlinked local purchase")
        r = _row(c, """SELECT receipt_json FROM economy_b_purchase_receipts_v1
            WHERE action_id=?""", (aid,), "paid purchase")
        owner = _obj(_row(c, """SELECT receipt_json FROM core_activity_livelihood_receipts_v1
            WHERE world_id=? AND action_id=?""", (world_id, aid),
            "purchase owner join")["receipt_json"])
        _require(owner.get("domain_receipt_ids") == ids
                 and owner.get("economy") == _obj(r["receipt_json"]),
                 "Purchase must be truly owner-settled")
    else:
        raise PhysicalEffectBlocked("Unknown completed action cannot grant certified effect")


def certify_b_physical_effect_v2(store, world_id, *, required_days=None,
                                 connection: sqlite3.Connection | None = None):
    """Independently replay actual body law and signed endpoint links without writes."""
    _require(isinstance(world_id, str) and bool(world_id), "World id required")
    _require(required_days is None or (
        type(required_days) is int and required_days in (30, 90)),
        "Only exact D30 or D90 certification supported")
    # One pinned observer transaction also covers the Core v1 and Economist joins.
    # An external read connection is never committed or closed by this verifier.
    with (store._connect() if connection is None else nullcontext(connection)) as c:
        if connection is None:
            c.execute("BEGIN")
        else:
            validate_borrowed_audit_snapshot_v1(store, c, PhysicalEffectBlocked)
        tables = {r["name"] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        _require({ENROLL_TABLE, RECEIPT_TABLE, BOUNDARY_TABLE,
                  "core_activity_boundaries_v1", "core_activity_physical_receipts_v1",
                  "core_activity_day_snapshots_v1"} <= tables,
                 "Signed physical-effect v2 evidence missing")
        world = WorldState.model_validate_json(_row(
            c, "SELECT state_json FROM world_snapshots WHERE world_id=?",
            (world_id,), "persisted world")["state_json"])
        _require(world.world_id == world_id
                 and world.properties.get("core_resident_livelihood_dispatcher_v1") == 1
                 and world.properties.get("core_activity_physical_contract_v1")
                     == "biology.physical_time.v1",
                 "Not an opted-in signed B world")
        try:
            horizon = authoritative_b_horizon_end_v1(c, world)
        except ValueError as exc:
            raise PhysicalEffectBlocked("Unsigned B90 horizon") from exc
        for forbidden in ("core_v3_day_evidence_enrollment_v1",
                          "core_v3_day_evidence_obligation_v1"):
            if forbidden in tables:
                _require(c.execute(f"SELECT 1 FROM {forbidden} WHERE world_id=?",
                                   (world_id,)).fetchone() is None,
                         "Mixed RC3/production B writer")
        enrollment = _row(c, f"SELECT * FROM {ENROLL_TABLE} WHERE world_id=?",
                          (world_id,), "physical v2 enrollment")
        profile = canonical_profile_v2()
        _require(enrollment["contract_version"] == EFFECT_CONTRACT_V2
                 and enrollment["opening_utc"] == V3_START_UTC.isoformat()
                 and enrollment["profile_json"] == _json(profile)
                 and enrollment["profile_sha256"] == _hash(_json(profile)),
                 "Wrong immutable Biology rates or profile signature")
        opening = _obj(enrollment["opening_json"])
        _require(set(opening.get("actors", {})) == V3_RESIDENTS,
                 "Opening anchor lacks precisely twelve original residents")
        persons = {aid: CharacterState.model_validate_json(
            data["character_json"]) for aid, data in opening["actors"].items()}
        carries = {aid: _as_carry(data["carry_json"])
                   for aid, data in opening["actors"].items()}
        _require(all(persons[aid].world_id == world_id and
                     persons[aid].character_id == aid for aid in V3_RESIDENTS),
                 "Forged opening character ownership")
        from app.simulation.b_livelihood_horizon_v1 import B_HORIZON_90_V1, B_HORIZON_PROPERTY_V1
        if world.properties.get(B_HORIZON_PROPERTY_V1) == B_HORIZON_90_V1:
            anchor = _row(c, """SELECT opening_bodies_sha256,new_world_sha256 FROM
                core_activity_b_horizon_enrollments_v1 WHERE world_id=?""",
                (world_id,), "B90 signed opening")
            _require(_body_hash(list(persons.values())) == anchor["opening_bodies_sha256"],
                     "B90 opening bodies disagree with original horizon commitment")
            _require(_hash(opening["world_json"]) == anchor["new_world_sha256"],
                     "B90 opening world disagrees with original horizon commitment")
        records = c.execute("""SELECT boundary_id,receipt_json FROM
            core_activity_boundaries_v1 WHERE world_id=?""", (world_id,)).fetchall()
        ordered = sorted(((_obj(r["receipt_json"]), r["boundary_id"],
                           r["fingerprint"]) for r in c.execute(
            """SELECT boundary_id,fingerprint,receipt_json FROM
                core_activity_boundaries_v1 WHERE world_id=?""", (world_id,))),
            key=lambda item: item[0].get("start_utc", ""))
        v2boundaries = c.execute(f"SELECT * FROM {BOUNDARY_TABLE} WHERE world_id=?",
                                 (world_id,)).fetchall()
        _require(c.execute("""SELECT COUNT(*) FROM core_activity_physical_receipts_v1
            WHERE world_id=?""", (world_id,)).fetchone()[0] == 12 * len(ordered),
                 "Orphaned or duplicated underlying Biology v1 receipts")
        evidence_rows = c.execute(f"SELECT * FROM {RECEIPT_TABLE} WHERE world_id=?",
                                  (world_id,)).fetchall()
        _require(len(v2boundaries) == len(ordered)
                 and len(evidence_rows) == 12 * len(ordered),
                 "Missing/duplicated/orphaned physical v2 boundary or actor")
        bound_by_id = {r["boundary_id"]: r for r in v2boundaries}
        effects = {(r["boundary_id"], r["actor_id"]): _obj(r["receipt_json"])
                   for r in evidence_rows}
        _require(len(bound_by_id) == len(ordered) and len(effects) == len(evidence_rows),
                 "Duplicate signed v2 identity")
        cursor = _utc(enrollment["opening_utc"])
        previous_world = opening["world_json"]
        # Cache only real eat start timestamps, not every full D30/D90 world.
        # Each value is captured from the v2 causal world history (not intent,
        # fingerprint or any other mutable copy of the action's own claim).
        food_start_times = {r["started_at"] for r in c.execute(
            """SELECT DISTINCT started_at FROM core_activity_actions_v1
               WHERE world_id=? AND kind='eat'""", (world_id,))}
        causal_food_start_worlds = {}
        seconds_per_actor = {aid: 0 for aid in sorted(V3_RESIDENTS)}
        day_ends = []
        tick = None
        for boundary, bid, fingerprint in ordered:
            start, end = _utc(boundary.get("start_utc")), _utc(boundary.get("end_utc"))
            duration = int((end - start).total_seconds())
            midnight = datetime.combine(start.date() + timedelta(days=1),
                                        datetime.min.time(), tzinfo=timezone.utc)
            _require(boundary.get("fingerprint") == fingerprint
                     and start == cursor and start < end <= midnight and end <= horizon
                     and duration == boundary.get("elapsed_seconds")
                     and boundary.get("boundary_id") == bid
                     and boundary.get("world_id") == world_id
                     and type(boundary.get("new_tick")) is int
                     and type(boundary.get("old_tick")) is int
                     and boundary["new_tick"] == boundary["old_tick"] + 1
                     and (tick is None or boundary["old_tick"] == tick),
                     "Gapped/double-charged physical UTC interval")
            v2boundary = bound_by_id.get(bid)
            _require(v2boundary is not None and
                     v2boundary["world_before_json"] == previous_world,
                     "World state changed outside signed boundary")
            if start.isoformat() in food_start_times:
                _require(start.isoformat() not in causal_food_start_worlds,
                         "Repeated start UTC in signed food causal history")
                causal_food_start_worlds[start.isoformat()] = v2boundary["world_before_json"]
            world_before = WorldState.model_validate_json(previous_world)
            world_after = WorldState.model_validate_json(v2boundary["world_after_json"])
            _require(world_before.world_id == world_id
                     and world_after.world_id == world_id,
                     "Foreign world in physical v2 evidence")
            event = _row(c, """SELECT kind,at_utc,cause_id,event_json FROM
                core_activity_events_v1 WHERE world_id=? AND event_id=?""",
                (world_id, boundary.get("event_id")), "Core causal boundary event")
            event_json = _obj(event["event_json"])
            details = event_json.get("details", {})
            _require(event["kind"] == "activity.boundary"
                     and event["cause_id"] == bid
                     and event["at_utc"] == end.isoformat()
                     and event_json.get("event_id") == boundary.get("event_id")
                     and event_json.get("world_id") == world_id
                     and event_json.get("cause_id") == bid
                     and isinstance(details, dict)
                     and details.get("start") == start.isoformat()
                     and details.get("end") == end.isoformat()
                     and details.get("elapsed_seconds") == duration,
                     "Unauthenticated causal Core boundary event")
            _require(world_before.simulation_time == start
                     and world_before.simulation_tick == boundary["old_tick"]
                     and world_after.simulation_time == end
                     and world_after.simulation_tick == boundary["new_tick"],
                     "World clock not carried by v2 boundary")
            water_deltas = {}
            all_terminals = []
            _require(_body_hash(list(persons.values())) == boundary.get("before_body_sha256"),
                     "Boundary pre-passive body hash changed")
            seen_v1 = []
            for aid in sorted(V3_RESIDENTS):
                e = effects.get((bid, aid))
                _require(e is not None and e.get("contract_version") == EFFECT_CONTRACT_V2
                         and e.get("world_id") == world_id
                         and e.get("actor_id") == aid
                         and e.get("boundary_id") == bid
                         and e.get("profile_sha256") == enrollment["profile_sha256"]
                         and e.get("from_utc") == start.isoformat()
                         and e.get("to_utc") == end.isoformat()
                         and e.get("elapsed_seconds") == duration,
                         "Missing or forged per-person v2 interval/profile")
                before = _as_body(e["body_before_json"], "before")
                passive = _as_body(e["body_after_passive_json"], "passive")
                complete = _as_body(e["body_after_completion_json"], "completion")
                carry_before = _as_carry(e["carry_before_json"])
                carry_passive = _as_carry(e["carry_after_passive_json"])
                carry_final = _as_carry(e["carry_after_json"])
                _equal(before, persons[aid].body, "previous final -> next opening")
                _require(carry_before == carries[aid], "Carry discontinuity")
                recomputed = before.model_copy(deep=True)
                next_carry = carry_before.model_copy(deep=True)
                PhysicalTimeEngineV1().advance(recomputed, next_carry, duration)
                _equal(passive, recomputed, "pure Biology passive law/rates")
                _require(next_carry == carry_passive == carry_final,
                         "Forged passive carry or completion carry")
                for label, body in (("before", before), ("passive", passive),
                                    ("completion", complete)):
                    _require(e["needs_" + label] == _needs(body)
                             and e["body_" + label + "_sha256"] ==
                                 _hash(body.model_dump_json()),
                             "Forged body digest or typed needs")
                seen_v1.append(_receipt_v1(
                    c, world_id, bid, aid, e, before, passive, carry_passive))
                actor = persons[aid].model_copy(deep=True)
                expected = passive.model_copy(deep=True)
                terminals = _terminal_actions(c, world_id, bid, aid, e, end)
                _require(len(terminals) <= 1,
                         "Occupied resident completed more than one same-time action")
                for t in terminals:
                    all_terminals.append(t["action_id"])
                    _completion(c, world_id, t, expected, world_before, water_deltas, actor,
                                causal_food_start_worlds)
                _equal(complete, expected, "actor-only terminal settlement")
                persons[aid].body = complete
                carries[aid] = carry_final
                seconds_per_actor[aid] += duration
            _require(set(boundary.get("physical_receipt_ids", ())) == set(seen_v1)
                     and len(boundary.get("physical_receipt_ids", ())) == 12
                     and sorted(boundary.get("ending_action_ids", ())) == sorted(all_terminals)
                     and _body_hash(list(persons.values())) == boundary.get("after_body_sha256"),
                     "Boundary does not link all twelve effects/completions")
            # Only elapsed time, tick and signed water consumption mutate the
            # B world itself. Check idle sources too, including after last use.
            world_before.simulation_time = end
            world_before.simulation_tick += 1
            for src, spent in water_deltas.items():
                _require(src in world_after.objects
                         and type(world_before.objects[src].properties.get("water_quantity_ml")) is int
                         and world_before.objects[src].properties["water_quantity_ml"] -
                             world_after.objects[src].properties.get("water_quantity_ml", -1) == spent,
                         "Real water source stock did not debit signed volume")
                world_before.objects[src].properties["water_quantity_ml"] -= spent
            _require(world_before.model_dump_json() == world_after.model_dump_json(),
                     "Unexpected world mutation outside verified physical effects")
            if end == midnight:
                snapshots = c.execute("""SELECT actor_id,state_json FROM
                    core_activity_day_snapshots_v1 WHERE world_id=? AND day_end_utc=?""",
                    (world_id, end.isoformat())).fetchall()
                _require(len(snapshots) == 12
                         and {s["actor_id"] for s in snapshots} == V3_RESIDENTS,
                         "Midnight lacks twelve real resident snapshots")
                for s in snapshots:
                    saved = CharacterState.model_validate_json(s["state_json"])
                    _require(saved.character_id == s["actor_id"]
                             and saved.world_id == world_id,
                             "UTC midnight snapshot actor/world identity mismatch")
                    _equal(saved.body, persons[s["actor_id"]].body,
                           "UTC midnight recorded body")
                day_ends.append(end.isoformat())
            previous_world = v2boundary["world_after_json"]
            cursor, tick = end, boundary["new_tick"]
        _require(cursor == world.simulation_time
                 and (tick is None or tick == world.simulation_tick),
                 "Physical v2 head does not match authoritative clock")
        _require(previous_world == world.model_dump_json(),
                 "Last v2 world not equal persisted world")
        heads = c.execute("""SELECT character_id,state_json FROM character_snapshots
            WHERE world_id=?""", (world_id,)).fetchall()
        _require(len(heads) == 12 and {r["character_id"] for r in heads} == V3_RESIDENTS,
                 "Persisted head has missing/extra bodies")
        for row in heads:
            saved = CharacterState.model_validate_json(row["state_json"])
            _require(saved.character_id == row["character_id"]
                     and saved.world_id == world_id,
                     "Persisted final head actor/world identity mismatch")
            _equal(saved.body, persons[row["character_id"]].body, "persisted final body")
            carry = _row(c, """SELECT contract_version,carry_json,body_snapshot_sha256
                FROM core_activity_physical_carry_v1 WHERE world_id=? AND actor_id=?""",
                (world_id, row["character_id"]), "final persisted carry")
            _require(carry["contract_version"] == "biology.physical_time.v1"
                     and _as_carry(carry["carry_json"]) == carries[row["character_id"]]
                     and carry["body_snapshot_sha256"] == _hash(saved.model_dump_json()),
                     "Physical v2 final carry/body CAS mismatch")
        elapsed = int((cursor - _utc(enrollment["opening_utc"])).total_seconds())
        _require(set(seconds_per_actor.values()) == {elapsed}
                 and len(day_ends) == elapsed // 86400
                 and c.execute("""SELECT COUNT(*) FROM core_activity_day_snapshots_v1
                    WHERE world_id=?""", (world_id,)).fetchone()[0] == len(day_ends) * 12,
                 "Physical duration/day-end census not complete")
        if required_days is not None:
            _require(elapsed == required_days * 86400
                     and len(day_ends) == required_days,
                     "Physical v2 not complete for exact D30/D90")
        return {
            "contract_version": EFFECT_CONTRACT_V2, "world_id": world_id,
            "profile_sha256": enrollment["profile_sha256"],
            "from_utc": enrollment["opening_utc"], "head_utc": cursor.isoformat(),
            "charged_seconds_per_resident": seconds_per_actor,
            "verified_day_end_resident_records": len(day_ends) * 12,
            "complete_day_end_checkpoints": day_ends,
            "boundary_count": len(ordered),
            "measurement_status": "engineering_effects_certified_owner_qa_pending",
            "scientific_claim": False,
        }

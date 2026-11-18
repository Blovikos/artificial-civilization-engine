"""Core #212 signed B livelihood binding inside the existing lifecycle SQLite writer.

No independent connection, clock, domain coefficient, autonomous economic settlement,
or provider-supplied owner receipt.  All public calls are invoked by the exact-gated
ResidentActivityLifecycleV1 under its existing BEGIN IMMEDIATE.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta
from hashlib import sha256

from app.domain.models import CharacterState, WorldState
from app.simulation.b_livelihood_economy_v1 import (
    B_BUY_DURATION_SECONDS, EconomyBLivelihoodOwnerV1,
)
from app.simulation.harvest_body_completion_v1 import complete_harvest_exertion
from app.simulation.owned_food_eat_v1 import (
    OwnedFoodReservationV1, TrustedOwnedFoodDebitV1, authorize_owned_food,
    cancel_owned_food, complete_owned_food,
)
from app.simulation.renewable_resources import RenewableResourceEngine
from app.simulation.resident_activity_economy_v1 import (
    BiologyEconomyCompletionV1, BiologyEconomyResourcesV1,
)
from app.simulation.resident_activity_lifecycle import (
    ActivityStartV1, LivelihoodTermsV1, _start_fingerprint,
)
from app.simulation.timed_harvest import TimedHarvestAuthorization, TimedHarvestRequest
from app.simulation.timed_renewable_harvest import (
    HarvestPhysicalPolicy, TimedRenewableHarvestAuthority,
)


LIVELIHOOD_COMPLETION_CONTRACT = "core.biology_livelihood_completion.v1"
LIVELIHOOD_RESOURCE_CONTRACT = "core.biology_livelihood_resources.v1"
LIVELIHOOD_KINDS = frozenset(("harvest", "buy", "eat"))


def _json(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)


class BiologyLivelihoodResourcesV1(BiologyEconomyResourcesV1):
    """Strict Core resource gate; ownership and stock are owner-authorized."""

    contract_version = LIVELIHOOD_RESOURCE_CONTRACT

    def authorize(self, c, world, actor, kind, claims):
        if kind in LIVELIHOOD_KINDS:
            if (claims or actor.world_id != world.world_id
                    or actor.body.location_id not in world.locations):
                raise ValueError("Livelihood source must be local; no synthetic Core claims")
            return
        return super().authorize(c, world, actor, kind, claims)


class BiologyLivelihoodCompletionV1(BiologyEconomyCompletionV1):
    """Exact-type Core adapter binding Economist #211 and Biology #210."""

    contract_version = LIVELIHOOD_COMPLETION_CONTRACT

    def __init__(self, store, *, manager_fee_minor: int = 20):
        super().__init__(store, manager_fee_minor=manager_fee_minor)
        self.owner = EconomyBLivelihoodOwnerV1(store)

    def install_schema(self, c: sqlite3.Connection, world: WorldState) -> None:
        super().install_schema(c, world)
        self.owner.install_schema(c)
        c.execute("""CREATE TABLE IF NOT EXISTS core_activity_livelihood_intents_v1(
            action_id TEXT PRIMARY KEY, world_id TEXT NOT NULL,
            actor_id TEXT NOT NULL, kind TEXT NOT NULL,
            fingerprint TEXT NOT NULL, terms_json TEXT NOT NULL,
            start_world_json TEXT NOT NULL, start_actor_json TEXT NOT NULL,
            authorization_json TEXT, policy_json TEXT)""")
        c.execute("""CREATE TABLE IF NOT EXISTS core_activity_owned_food_biology_v1(
            action_id TEXT PRIMARY KEY, world_id TEXT NOT NULL,
            reservation_json TEXT NOT NULL)""")
        c.execute("""CREATE TABLE IF NOT EXISTS core_activity_livelihood_receipts_v1(
            action_id TEXT PRIMARY KEY, world_id TEXT NOT NULL,
            receipt_json TEXT NOT NULL)""")

    @staticmethod
    def _food_active(c, world):
        rows = c.execute("""SELECT r.reservation_json
            FROM core_activity_owned_food_biology_v1 r
            JOIN core_activity_actions_v1 a ON a.action_id=r.action_id
            WHERE r.world_id=? AND a.status='active' ORDER BY r.action_id""",
            (world.world_id,)).fetchall()
        return [OwnedFoodReservationV1.model_validate_json(x["reservation_json"])
                for x in rows]

    @staticmethod
    def _intent(c, world, action):
        row = c.execute("""SELECT * FROM core_activity_livelihood_intents_v1
            WHERE world_id=? AND action_id=?""",
            (world.world_id, action["action_id"])).fetchone()
        if (row is None or row["actor_id"] != action["actor_id"]
                or row["kind"] != action["kind"]
                or row["fingerprint"] != action["fingerprint"]):
            raise ValueError("Absent or mutated immutable Core livelihood start")
        terms = json.loads(row["terms_json"])
        # Re-derive the FULL immutable Core request fingerprint, not only the
        # separate owner hold's potentially editable source/offer row.
        # These B kinds have no Core claims or paid_work; their sole signed
        # live handles are the versioned livelihood dataclass below.
        start = datetime.fromisoformat(action["started_at"])
        end = datetime.fromisoformat(action["ends_at"])
        elapsed = int((end - start).total_seconds())
        if (elapsed <= 0 or timedelta(seconds=elapsed) != end-start
                or _start_fingerprint(ActivityStartV1(
                    world.world_id, action["action_id"],action["actor_id"],
                    action["kind"],start,elapsed,
                    phase_order=action["phase_order"],
                    livelihood=LivelihoodTermsV1(**terms))) != action["fingerprint"]):
            raise ValueError("Mutable B livelihood handles or elapsed terms violate signed start")
        start_world = WorldState.model_validate_json(row["start_world_json"])
        start_actor = CharacterState.model_validate_json(row["start_actor_json"])
        if (start_world.world_id != world.world_id
                or start_actor.world_id != world.world_id
                or start_actor.character_id != action["actor_id"]
                or start_world.simulation_time.isoformat() != action["started_at"]
                or start_actor.body.location_id not in start_world.locations):
            raise ValueError("Livelihood start actor/world provenance mismatched")
        return row, terms, start_world, start_actor

    def authorize_start(self, c, world, actor, req):
        if req.kind not in LIVELIHOOD_KINDS:
            return super().authorize_start(c, world, actor, req)
        terms = req.livelihood
        if terms is None or req.claims or req.paid_work is not None:
            raise ValueError("Missing exclusive typed livelihood start")
        fingerprint = _start_fingerprint(req)
        authorization_json = policy_json = None
        if req.kind == "buy":
            if (terms.offer_id is None or any(x is not None for x in
                    (terms.stack_id, terms.source_id, terms.organization_id,
                     terms.facility_id, terms.contract_id, terms.quantity,
                     terms.local_day)) or req.duration_seconds != B_BUY_DURATION_SECONDS):
                raise ValueError("B buy requires only the signed local offer and owner duration")
            bound = self.owner.authorize_purchase_start(
                c, world, actor, action_id=req.action_id, fingerprint=fingerprint,
                offer_id=terms.offer_id, duration_seconds=req.duration_seconds)
            if bound.duration_seconds != req.duration_seconds or bound.actor_id != actor.character_id:
                raise ValueError("Economy B buy authority mismatch")
        elif req.kind == "eat":
            if (terms.stack_id is None or any(x is not None for x in
                    (terms.offer_id, terms.source_id, terms.organization_id,
                     terms.facility_id, terms.contract_id, terms.quantity,
                     terms.local_day))):
                raise ValueError("B eat requires only a paid owned stack")
            paid = self.owner.authorize_eat_start(
                c, world, actor, action_id=req.action_id, fingerprint=fingerprint,
                stack_id=terms.stack_id, duration_seconds=req.duration_seconds)
            reservation = authorize_owned_food(
                world, actor, req.action_id, paid.stack, paid.purchase,
                self._food_active(c, world))
            if reservation.duration_seconds != req.duration_seconds:
                raise ValueError("Biology and Economy food duration disagree")
            c.execute("""INSERT INTO core_activity_owned_food_biology_v1
                (action_id,world_id,reservation_json) VALUES(?,?,?)""",
                (req.action_id, world.world_id, reservation.model_dump_json()))
        else:
            if (not all((terms.source_id, terms.organization_id, terms.facility_id,
                         terms.contract_id))
                    or type(terms.quantity) is not int or terms.quantity <= 0
                    or type(terms.local_day) is not int or terms.local_day < 0
                    or terms.offer_id is not None or terms.stack_id is not None):
                raise ValueError("B harvest requires exact signed source, day and paid contract")
            request = TimedHarvestRequest(
                source_id=terms.source_id, organization_id=terms.organization_id,
                facility_id=terms.facility_id, local_day=terms.local_day,
                quantity=terms.quantity)
            source = RenewableResourceEngine._source(c, request.source_id)
            policy = TimedRenewableHarvestAuthority._policy(
                world, source.resource_type, source.unit)
            authorization = self.owner.harvest._inspect(c, world, actor, request)
            if authorization.duration_seconds != req.duration_seconds:
                raise ValueError("Harvest duration is not Biology-authorized")
            bound = self.owner.authorize_harvest_start(
                c, world, actor, action_id=req.action_id, fingerprint=fingerprint,
                contract_id=terms.contract_id, request=request,
                duration_seconds=req.duration_seconds)
            if bound.duration_seconds != req.duration_seconds or bound.actor_id != actor.character_id:
                raise ValueError("Harvest payroll and signed physical duration differ")
            authorization_json = authorization.model_dump_json()
            policy_json = policy.model_dump_json()
        c.execute("""INSERT INTO core_activity_livelihood_intents_v1
            (action_id,world_id,actor_id,kind,fingerprint,terms_json,
             start_world_json,start_actor_json,authorization_json,policy_json)
            VALUES(?,?,?,?,?,?,?,?,?,?)""",
            (req.action_id, world.world_id, actor.character_id, req.kind,
             fingerprint, _json(terms.__dict__), world.model_dump_json(),
             actor.model_dump_json(), authorization_json, policy_json))
        return None

    def validate_active(self, c, world, actor, action):
        if action["kind"] not in LIVELIHOOD_KINDS:
            return super().validate_active(c, world, actor, action)
        row, terms, start_world, start_actor = self._intent(c, world, action)
        if (actor.character_id != start_actor.character_id
                or actor.body.location_id != start_actor.body.location_id):
            raise ValueError("Occupied B actor moved or changed location")
        tables = {
            "harvest": ("economy_b_harvest_bindings_v1", "actor_id"),
            "buy": ("economy_b_purchase_intents_v1", "actor_id"),
            "eat": ("economy_b_eat_claims_v1", "actor_id"),
        }
        name, actor_col = tables[action["kind"]]
        binding = c.execute(
            f"SELECT * FROM {name} WHERE action_id=? AND world_id=?",
            (action["action_id"], world.world_id)).fetchone()
        if (binding is None or binding[actor_col] != actor.character_id
                or binding["fingerprint"] != action["fingerprint"]
                or binding["state"] != "active"):
            raise ValueError("Missing signed Economy active hold or changed fingerprint")
        if action["kind"] == "eat":
            reservations = [x for x in self._food_active(c, world)
                            if x.action_id == action["action_id"]]
            if (len(reservations) != 1 or reservations[0].actor_id != actor.character_id
                    or reservations[0].stack_id != terms["stack_id"]
                    or reservations[0].due_at.isoformat() != action["ends_at"]):
                raise ValueError("Biology food start reservation missing or changed")
        elif action["kind"] == "buy":
            if (binding["offer_id"] != terms["offer_id"]
                    or binding["location_id"] != actor.body.location_id
                    or binding["started_at"] != action["started_at"]
                    or binding["ends_at"] != action["ends_at"]):
                raise ValueError("B buy signed public offer/interval changed")
        elif (binding["starts_at"] != action["started_at"]
              or binding["ends_at"] != action["ends_at"]
              or binding["start_world_sha256"] !=
              sha256(row["start_world_json"].encode()).hexdigest()
              or binding["start_actor_sha256"] !=
              sha256(row["start_actor_json"].encode()).hexdigest()
              or row["authorization_json"] != binding["authorization_json"]):
            raise ValueError("B harvest start-state hash or physical terms changed")

    def complete(self, c, world, actor, action):
        if action["kind"] not in LIVELIHOOD_KINDS:
            return super().complete(c, world, actor, action)
        self.validate_active(c, world, actor, action)
        row, terms, start_world, start_actor = self._intent(c, world, action)
        if world.simulation_time != datetime.fromisoformat(action["ends_at"]):
            raise ValueError("B livelihood completion requires genuine real duration")
        if action["kind"] == "buy":
            purchase = self.owner.complete_purchase(
                c, world, actor, action_id=action["action_id"], offer_id=terms["offer_id"])
            receipt_ids = (purchase.receipt_id,)
            record = {"economy": purchase.__dict__}
        elif action["kind"] == "eat":
            reservations = self._food_active(c, world)
            matches = [x for x in reservations if x.action_id == action["action_id"]]
            if len(matches) != 1:
                raise ValueError("B eaten stock lost trusted start reservation")
            debit = self.owner.debit_eaten_food(
                c, world, actor, action_id=action["action_id"], stack_id=terms["stack_id"])
            trusted = TrustedOwnedFoodDebitV1.model_validate(debit.__dict__)
            physical = complete_owned_food(world, actor, matches[0], trusted, reservations)
            bio_id = "biology:b-owned-food:" + action["action_id"]
            receipt_ids = (debit.debit_receipt_id, bio_id)
            record = {"economy": trusted.model_dump(mode="json"),
                      "biology": physical.model_dump(mode="json")}
        else:
            authorization = TimedHarvestAuthorization.model_validate_json(
                row["authorization_json"])
            policy = HarvestPhysicalPolicy.model_validate_json(row["policy_json"])
            source = RenewableResourceEngine._source(c, terms["source_id"])
            if (TimedRenewableHarvestAuthority._policy(
                    start_world, source.resource_type, source.unit) != policy
                    or authorization.labor_intensity != policy.labor_intensity
                    or authorization.duration_seconds !=
                    int((world.simulation_time - start_world.simulation_time).total_seconds())):
                raise ValueError("Harvest policy/source or frozen elapsed physical terms changed")
            income = self.owner.complete_harvest(
                c, start_world, start_actor, world, action_id=action["action_id"])
            physical = complete_harvest_exertion(
                actor, signed_policy=policy, authorization=authorization,
                action_id=action["action_id"],
                started_at=start_world.simulation_time,
                completed_at=world.simulation_time)
            bio_id = "biology:b-harvest-body:" + action["action_id"]
            receipt_ids = (income.receipt_id, bio_id)
            record = {"economy": income.__dict__,
                      "biology": physical.model_dump(mode="json")}
        c.execute("""INSERT INTO core_activity_livelihood_receipts_v1
            (action_id,world_id,receipt_json) VALUES(?,?,?)""",
            (action["action_id"], world.world_id,
             _json({"action_id":action["action_id"],
                    "kind":action["kind"], "completed_at":world.simulation_time,
                    "domain_receipt_ids":receipt_ids, **record})))
        return receipt_ids

    def cancel(self, c, world, action):
        if action["kind"] not in LIVELIHOOD_KINDS:
            return super().cancel(c, world, action)
        self.validate_active(c, world, action_actor(c, world, action), action)
        if action["kind"] == "buy":
            self.owner.cancel_purchase(
                c, world, action_id=action["action_id"],
                fingerprint=action["fingerprint"])
        elif action["kind"] == "harvest":
            self.owner.cancel_harvest(
                c, world, action_id=action["action_id"],
                fingerprint=action["fingerprint"])
        else:
            reservations = self._food_active(c, world)
            matches = [x for x in reservations if x.action_id == action["action_id"]]
            if len(matches) != 1:
                raise ValueError("No Biology-owned food hold to cancel")
            cancel_owned_food(matches[0], reservations)
            self.owner.cancel_eat(
                c, world, action_id=action["action_id"],
                fingerprint=action["fingerprint"])


def action_actor(c, world, action):
    row = c.execute("""SELECT state_json FROM character_snapshots
        WHERE world_id=? AND character_id=?""",
        (world.world_id, action["actor_id"])).fetchone()
    if row is None:
        raise ValueError("Cannot cancel B action without its persisted actor")
    return CharacterState.model_validate_json(row["state_json"])

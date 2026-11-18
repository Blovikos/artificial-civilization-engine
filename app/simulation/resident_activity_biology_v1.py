"""Core-owned one-writer bindings for Biology #183; no financial action support.

Only the trusted ResidentActivityLifecycleV1 invokes this module. Finite source
debits and physical receipts never originate from provider JSON or observers.
"""
from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
import json
import sqlite3

from app.domain.models import CharacterState, WorldState
from app.simulation.causal_time import V3_RESIDENTS
from app.simulation.finite_drink_v1 import (
    FINITE_DRINK_CONTRACT_V1, FiniteDrinkRequestV1,
    FiniteDrinkReservationV1, TrustedDrinkGrantV1,
    authorize_drink, complete_drink, cancel_drink,
)
from app.simulation.physical_time_v1 import (
    PHYSICAL_TIME_CONTRACT_V1, PhysicalTimeCarryV1, PhysicalTimeEngineV1,
)


def _digest(value: str) -> str:
    return sha256(value.encode("utf-8")).hexdigest()


class BiologyPhysicalTimeAdapterV1:
    contract_version = PHYSICAL_TIME_CONTRACT_V1

    def __init__(self, engine: PhysicalTimeEngineV1 | None = None):
        self.engine = engine or PhysicalTimeEngineV1()

    def install_carries(self, c: sqlite3.Connection, world: WorldState, *, fresh: bool) -> None:
        c.execute("""CREATE TABLE IF NOT EXISTS core_activity_physical_carry_v1(
            world_id TEXT NOT NULL, actor_id TEXT NOT NULL,
            contract_version TEXT NOT NULL, carry_json TEXT NOT NULL,
            body_snapshot_sha256 TEXT NOT NULL,
            PRIMARY KEY(world_id,actor_id))""")
        c.execute("""CREATE TABLE IF NOT EXISTS core_activity_physical_receipts_v1(
            world_id TEXT NOT NULL, boundary_id TEXT NOT NULL,
            actor_id TEXT NOT NULL, receipt_json TEXT NOT NULL,
            PRIMARY KEY(world_id,boundary_id,actor_id))""")
        saved = c.execute("SELECT character_id,state_json FROM character_snapshots WHERE world_id=?",
                          (world.world_id,)).fetchall()
        if len(saved) != 12 or {row["character_id"] for row in saved} != V3_RESIDENTS:
            raise ValueError("Biology migration requires twelve persisted resident bodies")
        existing = c.execute("SELECT actor_id FROM core_activity_physical_carry_v1 WHERE world_id=?",
                             (world.world_id,)).fetchall()
        if fresh and existing:
            raise ValueError("Unexpected pre-existing physical carry during migration")
        if fresh:
            for row in saved:
                carry = PhysicalTimeCarryV1()
                c.execute("INSERT INTO core_activity_physical_carry_v1 VALUES(?,?,?,?,?)",
                          (world.world_id, row["character_id"], self.contract_version,
                           carry.model_dump_json(), _digest(row["state_json"])))
        self.validate_carries(c, world, [
            CharacterState.model_validate_json(row["state_json"]) for row in saved
        ])

    def validate_carries(self, c: sqlite3.Connection, world: WorldState,
                         people: list[CharacterState]) -> None:
        rows = c.execute("SELECT * FROM core_activity_physical_carry_v1 WHERE world_id=?",
                         (world.world_id,)).fetchall()
        by_id = {p.character_id: p for p in people}
        if len(rows) != 12 or set(by_id) != V3_RESIDENTS or {r["actor_id"] for r in rows} != V3_RESIDENTS:
            raise ValueError("Incomplete or foreign Biology v1 carry population")
        for row in rows:
            if row["contract_version"] != self.contract_version:
                raise ValueError("Unknown persisted Biology carry contract")
            PhysicalTimeCarryV1.model_validate_json(row["carry_json"])
            if row["body_snapshot_sha256"] != _digest(by_id[row["actor_id"]].model_dump_json()):
                raise ValueError("Biology carry/body checkpoint CAS mismatch")

    def advance_all(self, people: list[CharacterState], seconds: int,
                    at_utc: datetime) -> None:
        raise ValueError("Biology v1 requires connection-bound persisted carry")

    def advance_all_persisted(self, c: sqlite3.Connection, world: WorldState,
                              people: list[CharacterState], seconds: int,
                              at_utc: datetime, boundary_id: str) -> tuple[str, ...]:
        if type(seconds) is not int or seconds <= 0:
            raise ValueError("No free or duplicate passive physical time")
        self.validate_carries(c, world, people)
        receipts = []
        for actor in sorted(people, key=lambda p: p.character_id):
            row = c.execute("""SELECT carry_json FROM core_activity_physical_carry_v1
                WHERE world_id=? AND actor_id=?""",
                (world.world_id, actor.character_id)).fetchone()
            carry = PhysicalTimeCarryV1.model_validate_json(row["carry_json"])
            before = actor.body.model_dump_json()
            result = self.engine.advance(actor.body, carry, seconds)
            after = actor.body.model_dump_json()
            c.execute("""UPDATE core_activity_physical_carry_v1
                SET carry_json=?,body_snapshot_sha256=?
                WHERE world_id=? AND actor_id=? AND contract_version=?""",
                (carry.model_dump_json(), _digest(actor.model_dump_json()),
                 world.world_id, actor.character_id, self.contract_version))
            receipt_id = "biology:interval:" + _digest(
                world.world_id + ":" + boundary_id + ":" + actor.character_id)
            receipt = {
                "receipt_id": receipt_id, "contract_version": self.contract_version,
                "world_id": world.world_id, "actor_id": actor.character_id,
                "boundary_id": boundary_id, "from_utc": world.simulation_time.isoformat(),
                "to_utc": at_utc.isoformat(), "elapsed_seconds": seconds,
                "body_before_sha256": _digest(before), "body_after_sha256": _digest(after),
                "carry_after": carry.model_dump(mode="json"),
                "stage_change": result.stage_change,
                "development": result.development, "adaptation": result.adaptation,
            }
            c.execute("""INSERT INTO core_activity_physical_receipts_v1
                (world_id,boundary_id,actor_id,receipt_json) VALUES(?,?,?,?)""",
                (world.world_id,boundary_id,actor.character_id,
                 json.dumps(receipt,sort_keys=True,default=str)))
            receipts.append(receipt_id)
        return tuple(receipts)

    def rebind_carry(self, c: sqlite3.Connection, world: WorldState,
                     actor: CharacterState) -> None:
        updated = c.execute("""UPDATE core_activity_physical_carry_v1
            SET body_snapshot_sha256=? WHERE world_id=? AND actor_id=?
            AND contract_version=?""",
            (_digest(actor.model_dump_json()),world.world_id,
             actor.character_id,self.contract_version))
        if updated.rowcount != 1:
            raise ValueError("Missing physical carry during completed action")


class BiologyActivityCompletionV1:
    contract_version = "biology.activity_completion.v1"

    def install_schema(self, c: sqlite3.Connection, world: WorldState) -> None:
        c.execute("""CREATE TABLE IF NOT EXISTS core_activity_drink_reservations_v1(
            action_id TEXT PRIMARY KEY, world_id TEXT NOT NULL,
            source_id TEXT NOT NULL, reservation_json TEXT NOT NULL)""")
        c.execute("""CREATE TABLE IF NOT EXISTS core_activity_drink_grants_v1(
            grant_id TEXT PRIMARY KEY, world_id TEXT NOT NULL,
            source_id TEXT NOT NULL, owner_id TEXT NOT NULL, grantee_id TEXT NOT NULL,
            expires_at TEXT NOT NULL, revoked INTEGER NOT NULL DEFAULT 0 CHECK(revoked IN (0,1)))""")
        c.execute("""CREATE TABLE IF NOT EXISTS core_activity_biology_completions_v1(
            action_id TEXT PRIMARY KEY, world_id TEXT NOT NULL,
            receipt_id TEXT NOT NULL UNIQUE, receipt_json TEXT NOT NULL)""")

    def _reservations(self, c: sqlite3.Connection, world: WorldState) -> list[FiniteDrinkReservationV1]:
        rows = c.execute("""SELECT r.reservation_json FROM core_activity_drink_reservations_v1 r
            JOIN core_activity_actions_v1 a ON a.action_id=r.action_id
            WHERE r.world_id=? AND a.status='active' ORDER BY r.action_id""",
            (world.world_id,)).fetchall()
        return [FiniteDrinkReservationV1.model_validate_json(r["reservation_json"]) for r in rows]

    def _grants(self, c: sqlite3.Connection, world: WorldState) -> list[TrustedDrinkGrantV1]:
        rows = c.execute("""SELECT * FROM core_activity_drink_grants_v1
            WHERE world_id=? AND revoked=0 AND expires_at>=? ORDER BY grant_id""",
            (world.world_id,world.simulation_time.isoformat())).fetchall()
        return [TrustedDrinkGrantV1(
            grant_id=r["grant_id"],world_id=r["world_id"],
            source_object_id=r["source_id"],owner_character_id=r["owner_id"],
            grantee_character_id=r["grantee_id"],
        ) for r in rows]

    def authorize_start(self, c: sqlite3.Connection, world: WorldState,
                        actor: CharacterState, req) -> FiniteDrinkReservationV1 | None:
        if req.kind == "sleep":
            if req.duration_seconds != 7200:
                raise ValueError("Sleep credit requires exactly 7200 real seconds")
            return None
        if req.kind != "drink" or len(req.claims) != 1:
            raise ValueError("Unsupported Biology activity or missing typed source claim")
        claim = req.claims[0]
        if not claim.resource_key.startswith("water:") or not claim.resource_key[6:]:
            raise ValueError("Finite drink requires a source-object identity")
        source_id = claim.resource_key[6:]
        request = FiniteDrinkRequestV1(world_id=req.world_id,actor_id=req.actor_id,
                                      action_id=req.action_id,source_object_id=source_id)
        reservation = authorize_drink(
            world,actor,request,self._reservations(c,world),self._grants(c,world))
        if req.duration_seconds != reservation.duration_seconds or claim.units != reservation.volume_ml:
            raise ValueError("Provider cannot choose water portion or duration")
        return reservation

    def persist_start(self, c: sqlite3.Connection, world: WorldState,
                      reservation: FiniteDrinkReservationV1 | None) -> None:
        if reservation is not None:
            c.execute("INSERT INTO core_activity_drink_reservations_v1 VALUES(?,?,?,?)",
                      (reservation.action_id,world.world_id,reservation.source_object_id,
                       reservation.model_dump_json()))

    def validate_active(self, c: sqlite3.Connection, world: WorldState,
                        actor: CharacterState, action) -> None:
        if action["kind"] != "drink":
            return
        reservations = self._reservations(c,world)
        matches = [r for r in reservations if r.action_id == action["action_id"]]
        if len(matches) != 1:
            raise ValueError("Active drink lost authoritative reservation")
        r = matches[0]
        candidate = authorize_drink(
            world, actor, FiniteDrinkRequestV1(world_id=world.world_id,
            actor_id=actor.character_id,action_id=r.action_id,
            source_object_id=r.source_object_id),
            [x for x in reservations if x.action_id != r.action_id], self._grants(c,world))
        for field in ("location_id","source_owner_id","access_kind","grant_id",
                      "origin_receipt","volume_ml","source_capacity_ml",
                      "duration_seconds","thirst_relief"):
            if getattr(candidate,field) != getattr(r,field):
                raise ValueError("Drink terms or access changed while occupied")

    def complete(self, c: sqlite3.Connection, world: WorldState,
                 actor: CharacterState, action) -> tuple[str, ...]:
        if world.simulation_time != datetime.fromisoformat(action["ends_at"]):
            raise ValueError("Biology completion not at exact due")
        if action["kind"] == "sleep":
            if (datetime.fromisoformat(action["ends_at"]) -
                    datetime.fromisoformat(action["started_at"])).total_seconds() != 7200:
                raise ValueError("Cannot grant incomplete rest")
            before = actor.body.energy
            actor.body.energy = min(1.0, before + 0.25)
            details = {"energy_before":before,"energy_after":actor.body.energy,
                       "energy_credit":actor.body.energy-before,"elapsed_seconds":7200}
        elif action["kind"] == "drink":
            active = self._reservations(c,world)
            matches = [r for r in active if r.action_id == action["action_id"]]
            if len(matches) != 1:
                raise ValueError("Missing reserved water on completion")
            details = complete_drink(world,actor,matches[0],active,self._grants(c,world)).model_dump(mode="json")
        else:
            raise ValueError("Financial or unsupported completion forbidden")
        receipt_id = "biology:complete:" + _digest(world.world_id + ":" + action["action_id"])
        c.execute("INSERT INTO core_activity_biology_completions_v1 VALUES(?,?,?,?)",
                  (action["action_id"],world.world_id,receipt_id,
                   json.dumps({"contract_version":self.contract_version,
                     "action_id":action["action_id"],"kind":action["kind"],
                     "completed_at":world.simulation_time.isoformat(),
                     "details":details},sort_keys=True,default=str)))
        return (receipt_id,)

    def cancel(self, c: sqlite3.Connection, world: WorldState, action) -> None:
        if action["kind"] == "drink":
            active = self._reservations(c,world)
            matches = [r for r in active if r.action_id == action["action_id"]]
            if len(matches) != 1:
                raise ValueError("Cannot cancel unknown drink claim")
            cancel_drink(matches[0], active)


class BiologyResourcesV1:
    """Source-backed sleep capacity; no fictional beds or claim for bare sleep."""

    contract_version = "core.biology_resources.v1"

    def authorize(self, c: sqlite3.Connection, world: WorldState,
                  actor: CharacterState, kind: str, claims) -> None:
        if actor.world_id != world.world_id or actor.body.location_id not in world.locations:
            raise ValueError("Actor absent from lawful physical location")
        if kind == "drink":
            raise ValueError("Drink access must use finite Biology reservation")
        if kind != "sleep":
            raise ValueError("No economic activity authorized by Biology resources")
        for claim in claims:
            self._bed(world, actor, claim.resource_key)
            if claim.units != 1:
                raise ValueError("One sleeper must occupy exactly one bed slot")

    @staticmethod
    def _bed(world: WorldState, actor: CharacterState, key: str):
        if not key.startswith("bed:") or not key[4:]:
            raise ValueError("Unknown sleep resource")
        source = world.objects.get(key[4:])
        if source is None or source.location_id != actor.body.location_id:
            raise ValueError("Bed not present at actor location")
        if source.properties.get("sleep_asset_type") != "bed":
            raise ValueError("Claimed resource is not a verified bed")
        if (source.owner_character_id != actor.character_id and not (
                source.owner_character_id is None
                and source.properties.get("sleep_access_policy") == "public")):
            raise ValueError("Owned bed requires lawful access")
        capacity = source.properties.get("sleep_capacity_slots")
        if type(capacity) is not int or not 1 <= capacity <= 100:
            raise ValueError("No trusted bed slot capacity")
        return capacity

    def capacity(self, c: sqlite3.Connection, world: WorldState,
                 actor: CharacterState, resource_key: str) -> int:
        return self._bed(world, actor, resource_key)


class BiologyNoDueV1:
    """ONLY isolated, finance-free opt-in physical worlds, not an economic runner."""

    contract_version = "core.biology_no_due.v1"

    def next_due_at(self, c: sqlite3.Connection, world: WorldState):
        if (type(world.properties.get("core_activity_physical_only_no_economy_v1")) is not int
                or world.properties["core_activity_physical_only_no_economy_v1"] != 1):
            raise ValueError("No-due adapter requires explicit physical-only world declaration")
        return None

    def next_opportunity_at(self, c: sqlite3.Connection, world: WorldState):
        return None

    def settle_progress(self, c: sqlite3.Connection, world: WorldState,
                        end_utc: datetime, seconds: int, boundary_id: str):
        return ()

    def settle_due(self, c: sqlite3.Connection, world: WorldState,
                   end_utc: datetime, boundary_id: str):
        return ()

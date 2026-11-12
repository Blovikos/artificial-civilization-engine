"""Manager-controlled, transactionally enforced firm production continuity.

A recorded loan default suspends only NEW production orders, never existing
workers' entitlements, settlement, sales, contractual repayment or inventory.
Manager-requested pauses survive restarts; no blanket automatic liquidation.
"""
from __future__ import annotations

from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field

from app.domain.models import EventType, WorldEvent
from app.domain.organization import OrganizationStatus
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.enterprise_debt_exposure import own_debt_exposure
from app.simulation.organizations import OrganizationEngine
from app.simulation.supply_chain import SupplyChainEngine


class ProductionContinuity(BaseModel):
    model_config=ConfigDict(extra="forbid")
    world_id: str
    organization_id: str
    manager_paused: bool = False
    blocked_by_default: bool = False
    new_orders_allowed: bool = True
    revision: int = Field(default=0,ge=0)
    reason: str = Field(default="",max_length=240)


class ProductionContinuityEngine:
    def __init__(self, store: SQLiteStore):
        self.store=store
        with store._connect() as c:
            c.execute("""CREATE TABLE IF NOT EXISTS enterprise_production_pauses(
                world_id TEXT NOT NULL,
                organization_id TEXT NOT NULL,
                manager_paused INTEGER NOT NULL CHECK(manager_paused IN (0,1)),
                reason TEXT NOT NULL,
                revision INTEGER NOT NULL CHECK(revision>=0),
                PRIMARY KEY(world_id,organization_id))""")
            c.execute("""CREATE TABLE IF NOT EXISTS enterprise_production_pause_actions(
                world_id TEXT NOT NULL,
                idempotency_key TEXT NOT NULL,
                organization_id TEXT NOT NULL,
                manager_character_id TEXT NOT NULL,
                paused INTEGER NOT NULL,
                reason TEXT NOT NULL,
                result_json TEXT NOT NULL,
                PRIMARY KEY(world_id,idempotency_key))""")

    @staticmethod
    def _status(c, world_id: str, organization_id: str, at: datetime) -> ProductionContinuity:
        org=OrganizationEngine._org(c,organization_id)
        if org.world_id!=world_id:
            raise ValueError("Firm production policy cannot cross worlds.")
        exists=c.execute("""SELECT 1 FROM sqlite_master WHERE
            type='table' AND name='enterprise_production_pauses'""").fetchone()
        row=(c.execute("""SELECT manager_paused,reason,revision
            FROM enterprise_production_pauses
            WHERE world_id=? AND organization_id=?""",
            (world_id,organization_id)).fetchone() if exists else None)
        manager_paused=bool(row["manager_paused"]) if row else False
        defaulted=own_debt_exposure(c,world_id,organization_id,at).credit_frozen
        return ProductionContinuity(world_id=world_id,organization_id=organization_id,
            manager_paused=manager_paused,blocked_by_default=defaulted,
            new_orders_allowed=(not manager_paused and not defaulted
                                 and org.status==OrganizationStatus.ACTIVE),
            revision=int(row["revision"]) if row else 0,
            reason=row["reason"] if row else "")

    def status(self, world_id: str, organization_id: str, at: datetime) -> ProductionContinuity:
        if not isinstance(at,datetime):
            raise ValueError("Production policy requires virtual time.")
        with self.store._connect() as c:
            return self._status(c,world_id,organization_id,at)

    def set_paused(self, world_id: str, organization_id: str, manager_character_id: str,
                   paused: bool, reason: str, at: datetime,
                   idempotency_key: str) -> ProductionContinuity:
        if (type(paused) is not bool or not isinstance(reason,str)
                or len(reason)>240 or not idempotency_key
                or len(idempotency_key)>160):
            raise ValueError("Invalid bounded production policy request.")
        with self.store._connect() as c:
            c.execute("BEGIN IMMEDIATE")
            org=OrganizationEngine._org(c,organization_id)
            if org.world_id!=world_id:
                raise ValueError("Production policy cannot cross worlds.")
            OrganizationEngine._manager(c,organization_id,manager_character_id)
            old=c.execute("""SELECT * FROM enterprise_production_pause_actions
                WHERE world_id=? AND idempotency_key=?""",
                (world_id,idempotency_key)).fetchone()
            if old:
                if (old["organization_id"],old["manager_character_id"],
                        bool(old["paused"]),old["reason"])!=(
                            organization_id,manager_character_id,paused,reason):
                    raise ValueError("Production action key reused with different terms.")
                return ProductionContinuity.model_validate_json(old["result_json"])
            if at!=SupplyChainEngine._world(c,world_id).simulation_time:
                raise ValueError("Production control must use authoritative virtual time.")
            if org.status==OrganizationStatus.DISSOLVED:
                raise ValueError("Dissolved firms cannot change production operations.")
            previous=self._status(c,world_id,organization_id,at)
            revision=previous.revision+(int(previous.manager_paused!=paused))
            c.execute("""INSERT INTO enterprise_production_pauses
                (world_id,organization_id,manager_paused,reason,revision)
                VALUES(?,?,?,?,?)
                ON CONFLICT(world_id,organization_id) DO UPDATE SET
                    manager_paused=excluded.manager_paused,
                    reason=excluded.reason,
                    revision=excluded.revision""",
                    (world_id,organization_id,int(paused),reason,revision))
            current=self._status(c,world_id,organization_id,at)
            c.execute("""INSERT INTO enterprise_production_pause_actions
                VALUES(?,?,?,?,?,?,?)""",(world_id,idempotency_key,
                organization_id,manager_character_id,int(paused),reason,
                current.model_dump_json()))
            if previous.manager_paused!=paused:
                self.store._insert_event(c,WorldEvent(
                    world_id=world_id,
                    event_type=EventType.ENTERPRISE_PRODUCTION_POLICY_CHANGED,
                    occurred_at=at,actor_character_id=manager_character_id,
                    payload={"organization_id":organization_id,
                             "manager_paused":paused,"revision":revision,
                             "new_orders_allowed":current.new_orders_allowed}))
            return current

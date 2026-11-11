"""Private, voluntary physical recovery using real causal SimulationEngine sleep.

An actor policy sees only their own body state; its proposals create no resources,
wages or outcomes directly. The engine advances world time and every inhabitant's
physiology, conserving the serialized time spent on overlapping rest requests.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Protocol
from uuid import uuid5, NAMESPACE_URL
from pydantic import BaseModel, ConfigDict, Field

from app.domain.models import ActionProposal, CharacterState, WorldState
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.engine import SimulationEngine


class RecoveryRequest(BaseModel):
    model_config=ConfigDict(extra="forbid")
    actor_id: str
    location_id: str
    energy: float = Field(ge=0,le=1)
    hunger: float = Field(ge=0,le=1)
    health: float = Field(ge=0,le=1)
    local_day: int = Field(ge=0)
    visible_public_food_ids: list[str] = Field(default_factory=list)


class RecoveryChoice(BaseModel):
    action: Literal["sleep","eat","no_action"]
    object_id: str | None = None


class RecoveryProvider(Protocol):
    def decide(self,request: RecoveryRequest) -> RecoveryChoice: ...


class FatigueRecoveryProvider:
    """Rest is optional and costs real world time; no forced energy topping-up."""
    def decide(self,request: RecoveryRequest) -> RecoveryChoice:
        if request.hunger>0.6 and request.visible_public_food_ids:
            return RecoveryChoice(action="eat",
                object_id=sorted(request.visible_public_food_ids)[0])
        if request.energy<0.55 and request.health>0:
            return RecoveryChoice(action="sleep")
        return RecoveryChoice(action="no_action")


@dataclass(frozen=True)
class RecoveryDay:
    slept: int
    ate: int
    declined: int
    rejected: int


class DailyPersonalRecovery:
    """Once-per-character/day care without double-sleeping on a crash replay.

    Successful actions are durably deduplicated by deterministic action_id in
    the authoritative action_results table; the auxiliary observation ledger
    is not relied upon for safety. The existing SimulationEngine is the sole
    authority for physical recovery, time and concurrent inhabitant needs.
    """
    def __init__(self,store: SQLiteStore,provider: RecoveryProvider | None=None):
        self.store=store
        self.provider=provider or FatigueRecoveryProvider()
        self.engine=SimulationEngine(store)
        with self.store._connect() as c:
            c.execute("""CREATE TABLE IF NOT EXISTS daily_recovery_decisions(
                world_id TEXT NOT NULL,actor_id TEXT NOT NULL,local_day INTEGER NOT NULL,
                decision TEXT NOT NULL,action_id TEXT,
                PRIMARY KEY(world_id,actor_id,local_day))""")

    def run_day(self,world: WorldState,day: int,actors: list[str]) -> RecoveryDay:
        if type(day) is not int or day<0 or len(actors)!=len(set(actors)):
            raise ValueError("Recovery day and actor IDs must be unique and valid.")
        slept=ate=declined=rejected=0
        for actor_id in sorted(actors):
            action_id=str(uuid5(NAMESPACE_URL,
                f"ace:recovery:{world.world_id}:{actor_id}:{day}"))
            with self.store._connect() as c:
                prior=c.execute("""SELECT decision FROM daily_recovery_decisions WHERE
                    world_id=? AND actor_id=? AND local_day=?""",
                    (world.world_id,actor_id,day)).fetchone()
                committed=c.execute("SELECT 1 FROM action_results WHERE action_id=?",
                                    (action_id,)).fetchone()
            if prior or committed:
                # If a step committed before this observer journal was written,
                # the action_results entry still forbids repeating physical rest.
                continue
            actor=self.store.load_character(actor_id)
            if actor is None or actor.world_id!=world.world_id:
                raise ValueError("Recovery actor must be persisted in this world.")
            visible_food=[item.object_id for item in world.objects.values()
                if item.location_id==actor.body.location_id
                and item.owner_character_id is None
                and item.properties.get("consumable_type")=="food"
                and type(item.properties.get("quantity")) is int
                and item.properties["quantity"]>0]
            req=RecoveryRequest(actor_id=actor_id,location_id=actor.body.location_id,
                energy=actor.body.energy,hunger=actor.body.hunger,
                health=actor.body.health,local_day=day,
                visible_public_food_ids=sorted(visible_food))
            decision=RecoveryChoice.model_validate(self.provider.decide(req))
            outcome=decision.action
            if decision.action=="eat" and decision.object_id not in req.visible_public_food_ids:
                raise ValueError("Cannot select food outside the actor's local public view.")
            if decision.action in ("sleep","eat"):
                with self.store._connect() as c:
                    ids=[x["character_id"] for x in c.execute("""SELECT character_id
                        FROM character_snapshots WHERE world_id=? ORDER BY character_id""",
                        (world.world_id,)).fetchall()]
                everyone=[self.store.load_character(cid) for cid in ids]
                proposal=ActionProposal(action_id=action_id,world_id=world.world_id,
                    actor_character_id=actor_id,action_type=decision.action,
                    parameters=({"object_id":decision.object_id}
                        if decision.action=="eat" else {}),
                    rationale="Individual chose accessible food or actual physical rest.",
                    proposed_at=world.simulation_time)
                result=self.engine.step(world,actor,proposal=proposal,
                    world_characters=everyone)
                if result.result.accepted:
                    if decision.action=="sleep":
                        slept+=1
                        outcome="slept"
                    else:
                        ate+=1
                        outcome="ate"
                else:
                    rejected+=1
                    outcome="rejected"
            else:
                declined+=1
            with self.store._connect() as c:
                c.execute("BEGIN IMMEDIATE")
                c.execute("""INSERT OR IGNORE INTO daily_recovery_decisions
                    VALUES(?,?,?,?,?)""",(world.world_id,actor_id,day,outcome,
                    action_id if decision.action!="no_action" else None))
        return RecoveryDay(slept=slept,ate=ate,declined=declined,rejected=rejected)

"""Bounded, individual economic proposals for paid work and local extraction.

The actor/policy only proposes; production, payroll and finite ecological
resources remain authoritative. No remote/private company state is exposed.
"""
from typing import Literal, Protocol
from pydantic import BaseModel, ConfigDict, Field

from app.domain.models import CharacterState
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.renewable_resources import RenewableResourceEngine, RenewableResourceError
from app.simulation.harvest_feasibility import HarvestFeasibilityAudit


class WorkOpportunity(BaseModel):
    model_config=ConfigDict(extra="forbid")
    actor_id: str
    location_id: str
    workplace_location_id: str
    contract_id: str
    wage_minor: int = Field(ge=0)
    wallet_minor: int = Field(ge=0)
    prior_warnings: int = Field(default=0,ge=0)
    hunger: float = Field(ge=0,le=1)
    energy: float = Field(ge=0,le=1)
    initiative: float = Field(ge=0,le=1)
    paid_duration_seconds: int = Field(ge=1,le=86400)


class WorkChoice(BaseModel):
    model_config=ConfigDict(extra="forbid")
    action: Literal["work","decline"]
    reason: str = Field(default="",max_length=250)


class WorkChoiceProvider(Protocol):
    def decide(self,request: WorkOpportunity) -> WorkChoice: ...


class NeedsAwareWorkProvider:
    SAVINGS_REFUSAL = "Enough savings to refuse offered shift."

    def decide(self,request: WorkOpportunity) -> WorkChoice:
        if request.location_id!=request.workplace_location_id:
            return WorkChoice(action="decline",reason="Not present at known workplace.")
        if request.energy<0.2 or request.hunger>0.9:
            return WorkChoice(action="decline",reason="Body cannot safely work.")
        # Only this worker's own warnings are visible; never override bodily safety.
        if request.prior_warnings>=1:
            return WorkChoice(action="work",reason="Preserve employment after warning.")
        if request.initiative<0.12:
            return WorkChoice(action="decline",reason="No individual initiative.")
        if request.wallet_minor>request.wage_minor*6 and request.initiative<0.75:
            return WorkChoice(action="decline",reason=self.SAVINGS_REFUSAL)
        return WorkChoice(action="work",reason="Earn a real wage at known local workplace.")


class HarvestOpportunity(BaseModel):
    model_config=ConfigDict(extra="forbid")
    actor_id: str
    source_id: str
    location_id: str
    facility_id: str
    organization_id: str
    resource_type: str
    available_quantity: int = Field(ge=0)
    own_local_quantity: int = Field(ge=0)
    desired_local_quantity: int = Field(default=2,ge=1,le=30)
    hunger: float = Field(ge=0,le=1)
    energy: float = Field(ge=0,le=1)
    initiative: float = Field(ge=0,le=1)


class HarvestChoice(BaseModel):
    model_config=ConfigDict(extra="forbid")
    quantity: int = Field(ge=0,le=10)
    reason: str = Field(default="",max_length=250)


class HarvestChoiceProvider(Protocol):
    def decide(self,request: HarvestOpportunity) -> HarvestChoice: ...


class NeedsAwareHarvestProvider:
    def decide(self,request: HarvestOpportunity) -> HarvestChoice:
        if request.energy<0.2 or request.hunger>0.95 or request.initiative<0.12:
            return HarvestChoice(quantity=0,reason="Individual declines extraction.")
        need=max(0,request.desired_local_quantity-request.own_local_quantity)
        return HarvestChoice(quantity=min(need,request.available_quantity),
            reason="Replenish firm's depleted local raw material.")


class IndividualHarvestScheduler:
    """One actor-owned decision for a local known source per virtual day.

    The receipt and source update are atomic in RenewableResourceEngine.
    Checkpoint is stored only AFTER a successful domain decision; duplicate
    evaluation returns a bounded no-op without harvesting twice.
    """
    def __init__(self,store: SQLiteStore,provider: HarvestChoiceProvider | None=None,*,
                 audit: bool=False):
        if type(audit) is not bool:
            raise ValueError('Harvest audit flag must be boolean.')
        self.audit=HarvestFeasibilityAudit(store) if audit else None
        self.store=store
        self.nature=RenewableResourceEngine(store)
        self.provider=provider or NeedsAwareHarvestProvider()
        with store._connect() as c:
            c.execute("""CREATE TABLE IF NOT EXISTS individual_harvest_decisions(
                world_id TEXT NOT NULL,source_id TEXT NOT NULL,organization_id TEXT NOT NULL,
                actor_id TEXT NOT NULL,local_day INTEGER NOT NULL,
                chosen_quantity INTEGER NOT NULL CHECK(chosen_quantity>=0),
                status TEXT NOT NULL,
                PRIMARY KEY(world_id,source_id,organization_id,local_day))""")

    def run(self,source_id,organization_id,actor_id,facility_id,day,at,*,
            desired_local_quantity: int=2):
        if type(desired_local_quantity) is not int or not 1<=desired_local_quantity<=30:
            raise ValueError('Desired own-stock target must be an integer from 1 to 30.')
        if type(day) is not int or day<0:
            raise ValueError("Day must be nonnegative.")
        with self.store._connect() as c:
            source=self.nature._source(c,source_id)
            checkpoint=c.execute("""SELECT chosen_quantity FROM individual_harvest_decisions
                WHERE world_id=? AND source_id=? AND organization_id=? AND local_day=?""",
                (source.world_id,source_id,organization_id,day)).fetchone()
            if checkpoint:
                return 0
            # Crash-recovery: a resource receipt may have committed before the
            # observational actor-choice checkpoint. Recover that receipt, never
            # recompute a different quantity from the now-reduced source.
            prior=c.execute("""SELECT harvest_json FROM renewable_harvests
                WHERE source_id=? AND organization_id=? AND day=?""",
                (source_id,organization_id,day)).fetchone()
            if prior:
                from app.simulation.renewable_resources import RenewableHarvest
                receipt=RenewableHarvest.model_validate_json(prior["harvest_json"])
                if receipt.facility_id!=facility_id:
                    raise ValueError("Existing harvest belongs to another facility.")
                from app.simulation.organizations import OrganizationEngine
                OrganizationEngine._manager(c,organization_id,actor_id)
                c.execute("BEGIN IMMEDIATE")
                c.execute("""INSERT OR IGNORE INTO individual_harvest_decisions
                    VALUES(?,?,?,?,?,?,?)""",(source.world_id,source_id,organization_id,
                    actor_id,day,receipt.quantity,"harvested"))
                if self.audit is not None:
                    self.audit.recovered_receipt(
                        c,source.world_id,source_id,organization_id,actor_id,
                        day,receipt.quantity,
                    )
                return 0
            row=c.execute("""SELECT state_json FROM character_snapshots
                WHERE world_id=? AND character_id=?""",
                (source.world_id,actor_id)).fetchone()
            if row is None:
                raise ValueError("Actor must exist in the source world.")
            actor=CharacterState.model_validate_json(row["state_json"])
            if actor.body.location_id!=source.location_id:
                raise ValueError("Actor cannot perceive a remote natural source.")
            stocks=c.execute("""SELECT stack_json FROM organization_resources
                WHERE organization_id=? AND location_id=? AND resource_type=?""",
                (organization_id,source.location_id,source.resource_type)).fetchall()
        from app.domain.organization import OrganizationResourceStack
        owned=sum(OrganizationResourceStack.model_validate_json(x["stack_json"]).quantity
                  for x in stocks)
        req=HarvestOpportunity(actor_id=actor_id,source_id=source_id,
            location_id=source.location_id,facility_id=facility_id,
            organization_id=organization_id,resource_type=source.resource_type,
            available_quantity=source.available_quantity,own_local_quantity=owned,
            desired_local_quantity=desired_local_quantity,
            hunger=actor.body.hunger,energy=actor.body.energy,
            initiative=actor.traits.get("initiative",0.5))
        choice=HarvestChoice.model_validate(self.provider.decide(req))
        if choice.quantity>req.available_quantity:
            raise ValueError("Proposal exceeds actor-visible source stock.")
        if choice.quantity:
            self.nature.harvest(source_id,organization_id,actor_id,facility_id,
                day,choice.quantity,at)
        # Failed domain operations must never be logged as successful extraction.
        with self.store._connect() as c:
            c.execute("BEGIN IMMEDIATE")
            c.execute("""INSERT OR IGNORE INTO individual_harvest_decisions
                VALUES(?,?,?,?,?,?,?)""",(source.world_id,source_id,organization_id,
                    actor_id,day,choice.quantity,
                    "harvested" if choice.quantity else "declined"))
            if self.audit is not None:
                self.audit.record(c,source.world_id,day,req,choice.quantity)
        return choice.quantity

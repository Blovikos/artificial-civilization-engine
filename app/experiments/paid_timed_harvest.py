"""Opt-in twelve-person voluntary harvest decisions through the Core action gateway.

This is an engineering scenario driver, NOT Research #101 A0-A5: Biology's
time/unit and exertion policy does not yet match preregistered constants.
Each actor sees only own/local resources. A manager issues a company service
offer, a distinct worker may decline or independently accept, and only a
completed Core step can transfer finite material and pay a service wage.
"""
from __future__ import annotations

from dataclasses import dataclass
from pydantic import Field

from app.domain.models import ActionProposal, WorldState
from app.domain.organization import OrganizationResourceStack
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.engine import SimulationEngine
from app.simulation.harvest_compensation import HarvestCompensationEngine
from app.simulation.individual_economic_agency import (
    HarvestChoice, HarvestOpportunity, NeedsAwareHarvestProvider,
)
from app.simulation.renewable_resources import RenewableResourceEngine
from app.simulation.timed_renewable_harvest import TimedRenewableHarvestAuthority


class ContractedHarvestOpportunity(HarvestOpportunity):
    """Only the individual sees their own real offered service fee.

    This additive subtype does not change historical instantaneous-harvest
    requests, which still have no salary terms or actual work contract.
    """
    offered_fee_minor: int = Field(ge=0, strict=True)
    service_contract_id: str


@dataclass(frozen=True)
class HarvestDayOutcome:
    accepted: bool = False
    harvested: int = 0
    wage_minor: int = 0
    manager_declined: bool = False
    worker_declined: bool = False
    domain_rejected: bool = False
    schedule_denied: bool = False
    source_unavailable: bool = False
    offered: bool = False
    worker_accepted: bool = False


class VoluntaryPaidHarvestScheduler:
    """Stateless source-local decisions, authoritative worker action settlement."""

    def __init__(self, store: SQLiteStore, *, fee_minor: int, provider=None):
        if type(fee_minor) is not int or fee_minor not in (0, 20):
            raise ValueError("Only experimental service fees of 0 or 20 minor units are valid.")
        self.store = store
        self.fee_minor = fee_minor
        self.provider = provider or NeedsAwareHarvestProvider()
        self.nature = RenewableResourceEngine(store)
        self.compensation = HarvestCompensationEngine(store)
        self.engine = SimulationEngine(
            store, timed_harvest_authority=TimedRenewableHarvestAuthority(
                compensation=self.compensation,
            ),
        )

    def _opportunity(self, *, actor_id, source_id, job, target) -> ContractedHarvestOpportunity:
        actor = self.store.load_character(actor_id)
        if actor is None:
            raise ValueError("Harvest actor has no persistent body.")
        with self.store._connect() as c:
            source = RenewableResourceEngine._source(c, source_id)
            stock = c.execute(
                """SELECT stack_json FROM organization_resources
                   WHERE world_id=? AND organization_id=? AND location_id=?
                   AND resource_type=?""",
                (actor.world_id, job.organization_id, source.location_id,
                 source.resource_type),
            ).fetchall()
        owned = sum(OrganizationResourceStack.model_validate_json(
            row["stack_json"],
        ).quantity for row in stock)
        return ContractedHarvestOpportunity(
            offered_fee_minor=self.fee_minor,
            service_contract_id=job.contract_id,
            actor_id=actor_id, source_id=source_id,
            location_id=actor.body.location_id,
            facility_id=job.facility_id, organization_id=job.organization_id,
            resource_type=source.resource_type,
            available_quantity=source.available_quantity if (
                source.location_id == actor.body.location_id
            ) else 0,
            own_local_quantity=owned,
            desired_local_quantity=target,
            hunger=actor.body.hunger, energy=actor.body.energy,
            initiative=actor.traits.get("initiative", 0.5),
        )

    def run(self, world: WorldState, job, source_id: str,
            local_day: int, *, desired_local_quantity: int = 24) -> HarvestDayOutcome:
        """The manager and worker independently decide; refusal leaves no harvest."""
        if type(local_day) is not int or local_day < 0:
            raise ValueError("Harvest local day must be nonnegative.")
        if type(desired_local_quantity) is not int or not 1 <= desired_local_quantity <= 30:
            raise ValueError("Local buffer must be a positive bounded target.")
        source = self.nature.get_source(source_id)
        if source.last_advanced_day != local_day:
            return HarvestDayOutcome(schedule_denied=True)
        if source.available_quantity == 0:
            return HarvestDayOutcome(source_unavailable=True)
        manager = self._opportunity(
            actor_id=job.manager_id, source_id=source_id, job=job,
            target=desired_local_quantity,
        )
        management = HarvestChoice.model_validate(self.provider.decide(manager))
        if management.quantity == 0:
            return HarvestDayOutcome(manager_declined=True)
        # The manager may offer an agreed service, not issue themselves wages.
        offer = self.compensation.offer(
            organization_id=job.organization_id,
            source_id=source_id, facility_id=job.facility_id,
            manager_id=job.manager_id, worker_id=job.worker_id,
            employment_contract_id=job.contract_id, fee_minor=self.fee_minor,
            occurred_at=world.simulation_time,
        )
        worker = self._opportunity(
            actor_id=job.worker_id, source_id=source_id, job=job,
            target=desired_local_quantity,
        )
        consent = HarvestChoice.model_validate(self.provider.decide(worker))
        quantity = min(
            management.quantity, consent.quantity,
            worker.available_quantity, 6,
        )
        if quantity <= 0:
            return HarvestDayOutcome(worker_declined=True, offered=True)
        # This accepted service agreement is distinct from the resident's
        # production employment; neither is fabricated by the harvest proposal.
        self.compensation.accept(
            offer.agreement_id, job.worker_id, world.simulation_time,
        )
        people = [
            self.store.load_character(f"resident-{index:03d}")
            for index in range(12)
        ]
        if any(person is None or person.world_id != world.world_id for person in people):
            raise ValueError("Timed harvest requires twelve genuine persisted actors.")
        actor = next(person for person in people if person.character_id == job.worker_id)
        proposal = ActionProposal(
            action_id=f"paid-timed-harvest:{world.world_id}:{local_day}:{source_id}",
            world_id=world.world_id, actor_character_id=actor.character_id,
            action_type="harvest_renewable", parameters={
                "source_id": source_id, "organization_id": job.organization_id,
                "facility_id": job.facility_id, "local_day": local_day,
                "quantity": quantity,
            },
        )
        step = self.engine.step(
            world, actor, proposal=proposal, world_characters=people,
        )
        if not step.result.accepted:
            return HarvestDayOutcome(domain_rejected=True, offered=True,
                                     worker_accepted=True)
        # Observe only committed actual economic receipts; no intent is an outcome.
        with self.store._connect() as c:
            receipt = c.execute(
                """SELECT amount_minor,receipt_json FROM harvest_service_payments_v1
                   WHERE action_id=? AND world_id=?""",
                (proposal.action_id, world.world_id),
            ).fetchone()
            material = c.execute(
                """SELECT harvest_json FROM renewable_harvests
                   WHERE source_id=? AND organization_id=? AND day=?""",
                (source_id, job.organization_id, local_day),
            ).fetchone()
        if receipt is None or material is None:
            raise AssertionError("Committed harvest is missing material or service receipt.")
        return HarvestDayOutcome(
            accepted=True, offered=True, worker_accepted=True,
            harvested=quantity, wage_minor=receipt["amount_minor"],
        )

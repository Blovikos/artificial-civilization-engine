"""Voluntary, knowledge-limited workplace attendance from individual incentives.

This scenario adapter recommends moves. It cannot teleport residents, change a
contract, or bypass physical-world path validation. Movement remains an ACE
SimulationEngine action with cost, virtual duration, observation and audit event.
"""
from dataclasses import dataclass
from typing import Protocol

from app.domain.models import ActionProposal, CharacterState, WorldState
from app.domain.labor import EmploymentContract, EmploymentStatus
from app.domain.organization import Organization
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.engine import SimulationEngine
from app.simulation.social_mobility import SocialMobilityScheduler


class Workplace(Protocol):
    organization_id: str
    manager_id: str
    worker_id: str
    facility_id: str
    contract_id: str


@dataclass(frozen=True)
class AttendanceDecision:
    action: str
    reason: str
    next_step: str | None = None


@dataclass(frozen=True)
class AttendanceRequest:
    """Only actor-owned records; no global route or unrelated financial data."""
    actor_id: str
    actor_location_id: str
    workplace_location_id: str
    known_location_ids: tuple[str, ...]
    known_exits: dict[str, list[str]]
    energy: float
    hunger: float
    health: float
    initiative: float
    is_manager: bool
    disposable_cash_minor: int
    hourly_wage_minor: int
    weekday: int
    schedule_weekdays: tuple[int, ...] | None


class LivelihoodAttendancePolicy:
    """Conservative, voluntary decisions based on personal need and local maps."""

    def decide(self, request: AttendanceRequest) -> AttendanceDecision:
        if request.actor_location_id == request.workplace_location_id:
            return AttendanceDecision("stay", "Already at workplace.")
        if request.schedule_weekdays is not None and request.weekday not in request.schedule_weekdays:
            return AttendanceDecision("stay", "No work obligation on this weekday.")
        if request.health < 0.4 or request.energy < 0.25 or request.hunger > 0.85:
            return AttendanceDecision("stay", "Health or immediate needs take priority.")
        # Economic need makes a paid job more attractive; owners similarly care
        # about protecting their viable firm. Individual initiative still matters.
        livelihood_need = request.disposable_cash_minor < max(200,request.hourly_wage_minor*2)
        if not livelihood_need and request.initiative < 0.7:
            return AttendanceDecision("stay", "No urgent economic motivation to commute.")
        if livelihood_need and request.initiative < 0.15:
            return AttendanceDecision("stay", "Individual declines commute despite financial need.")
        # Only the actor's learned map is searched; never WorldState topology.
        actor=CharacterState(character_id=request.actor_id,world_id="attendance-request",
            name="attendance-actor",
            body={"location_id":request.actor_location_id},
            known_location_ids=list(request.known_location_ids),
            known_exits=request.known_exits)
        hop=SocialMobilityScheduler._next_known_step(actor,request.workplace_location_id)
        if hop is None:
            return AttendanceDecision("stay", "No personally known route to workplace.")
        return AttendanceDecision("move", "Voluntary commute to earn wages or support enterprise.",hop)


def attend_workplaces(store: SQLiteStore, world: WorldState,
                      people: list[CharacterState], workplaces: list[Workplace],
                      *, policy: LivelihoodAttendancePolicy | None = None) -> dict[str,int]:
    """One independent commute choice per worker/manager at each daily opportunity.

    Actual movement is authorized transactionally by the ordinary engine. Work
    is not automatically performed: a different production opportunity checks
    attendance, capital, inventory and genuine employment independently.
    """
    policy=policy or LivelihoodAttendancePolicy()
    engine=SimulationEngine(store)
    people_by_id={p.character_id:p for p in people}
    seen=set()
    results={"commutes_attempted":0,"commutes_accepted":0,"commutes_rejected":0,
             "voluntary_stays":0,"unknown_routes":0,"health_or_needs":0}
    for job in workplaces:
        with store._connect() as c:
            record=c.execute(
                "SELECT contract_json FROM employment_contracts WHERE contract_id=? AND status='active'",
                (job.contract_id,),
            ).fetchone()
            facility=c.execute(
                "SELECT location_id FROM organization_facilities WHERE facility_id=? AND active=1",
                (job.facility_id,),
            ).fetchone()
            orgrow=c.execute(
                "SELECT organization_json FROM organizations WHERE organization_id=?",
                (job.organization_id,),
            ).fetchone()
            if not record or not facility or not orgrow:
                continue
            contract=EmploymentContract.model_validate_json(record["contract_json"])
            org=Organization.model_validate_json(orgrow["organization_json"])
            treasury=c.execute("SELECT balance_minor FROM economic_accounts WHERE account_id=?",
                               (org.treasury_account_id,)).fetchone()
            wallet=c.execute("SELECT balance_minor FROM economic_accounts WHERE account_id=?",
                             (contract.worker_account_id,)).fetchone()
        if contract.worker_character_id!=job.worker_id or contract.employer_organization_id!=job.organization_id:
            continue
        # Deduplicate residents with multiple roles. Each chooses at most one
        # trip per day and cannot learn another participant's cash balance.
        for actor_id,is_manager in ((job.worker_id,False),(job.manager_id,True)):
            if actor_id in seen:
                continue
            seen.add(actor_id)
            actor=people_by_id.get(actor_id)
            if actor is None or actor.world_id!=world.world_id:
                continue
            schedule=contract.work_schedule
            request=AttendanceRequest(
                actor_id=actor_id,actor_location_id=actor.body.location_id,
                workplace_location_id=facility["location_id"],
                known_location_ids=tuple(actor.known_location_ids),
                known_exits={key:list(value) for key,value in actor.known_exits.items()},
                energy=actor.body.energy,hunger=actor.body.hunger,health=actor.body.health,
                initiative=actor.traits.get("initiative",0.5),
                is_manager=is_manager,
                disposable_cash_minor=(treasury["balance_minor"] if is_manager else wallet["balance_minor"]),
                hourly_wage_minor=contract.hourly_wage_minor,
                weekday=world.simulation_time.weekday(),
                schedule_weekdays=tuple(schedule.weekdays) if schedule else None,
            )
            choice=policy.decide(request)
            if choice.action!="move":
                results["voluntary_stays"]+=1
                if "known route" in choice.reason:
                    results["unknown_routes"]+=1
                if "Health" in choice.reason:
                    results["health_or_needs"]+=1
                continue
            results["commutes_attempted"]+=1
            proposal=ActionProposal(
                world_id=world.world_id,actor_character_id=actor.character_id,
                action_type="move",parameters={"destination_id":choice.next_step},
                rationale=choice.reason,proposed_at=world.simulation_time,
            )
            step=engine.step(world,actor,proposal=proposal,world_characters=people)
            if step.result.accepted:
                results["commutes_accepted"]+=1
            else:
                results["commutes_rejected"]+=1
    return results

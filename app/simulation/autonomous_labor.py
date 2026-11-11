"""Autonomous, actor-specific job search, hiring, and work decisions.

Providers propose choices only. EmploymentEngine remains authoritative for every
application, hiring decision, contract change, work record, and payroll transfer.
"""
from dataclasses import dataclass
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field

from app.domain.labor import (
    ApplicationStatus, EmploymentContract, EmploymentStatus, JobApplication, WorkShiftStatus,
    JobPosting, WorkShift,
)
from app.domain.models import ActionProposal, CharacterState, Goal, MemoryEntry, Relationship, WorldState
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.employment import EmploymentEngine, LaborError
from app.simulation.economy import EconomicError
from app.simulation.shifts import ShiftEngine


class LaborCandidate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    character_id: str
    name: str
    skills: dict[str, float]
    application: JobApplication


class WorkerLaborRequest(BaseModel):
    """Private worker context plus vacancies discoverable at the current location."""
    model_config = ConfigDict(extra="forbid")
    actor_id: str
    actor_name: str
    simulation_time: object
    location_id: str
    skills: dict[str, float]
    traits: dict[str, float]
    active_goals: list[Goal]
    relationships: list[Relationship]
    recent_memories: list[MemoryEntry]
    local_open_jobs: list[JobPosting]
    pending_applications: list[JobApplication]
    active_contracts: list[EmploymentContract]
    active_shifts: list[WorkShift]
    upcoming_shifts: list[WorkShift]


class EmployerLaborRequest(BaseModel):
    """Employer sees applications and public candidate qualifications, not private minds."""
    model_config = ConfigDict(extra="forbid")
    actor_id: str
    actor_name: str
    simulation_time: object
    location_id: str
    traits: dict[str, float]
    active_goals: list[Goal]
    relationships: list[Relationship]
    recent_memories: list[MemoryEntry]
    open_jobs: list[JobPosting]
    candidates: list[LaborCandidate]


class WorkerLaborDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["apply", "work", "break", "quit", "no_action"]
    job_id: str | None = None
    contract_id: str | None = None
    shift_id: str | None = None
    duration_seconds: int | None = Field(default=None, ge=1, le=24 * 3600)
    intensity: float = Field(default=0.5, ge=0.0, le=1.0)
    rationale: str = Field(default="", max_length=1000)


class EmployerLaborDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["accept", "decline", "defer", "no_action"]
    application_id: str | None = None
    response_note: str = Field(default="", max_length=1000)
    rationale: str = Field(default="", max_length=1000)


class AutonomousLaborProvider(Protocol):
    def decide_worker(self, request: WorkerLaborRequest) -> WorkerLaborDecision:
        """Choose whether to apply, work, quit, or do nothing."""
    def decide_employer(self, request: EmployerLaborRequest) -> EmployerLaborDecision:
        """Choose whether to accept, decline, defer, or do nothing."""


@dataclass(frozen=True)
class LaborScheduleResult:
    character_id: str
    role: str
    status: str
    decision: WorkerLaborDecision | EmployerLaborDecision | None = None
    result_id: str | None = None


class AutonomousLaborScheduler:
    """Runs independent worker and employer decisions with persisted cooldowns."""

    def __init__(
        self,
        store: SQLiteStore,
        employment: EmploymentEngine,
        provider: AutonomousLaborProvider,
        *,
        check_interval_seconds: int = 900,
        memory_limit: int = 20,
        simulation_engine=None,
    ):
        if check_interval_seconds < 1 or memory_limit < 1:
            raise ValueError("Scheduler intervals and memory limits must be positive.")
        self.store = store
        self.employment = employment
        self.provider = provider
        self.check_interval_seconds = check_interval_seconds
        self.memory_limit = memory_limit
        self.simulation_engine = simulation_engine
        self.shift_engine = ShiftEngine(store, employment)

    def _worker_request(self, world: WorldState, actor: CharacterState) -> WorkerLaborRequest:
        contracts = self.employment.list_contracts(
            world.world_id, actor.character_id, EmploymentStatus.ACTIVE
        )
        worker_contracts = [item for item in contracts if item.worker_character_id == actor.character_id]
        applications = [
            item for job in self.employment.list_open_jobs(world.world_id, actor.body.location_id)
            for item in self.employment.list_applications(job.job_id, ApplicationStatus.PENDING)
            if item.applicant_character_id == actor.character_id
        ]
        return WorkerLaborRequest(
            actor_id=actor.character_id, actor_name=actor.name,
            simulation_time=world.simulation_time, location_id=actor.body.location_id,
            skills=dict(actor.skills), traits=dict(actor.traits),
            active_goals=[g for g in actor.goals if g.status.value == "active"],
            relationships=list(actor.relationships.values()),
            recent_memories=self.store.list_memories(actor.character_id)[-self.memory_limit:],
            local_open_jobs=self.employment.list_open_jobs(world.world_id, actor.body.location_id),
            pending_applications=applications, active_contracts=worker_contracts,
            active_shifts=self.shift_engine.list_shifts(world.world_id, actor.character_id, WorkShiftStatus.ACTIVE),
            upcoming_shifts=self.shift_engine.list_shifts(world.world_id, actor.character_id, WorkShiftStatus.SCHEDULED),
        )

    def _employer_request(
        self, world: WorldState, actor: CharacterState, population: dict[str, CharacterState]
    ) -> EmployerLaborRequest:
        jobs = [
            job for job in self.employment.list_open_jobs(world.world_id, actor.body.location_id)
            if job.employer_character_id == actor.character_id
        ]
        candidates: list[LaborCandidate] = []
        for job in jobs:
            for application in self.employment.list_applications(job.job_id, ApplicationStatus.PENDING):
                applicant = population.get(application.applicant_character_id)
                if applicant is None or applicant.body.location_id != job.location_id:
                    continue
                candidates.append(LaborCandidate(
                    character_id=applicant.character_id, name=applicant.name,
                    skills=dict(applicant.skills), application=application,
                ))
        return EmployerLaborRequest(
            actor_id=actor.character_id, actor_name=actor.name,
            simulation_time=world.simulation_time, location_id=actor.body.location_id,
            traits=dict(actor.traits),
            active_goals=[g for g in actor.goals if g.status.value == "active"],
            relationships=list(actor.relationships.values()),
            recent_memories=self.store.list_memories(actor.character_id)[-self.memory_limit:],
            open_jobs=jobs, candidates=candidates,
        )

    def run_cycle(
        self, world: WorldState, characters: list[CharacterState]
    ) -> list[LaborScheduleResult]:
        ids = [item.character_id for item in characters]
        if len(ids) != len(set(ids)):
            raise ValueError("Labor scheduler character IDs must be unique.")
        if any(item.world_id != world.world_id for item in characters):
            raise ValueError("All labor participants must belong to the supplied world.")
        population = {item.character_id: item for item in characters}
        self.shift_engine.advance_world(world, characters)
        results: list[LaborScheduleResult] = []

        for actor in sorted(characters, key=lambda item: item.character_id):
            if not self.store.claim_labor_check(
                actor.character_id, world.simulation_time, self.check_interval_seconds
            ):
                results.append(LaborScheduleResult(actor.character_id, "worker", "cooldown"))
                continue

            # A worker makes one private decision. The service validates every effect.
            try:
                request = self._worker_request(world, actor)
                decision = WorkerLaborDecision.model_validate(self.provider.decide_worker(request))
            except (ValueError, TypeError):
                results.append(LaborScheduleResult(actor.character_id, "worker", "invalid_decision"))
                continue

            if decision.action == "no_action":
                if any((decision.job_id, decision.contract_id, decision.shift_id, decision.duration_seconds)):
                    results.append(LaborScheduleResult(actor.character_id, "worker", "invalid_decision", decision))
                else:
                    results.append(LaborScheduleResult(actor.character_id, "worker", "no_action", decision))
            elif decision.action == "apply":
                if not decision.job_id or decision.contract_id is not None or decision.shift_id is not None or decision.duration_seconds is not None:
                    results.append(LaborScheduleResult(actor.character_id, "worker", "invalid_decision", decision))
                    continue
                if not any(job.job_id == decision.job_id for job in request.local_open_jobs):
                    results.append(LaborScheduleResult(actor.character_id, "worker", "job_not_discoverable", decision))
                    continue
                try:
                    application = self.employment.apply(
                        world.world_id, actor.character_id, decision.job_id, world.simulation_time
                    )
                    results.append(LaborScheduleResult(actor.character_id, "worker", "applied", decision, application.application_id))
                except LaborError:
                    results.append(LaborScheduleResult(actor.character_id, "worker", "application_rejected", decision))
            elif decision.action == "quit":
                if not decision.contract_id or decision.job_id is not None or decision.shift_id is not None or decision.duration_seconds is not None:
                    results.append(LaborScheduleResult(actor.character_id, "worker", "invalid_decision", decision))
                    continue
                if not any(c.contract_id == decision.contract_id for c in request.active_contracts):
                    results.append(LaborScheduleResult(actor.character_id, "worker", "contract_unavailable", decision))
                    continue
                try:
                    contract = self.employment.terminate(
                        decision.contract_id, actor.character_id, world.simulation_time
                    )
                    results.append(LaborScheduleResult(actor.character_id, "worker", "quit", decision, contract.contract_id))
                except LaborError:
                    results.append(LaborScheduleResult(actor.character_id, "worker", "termination_rejected", decision))
            elif decision.action == "work":
                if not decision.contract_id or decision.job_id is not None or decision.duration_seconds is None:
                    results.append(LaborScheduleResult(actor.character_id, "worker", "invalid_decision", decision))
                    continue
                contract = next((c for c in request.active_contracts if c.contract_id == decision.contract_id), None)
                if contract is None:
                    results.append(LaborScheduleResult(actor.character_id, "worker", "contract_unavailable", decision))
                    continue
                if contract.work_schedule is not None and not any(s.shift_id == decision.shift_id for s in request.active_shifts):
                    results.append(LaborScheduleResult(actor.character_id, "worker", "shift_unavailable", decision))
                    continue
                if contract.work_schedule is None and decision.shift_id is not None:
                    results.append(LaborScheduleResult(actor.character_id, "worker", "invalid_decision", decision))
                    continue
                if self.simulation_engine is None:
                    results.append(LaborScheduleResult(actor.character_id, "worker", "simulation_engine_unavailable", decision))
                else:
                    proposal = ActionProposal(
                        world_id=world.world_id,
                        actor_character_id=actor.character_id,
                        action_type="work",
                        parameters={
                            "contract_id": decision.contract_id,
                            "duration_seconds": decision.duration_seconds,
                            "intensity": decision.intensity,
                            "shift_id": decision.shift_id,
                        },
                        rationale=decision.rationale,
                        proposed_at=world.simulation_time,
                    )
                    try:
                        step = self.simulation_engine.step(
                            world, actor, proposal=proposal, world_characters=characters
                        )
                        results.append(LaborScheduleResult(
                            actor.character_id, "worker",
                            "worked" if step.result.accepted else "work_rejected",
                            decision, proposal.action_id,
                        ))
                    except (LaborError, EconomicError):
                        results.append(LaborScheduleResult(actor.character_id, "worker", "work_rejected", decision))

            elif decision.action == "break":
                if not decision.shift_id or decision.job_id is not None or decision.contract_id is not None or decision.duration_seconds is None:
                    results.append(LaborScheduleResult(actor.character_id, "worker", "invalid_decision", decision))
                    continue
                if not any(s.shift_id == decision.shift_id for s in request.active_shifts):
                    results.append(LaborScheduleResult(actor.character_id, "worker", "shift_unavailable", decision))
                    continue
                if self.simulation_engine is None:
                    results.append(LaborScheduleResult(actor.character_id, "worker", "simulation_engine_unavailable", decision))
                else:
                    proposal = ActionProposal(
                        world_id=world.world_id, actor_character_id=actor.character_id,
                        action_type="work_break",
                        parameters={"shift_id": decision.shift_id, "duration_seconds": decision.duration_seconds},
                        rationale=decision.rationale, proposed_at=world.simulation_time,
                    )
                    step = self.simulation_engine.step(
                        world, actor, proposal=proposal, world_characters=characters
                    )
                    results.append(LaborScheduleResult(
                        actor.character_id, "worker",
                        "break_taken" if step.result.accepted else "break_rejected",
                        decision, proposal.action_id,
                    ))

            # Employer cognition is independent and sees only pending applicants
            # physically present at this workplace.
            try:
                employer_request = self._employer_request(world, actor, population)
                if employer_request.candidates:
                    employer_decision = EmployerLaborDecision.model_validate(
                        self.provider.decide_employer(employer_request)
                    )
                    if employer_decision.action in {"accept", "decline"}:
                        candidate = next(
                            (item for item in employer_request.candidates
                             if item.application.application_id == employer_decision.application_id),
                            None,
                        )
                        if candidate is None:
                            results.append(LaborScheduleResult(actor.character_id, "employer", "candidate_unavailable", employer_decision))
                        else:
                            try:
                                outcome = self.employment.decide_application(
                                    candidate.application.application_id, actor.character_id,
                                    employer_decision.action == "accept", world.simulation_time,
                                    employer_decision.response_note,
                                )
                                results.append(LaborScheduleResult(
                                    actor.character_id, "employer",
                                    "hired" if employer_decision.action == "accept" else "declined",
                                    employer_decision,
                                    getattr(outcome, "contract_id", getattr(outcome, "application_id", None)),
                                ))
                            except LaborError:
                                results.append(LaborScheduleResult(actor.character_id, "employer", "decision_rejected", employer_decision))
                    elif employer_decision.action == "defer":
                        if employer_decision.application_id is not None:
                            results.append(LaborScheduleResult(actor.character_id, "employer", "invalid_decision", employer_decision))
                        else:
                            results.append(LaborScheduleResult(actor.character_id, "employer", "deferred", employer_decision))
                    elif employer_decision.action == "no_action":
                        if employer_decision.application_id is not None:
                            results.append(LaborScheduleResult(actor.character_id, "employer", "invalid_decision", employer_decision))
                        else:
                            results.append(LaborScheduleResult(actor.character_id, "employer", "no_action", employer_decision))
            except (ValueError, TypeError):
                results.append(LaborScheduleResult(actor.character_id, "employer", "invalid_decision"))

        self.shift_engine.advance_world(world, characters)
        return results

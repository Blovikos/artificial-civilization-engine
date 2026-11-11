"""Opt-in local, consensual replacement recruiting for released positions.

Employer and candidate decide independently, using only public local vacancy
terms and public qualifications. EmploymentEngine owns all real mutations.
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import Protocol, Literal
from pydantic import BaseModel, ConfigDict

from app.domain.labor import JobPosting, EmploymentContract
from app.domain.models import CharacterState
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.economy import EconomicEngine
from app.simulation.employment import EmploymentEngine, LaborError


class PublicJobView(BaseModel):
    """Only public notice terms: never expose internal treasury identifiers."""
    model_config=ConfigDict(extra="forbid")
    job_id: str
    location_id: str
    title: str
    currency: str
    hourly_wage_minor: int
    required_skills: dict[str,float]

    @classmethod
    def from_posting(cls,job: JobPosting) -> "PublicJobView":
        return cls(job_id=job.job_id,location_id=job.location_id,title=job.title,
            currency=job.currency,hourly_wage_minor=job.hourly_wage_minor,
            required_skills=dict(job.required_skills))


class CandidateOpportunity(BaseModel):
    model_config=ConfigDict(extra="forbid")
    actor_id: str
    location_id: str
    public_job: PublicJobView
    own_skills: dict[str,float]
    own_active_contracts: int


class CandidateDecision(BaseModel):
    action: Literal["apply","decline"]


class EmployerCandidate(BaseModel):
    actor_id: str
    public_skills: dict[str,float]


class EmployerOpportunity(BaseModel):
    model_config=ConfigDict(extra="forbid")
    employer_id: str
    public_job: PublicJobView
    candidates: list[EmployerCandidate]


class EmployerDecision(BaseModel):
    action: Literal["hire","defer"]
    candidate_id: str | None = None


class ReplacementPolicy(Protocol):
    def candidate(self,request: CandidateOpportunity) -> CandidateDecision: ...
    def employer(self,request: EmployerOpportunity) -> EmployerDecision: ...


class LocalVoluntaryReplacementPolicy:
    def candidate(self,request: CandidateOpportunity) -> CandidateDecision:
        if request.location_id!=request.public_job.location_id or request.own_active_contracts:
            return CandidateDecision(action="decline")
        if any(request.own_skills.get(k,0)<v for k,v in request.public_job.required_skills.items()):
            return CandidateDecision(action="decline")
        return CandidateDecision(action="apply")

    def employer(self,request: EmployerOpportunity) -> EmployerDecision:
        for c in sorted(request.candidates,key=lambda x:x.actor_id):
            if all(c.public_skills.get(k,0)>=v for k,v in request.public_job.required_skills.items()):
                return EmployerDecision(action="hire",candidate_id=c.actor_id)
        return EmployerDecision(action="defer")


@dataclass(frozen=True)
class ReemploymentOutcome:
    job_id: str
    applications: int
    hired_worker_id: str | None
    contract_id: str | None


class LocalReemployment:
    def __init__(self,store: SQLiteStore,policy: ReplacementPolicy | None=None):
        self.store=store
        self.policy=policy or LocalVoluntaryReplacementPolicy()
        self.employment=EmploymentEngine(store,EconomicEngine(store))

    def recruit(self,world_id,employer_id,job_id,at,candidate_ids: list[str]):
        """Recruit for one *already public* local vacancy; never assign a worker.

        Each person's actual application and employer's acceptance still pass
        full world/location/skill/wallet/employment authority checks.
        """
        if len(candidate_ids)!=len(set(candidate_ids)):
            raise ValueError("Duplicate candidate identities.")
        job=self.employment.get_job(job_id)
        if job is None or job.world_id!=world_id or job.status.value!="open":
            raise LaborError("Replacement vacancy must be publicly open.")
        with self.store._connect() as c:
            if job.employer_organization_id:
                EmploymentEngine._authorize_organization_employer(
                    c,job.employer_organization_id,employer_id,world_id)
            elif job.employer_character_id!=employer_id:
                raise LaborError("Only the vacancy employer may recruit.")
        public=PublicJobView.from_posting(job)
        eligible=[]
        applications=0
        for cid in sorted(candidate_ids):
            with self.store._connect() as c:
                r=c.execute("""SELECT state_json FROM character_snapshots
                    WHERE world_id=? AND character_id=?""",(world_id,cid)).fetchone()
            if r is None:
                continue
            actor=CharacterState.model_validate_json(r["state_json"])
            if actor.body.location_id!=job.location_id:
                continue
            active=self.employment.list_contracts(world_id,cid)
            mine=sum(x.worker_character_id==cid and x.status.value=="active" for x in active)
            req=CandidateOpportunity(actor_id=cid,location_id=actor.body.location_id,
                public_job=public,own_skills=dict(actor.skills),own_active_contracts=mine)
            choice=CandidateDecision.model_validate(self.policy.candidate(req))
            if choice.action!="apply":
                continue
            try:
                app=self.employment.apply(world_id,cid,job_id,at)
            except LaborError:
                continue
            applications+=1
            eligible.append(EmployerCandidate(actor_id=cid,public_skills=dict(actor.skills)))
        if not eligible:
            return ReemploymentOutcome(job_id,applications,None,None)
        choice=EmployerDecision.model_validate(self.policy.employer(
            EmployerOpportunity(employer_id=employer_id,public_job=public,candidates=eligible)))
        if choice.action!="hire":
            return ReemploymentOutcome(job_id,applications,None,None)
        if not any(c.actor_id==choice.candidate_id for c in eligible):
            raise LaborError("Employer cannot select an unobserved applicant.")
        matches=self.employment.list_applications(job_id)
        app=next((a for a in matches if a.applicant_character_id==choice.candidate_id
            and a.status.value=="pending"),None)
        if app is None:
            raise LaborError("Selected replacement application is no longer pending.")
        contract=self.employment.decide_application(app.application_id,employer_id,True,at)
        if not isinstance(contract,EmploymentContract):
            raise LaborError("Replacement application was not accepted.")
        return ReemploymentOutcome(job_id,applications,contract.worker_character_id,contract.contract_id)

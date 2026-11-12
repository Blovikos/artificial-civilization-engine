"""Local worker-driven responses to real public replacement vacancies.

No global matching, forced employment, teleportation or fictional payroll.
The candidate sees public posting terms only; employer chooses independently.
"""
from __future__ import annotations
from dataclasses import dataclass

from app.domain.models import WorldState, CharacterState
from app.domain.labor import JobStatus, EmploymentStatus
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.local_reemployment import LocalReemployment
from app.simulation.employment import EmploymentEngine
from app.simulation.economy import EconomicEngine
from app.experiments.economic_activity import EnterpriseWorkplace


@dataclass(frozen=True)
class VacancyDay:
    workplaces: list[EnterpriseWorkplace]
    applications: int
    hires: int


class LocalVacancyResponse:
    def __init__(self,store: SQLiteStore,policy=None):
        self.store=store
        self.recruit=LocalReemployment(store,policy)
        self.employment=EmploymentEngine(store,EconomicEngine(store))

    def run_day(self,world: WorldState,people: list[CharacterState],
                workplaces: list[EnterpriseWorkplace]) -> VacancyDay:
        if any(p.world_id!=world.world_id for p in people):
            raise ValueError("World population must be from this world.")
        managers={w.manager_id for w in workplaces}
        results=[]
        applications=hires=0
        for workplace in workplaces:
            contract=self.employment.get_contract(workplace.contract_id)
            if contract is not None and contract.status==EmploymentStatus.ACTIVE:
                results.append(workplace)
                continue
            # Public vacancy visibility is already scoped to the job's location.
            open_jobs=self.employment.list_open_jobs(world.world_id)
            job=next((j for j in open_jobs if j.job_id==(contract.job_id if contract else None)),None)
            if job is None or job.status!=JobStatus.OPEN:
                results.append(workplace)
                continue
            candidate_ids=[p.character_id for p in people
                if p.character_id not in managers
                and p.character_id!=workplace.worker_id
                and p.body.location_id==job.location_id]
            outcome=self.recruit.recruit(world.world_id,workplace.manager_id,
                job.job_id,world.simulation_time,candidate_ids)
            applications+=outcome.applications
            if outcome.contract_id:
                hires+=1
                results.append(EnterpriseWorkplace(workplace.organization_id,
                    workplace.manager_id,outcome.hired_worker_id,
                    workplace.facility_id,outcome.contract_id,workplace.recipe))
            else:
                results.append(workplace)
        return VacancyDay(results,applications,hires)

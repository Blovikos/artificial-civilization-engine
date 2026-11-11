"""Persisted deterministic opportunities for bounded organization operating decisions."""
from dataclasses import dataclass
from datetime import datetime

from app.domain.models import CharacterState, WorldState
from app.domain.organization import Organization, OrganizationMembership, OrganizationRole
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.enterprise import EnterpriseEngine
from app.domain.enterprise import EnterpriseDecisionProvider
from app.simulation.openrouter_provider import ModelBudgetExceeded, ModelProviderFailure


@dataclass(frozen=True)
class EnterpriseScheduleResult:
    organization_id: str
    actor_character_id: str
    status: str
    failure_code: str | None = None


class AutonomousEnterpriseScheduler:
    """Optional world-tick hook; provider cannot write to world state directly."""

    def __init__(self, store: SQLiteStore, enterprise: EnterpriseEngine,
                 provider: EnterpriseDecisionProvider, check_interval_seconds=3600):
        if type(check_interval_seconds) is not int or check_interval_seconds<1:
            raise ValueError("Enterprise check interval must be a positive integer.")
        self.store=store
        self.enterprise=enterprise
        self.provider=provider
        self.check_interval_seconds=check_interval_seconds
        with store._connect() as c:
            c.execute("""CREATE TABLE IF NOT EXISTS enterprise_scheduler_checks(
                organization_id TEXT PRIMARY KEY, checked_at TEXT NOT NULL)""")

    def run_cycle(self, world: WorldState, characters: list[CharacterState]):
        population={p.character_id:p for p in characters}
        if len(population)!=len(characters):
            raise ValueError("Enterprise scheduler requires distinct inhabitants.")
        if any(p.world_id!=world.world_id for p in characters):
            raise ValueError("Enterprise scheduler characters must belong to the world.")
        with self.store._connect() as c:
            organizations=[Organization.model_validate_json(row["organization_json"])
                for row in c.execute("SELECT organization_json FROM organizations WHERE world_id=? ORDER BY organization_id",
                    (world.world_id,))]
        outcomes=[]
        for org in organizations:
            if org.status.value=="dissolved":
                continue
            with self.store._connect() as c:
                last=c.execute("SELECT checked_at FROM enterprise_scheduler_checks WHERE organization_id=?",
                    (org.organization_id,)).fetchone()
                if last is not None and (world.simulation_time-datetime.fromisoformat(last["checked_at"])).total_seconds()<self.check_interval_seconds:
                    continue
                memberships=[OrganizationMembership.model_validate_json(row["membership_json"])
                    for row in c.execute("SELECT membership_json FROM organization_memberships WHERE organization_id=? AND left_at IS NULL",
                        (org.organization_id,))]
                locations={row["location_id"] for row in c.execute(
                    "SELECT location_id FROM organization_facilities WHERE organization_id=? AND active=1",
                    (org.organization_id,))}
            eligible=sorted((m.character_id for m in memberships
                if m.role in {OrganizationRole.FOUNDER,OrganizationRole.MANAGER}
                and m.character_id in population and population[m.character_id].body.location_id in locations))
            if not eligible:
                continue
            actor_id=eligible[0]
            actor=population[actor_id]
            key=f"{org.organization_id}:{world.simulation_time.isoformat()}"
            try:
                decision=self.enterprise.decide(org.organization_id,actor_id,actor.body.location_id,
                    world.simulation_time,self.provider,key)
                status="no_action" if decision is None else "executed"
                failure_code=None
            except ValueError as exc:
                status="rejected"
                if isinstance(exc, ModelProviderFailure):
                    failure_code=exc.code
                elif isinstance(exc, ModelBudgetExceeded):
                    failure_code="budget_exhausted"
                else:
                    failure_code="domain_rejection"
            with self.store._connect() as c:
                c.execute("BEGIN IMMEDIATE")
                c.execute("""INSERT INTO enterprise_scheduler_checks VALUES(?,?)
                    ON CONFLICT(organization_id) DO UPDATE SET checked_at=excluded.checked_at""",
                    (org.organization_id,world.simulation_time.isoformat()))
            outcomes.append(EnterpriseScheduleResult(org.organization_id,actor_id,status,failure_code))
        return outcomes

"""Replay-safe actor-private day plans from personally committed economic experience.

A plan is advice for proposals, not permission to change world state. No global
reports, other characters' minds or predicted future payments enter this policy.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from app.domain.models import CharacterState, MemoryEntry, MemorySource
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.autonomous_households import (
    FoodReservePlanningProvider, HouseholdChoice, HouseholdRequest,
    NeedsBasedHouseholdProvider,
)
from app.simulation.daily_personal_recovery import (
    FatigueRecoveryProvider, RecoveryChoice, RecoveryRequest,
)
from app.simulation.resident_experience import FoodAccessExperience, ResidentExperienceEngine
from app.simulation.individual_economic_agency import (
    NeedsAwareWorkProvider, WorkChoice, WorkOpportunity,
)


PlanFocus = Literal["none", "food", "work", "recovery"]
# There must be a first-hand outcome, not just a private intention string.
_EVIDENCE = {
    "food": {"outcome:unavailable", "outcome:rejected"},
    "work": {"outcome:paid"},
    "recovery": {"outcome:slept"},
}


@dataclass(frozen=True)
class DayPlan:
    world_id: str
    actor_id: str
    day: int
    focus: PlanFocus
    evidence_memory_id: str | None


class PrivateLivelihoodPlanner:
    """Keep the first decision plan for each virtual day durable and replay-safe.

    Previous-day intentions are hints. Only their specific owner-attributed
    EXPERIENCED memory with the right tags can motivate a plan. Other actors'
    experiences cannot be borrowed, and a new memory changes tomorrow's plan,
    not an already-committed decision for today.
    """

    def __init__(self, store: SQLiteStore, world_id: str):
        if not world_id:
            raise ValueError("A private plan needs a world.")
        self.store, self.world_id = store, world_id
        self.work_baseline = NeedsAwareWorkProvider()
        self.food_baseline = NeedsBasedHouseholdProvider()
        self.recovery_baseline = FatigueRecoveryProvider()
        # Direct clients also need the private-intention schema, not just the
        # renewable experiment that normally initializes the memory engine.
        ResidentExperienceEngine(store)
        self.food_reserve = FoodReservePlanningProvider(reserve_days=1)
        self.shortages = FoodAccessExperience(store)
        with self.store._connect() as c:
            c.execute("""CREATE TABLE IF NOT EXISTS resident_daily_livelihood_plans (
                world_id TEXT NOT NULL, actor_id TEXT NOT NULL, local_day INTEGER NOT NULL,
                focus TEXT NOT NULL CHECK(focus IN ('none','food','work','recovery')),
                evidence_memory_id TEXT,
                PRIMARY KEY (world_id, actor_id, local_day)
            )""")

    def plan_for(self, actor_id: str, day: int) -> DayPlan:
        if not actor_id or type(day) is not int or day < 0:
            raise ValueError("Invalid actor or virtual day.")
        with self.store._connect() as c:
            c.execute("BEGIN IMMEDIATE")
            actor = c.execute(
                "SELECT state_json FROM character_snapshots WHERE world_id=? AND character_id=?",
                (self.world_id, actor_id),
            ).fetchone()
            if actor is None:
                raise ValueError("Private plans require an existing world resident.")
            old = c.execute(
                """SELECT focus,evidence_memory_id FROM resident_daily_livelihood_plans
                   WHERE world_id=? AND actor_id=? AND local_day=?""",
                (self.world_id, actor_id, day),
            ).fetchone()
            if old is not None:
                return DayPlan(self.world_id, actor_id, day,
                               old["focus"], old["evidence_memory_id"])
            candidate = c.execute(
                """SELECT i.focus,i.evidence_memory_id,i.updated_day,m.memory_json
                   FROM resident_private_intentions i
                   JOIN character_memories m
                     ON m.memory_id=i.evidence_memory_id AND m.character_id=i.character_id
                   WHERE i.world_id=? AND i.character_id=?""",
                (self.world_id, actor_id),
            ).fetchone()
            focus: PlanFocus = "none"
            evidence_id = None
            if (candidate is not None and candidate["focus"] in _EVIDENCE
                    and 0 < day - candidate["updated_day"] <= 3):
                memory = MemoryEntry.model_validate_json(candidate["memory_json"])
                tags = set(memory.tags)
                candidate_focus = candidate["focus"]
                if (memory.source == MemorySource.EXPERIENCED
                        and "ace:economy" in tags
                        and f"kind:{candidate_focus}" in tags
                        and tags.intersection(_EVIDENCE[candidate_focus])):
                    focus = candidate_focus
                    evidence_id = memory.memory_id
            # Two witnessed offer-free hungry mornings at THIS location can
            # supersede a previously paid-work plan with a near-term provision
            # plan. The record IDs are scoped to world, actor, place and day.
            location = CharacterState.model_validate_json(actor["state_json"]).body.location_id
            witnessed = []
            for prior_day in range(max(0, day - 3), day):
                memory_id = self.shortages._memory_id(
                    self.world_id, actor_id, location, prior_day,
                )
                observed = c.execute(
                    "SELECT memory_json FROM character_memories WHERE memory_id=? AND character_id=?",
                    (memory_id, actor_id),
                ).fetchone()
                if observed is not None:
                    memory = MemoryEntry.model_validate_json(observed["memory_json"])
                    if (memory.source == MemorySource.OBSERVED
                            and {"food", "local-offer-gap"} <= set(memory.tags)):
                        witnessed.append((prior_day, memory_id))
            if len(witnessed) >= 2:
                focus = "food"
                evidence_id = witnessed[-1][1]
            c.execute(
                """INSERT INTO resident_daily_livelihood_plans
                   (world_id,actor_id,local_day,focus,evidence_memory_id)
                   VALUES (?,?,?,?,?)""",
                (self.world_id, actor_id, day, focus, evidence_id),
            )
        return DayPlan(self.world_id, actor_id, day, focus, evidence_id)

    def decide_work(self, request: WorkOpportunity, *, day: int) -> WorkChoice:
        plan = self.plan_for(request.actor_id, day)
        baseline = self.work_baseline.decide(request)
        # Never override a failed locality, bodily safety or low initiative gate.
        if (plan.focus == "work" and baseline.reason == self.work_baseline.SAVINGS_REFUSAL
                and request.wage_minor > 0
                and request.wallet_minor <= request.wage_minor * 8):
            return WorkChoice(action="work", reason="Follow own previously paid work plan.")
        if (plan.focus == "recovery" and baseline.action == "work"
                and 0.2 <= request.energy < 0.55 and request.prior_warnings == 0):
            return WorkChoice(action="decline",
                              reason="Protect own recovery after prior completed rest.")
        return baseline

    def observe_local_shortage(self, request: HouseholdRequest, at) -> None:
        """Witnessed only after the scheduler verified an absent local offer."""
        if (request.hunger >= 0.4 and request.owned_paid_flour == 0
                and request.opportunity == "purchase"):
            self.shortages.record_shortage(
                self.world_id, request.character_id,
                request.location_id, request.day, at,
            )

    def allows_early_purchase(self, request: HouseholdRequest) -> bool:
        """Expose only a limited private reserve exception to the market gate."""
        plan = self.plan_for(request.character_id, request.day)
        return (request.opportunity == "purchase" and plan.focus == "food"
                and request.owned_paid_flour == 0)

    def decide(self, request):
        if isinstance(request, HouseholdRequest):
            if (request.opportunity == "purchase"
                    and self.allows_early_purchase(request)):
                return self.food_reserve.decide(request)
            return self.food_baseline.decide(request)
        if isinstance(request, RecoveryRequest):
            baseline = self.recovery_baseline.decide(request)
            plan = self.plan_for(request.actor_id, request.local_day)
            if (plan.focus == "recovery" and baseline.action == "no_action"
                    and 0 < request.health and request.energy < 0.7):
                return RecoveryChoice(action="sleep")
            return baseline
        raise TypeError("Only actor-private household and recovery choices are supported.")

    def day_counts(self, day: int) -> dict[str, int]:
        """Aggregate observer telemetry, never a cognition-provider input."""
        with self.store._connect() as c:
            rows = c.execute(
                """SELECT focus, COUNT(*) AS n FROM resident_daily_livelihood_plans
                   WHERE world_id=? AND local_day=? GROUP BY focus""",
                (self.world_id, day),
            ).fetchall()
        return {row["focus"]: row["n"] for row in rows}

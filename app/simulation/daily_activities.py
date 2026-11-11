"""Provider-driven selection and execution of everyday local activities.

The environment defines which activities are actually available at a location.
A replaceable provider chooses among currently visible options or proposes
movement through the inhabitant's own learned spatial map.
"""
from dataclasses import dataclass
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field

from app.domain.models import ActionProposal, CharacterState, Goal, MemoryEntry, WorldState
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.engine import SimulationEngine, SimulationStep


class ActivityOption(BaseModel):
    model_config = ConfigDict(extra="forbid")
    activity_id: str = Field(min_length=1, max_length=100)
    category: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=200)
    duration_seconds: int = Field(gt=0, le=24 * 3600)
    energy_cost: float = Field(default=0.0, ge=0.0, le=1.0)


class DailyActivityRequest(BaseModel):
    """An actor-specific decision context; no remote location catalogue is exposed."""
    model_config = ConfigDict(extra="forbid")
    actor_id: str
    actor_name: str
    simulation_time: object
    location_id: str
    energy: float
    hunger: float
    thirst: float
    traits: dict[str, float]
    active_goals: list[Goal]
    active_social_motivations: list[dict]
    known_location_ids: list[str]
    known_exits: dict[str, list[str]]
    available_activities: list[ActivityOption]
    recent_memories: list[MemoryEntry]


class DailyActivityDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["participate", "move", "no_action"]
    activity_id: str | None = None
    target_location_id: str | None = None
    rationale: str = ""


class DailyActivityProvider(Protocol):
    def decide(self, request: DailyActivityRequest) -> DailyActivityDecision:
        """Choose a locally available activity, known destination, or no action."""


@dataclass(frozen=True)
class DailyActivityResult:
    character_id: str
    status: str
    decision: DailyActivityDecision | None = None
    step: SimulationStep | None = None


class DailyActivityScheduler:
    """Optional world-level scheduler for autonomous everyday activity."""

    def __init__(
        self,
        store: SQLiteStore,
        simulation_engine: SimulationEngine,
        provider: DailyActivityProvider,
        *,
        check_interval_seconds: int = 900,
        memory_limit: int = 30,
    ):
        if check_interval_seconds < 1 or memory_limit < 1:
            raise ValueError("Scheduler intervals and memory limits must be positive.")
        self.store = store
        self.simulation_engine = simulation_engine
        self.provider = provider
        self.check_interval_seconds = check_interval_seconds
        self.memory_limit = memory_limit

    @staticmethod
    def _route_step(actor: CharacterState, destination_id: str) -> str | None:
        if actor.body.location_id == destination_id:
            return None
        known = set(actor.known_location_ids) | {actor.body.location_id}
        queue: list[tuple[str, str | None]] = [(actor.body.location_id, None)]
        visited = {actor.body.location_id}
        index = 0
        while index < len(queue):
            location_id, first_step = queue[index]
            index += 1
            for neighbour in sorted(actor.known_exits.get(location_id, [])):
                if neighbour not in known or neighbour in visited:
                    continue
                step = neighbour if first_step is None else first_step
                if neighbour == destination_id:
                    return step
                visited.add(neighbour)
                queue.append((neighbour, step))
        return None

    def _request(self, world: WorldState, actor: CharacterState) -> DailyActivityRequest:
        location = world.locations.get(actor.body.location_id)
        raw_options = [] if location is None else location.properties.get("activities", [])
        if not isinstance(raw_options, list):
            raise ValueError("Location activities must be a list.")
        options = [ActivityOption.model_validate(item) for item in raw_options]
        ids = [item.activity_id for item in options]
        if len(ids) != len(set(ids)):
            raise ValueError("Activity IDs must be unique within a location.")
        memories = self.store.list_memories(actor.character_id)[-self.memory_limit:]
        return DailyActivityRequest(
            actor_id=actor.character_id,
            actor_name=actor.name,
            simulation_time=world.simulation_time,
            location_id=actor.body.location_id,
            energy=actor.body.energy,
            hunger=actor.body.hunger,
            thirst=actor.body.thirst,
            traits=dict(actor.traits),
            active_goals=[goal for goal in actor.goals if goal.status.value == "active"],
            active_social_motivations=[
                item.model_dump(mode="json") for item in actor.social_motivations
                if item.status.value == "active"
            ],
            known_location_ids=sorted(set(actor.known_location_ids) | {actor.body.location_id}),
            known_exits={key: list(value) for key, value in actor.known_exits.items()},
            available_activities=options,
            recent_memories=memories,
        )

    def run_cycle(
        self, world: WorldState, characters: list[CharacterState]
    ) -> list[DailyActivityResult]:
        ids = [item.character_id for item in characters]
        if len(ids) != len(set(ids)):
            raise ValueError("Daily activity character IDs must be unique.")
        if any(item.world_id != world.world_id for item in characters):
            raise ValueError("All daily activity participants must belong to the supplied world.")
        results: list[DailyActivityResult] = []
        for actor in sorted(characters, key=lambda item: item.character_id):
            if not self.store.claim_daily_activity_check(
                actor.character_id, world.simulation_time, self.check_interval_seconds
            ):
                results.append(DailyActivityResult(actor.character_id, "cooldown"))
                continue
            try:
                request = self._request(world, actor)
                decision = DailyActivityDecision.model_validate(self.provider.decide(request))
            except (ValueError, TypeError):
                results.append(DailyActivityResult(actor.character_id, "invalid_decision"))
                continue

            if decision.action == "no_action":
                if decision.activity_id is not None or decision.target_location_id is not None:
                    results.append(DailyActivityResult(actor.character_id, "invalid_decision", decision))
                else:
                    results.append(DailyActivityResult(actor.character_id, "no_action", decision))
                continue

            parameters: dict
            if decision.action == "participate":
                if decision.target_location_id is not None:
                    results.append(DailyActivityResult(actor.character_id, "invalid_decision", decision))
                    continue
                option = next(
                    (item for item in request.available_activities if item.activity_id == decision.activity_id),
                    None,
                )
                if option is None:
                    results.append(DailyActivityResult(actor.character_id, "activity_unavailable", decision))
                    continue
                parameters = {"activity_id": option.activity_id}
                action_type = "participate"
            else:
                if decision.activity_id is not None or not decision.target_location_id:
                    results.append(DailyActivityResult(actor.character_id, "invalid_decision", decision))
                    continue
                next_step = self._route_step(actor, decision.target_location_id)
                if next_step is None:
                    results.append(DailyActivityResult(actor.character_id, "no_known_route", decision))
                    continue
                parameters = {"destination_id": next_step}
                action_type = "move"

            proposal = ActionProposal(
                world_id=world.world_id,
                actor_character_id=actor.character_id,
                action_type=action_type,
                parameters=parameters,
                rationale=decision.rationale,
                proposed_at=world.simulation_time,
            )
            step = self.simulation_engine.step(
                world, actor, proposal, world_characters=characters
            )
            results.append(DailyActivityResult(
                actor.character_id,
                "completed" if step.result.accepted else "rejected",
                decision,
                step,
            ))
        return results

"""Deterministic world-level dispatch for inhabitant actions and social checks."""
from dataclasses import dataclass

from app.domain.models import CharacterState, WorldState
from app.simulation.engine import SimulationEngine, SimulationStep
from app.simulation.social_scheduler import SocialScheduleResult, SocialScheduler


@dataclass(frozen=True)
class WorldTickResult:
    acting_character_id: str
    step: SimulationStep
    social_results: list[SocialScheduleResult]


class WorldSimulationScheduler:
    """Runs one inhabitant action per world tick in stable round-robin order."""

    def __init__(self, engine: SimulationEngine, social_scheduler: SocialScheduler | None = None):
        self.engine = engine
        self.social_scheduler = social_scheduler
        self._next_character_id: str | None = None

    def run_tick(self, world: WorldState, characters: list[CharacterState]) -> WorldTickResult:
        if not characters:
            raise ValueError("A world tick requires at least one character.")
        ids = [item.character_id for item in characters]
        if len(ids) != len(set(ids)):
            raise ValueError("World character IDs must be unique.")
        if any(item.world_id != world.world_id for item in characters):
            raise ValueError("All characters must belong to the supplied world.")
        ordered = sorted(characters, key=lambda item: item.character_id)
        if self._next_character_id not in ids:
            actor = ordered[0]
        else:
            index = next(i for i, item in enumerate(ordered) if item.character_id == self._next_character_id)
            actor = ordered[index]
        self._next_character_id = ordered[(ordered.index(actor) + 1) % len(ordered)].character_id
        step = self.engine.step(world, actor, world_characters=characters)
        social = self.social_scheduler.run_cycle(characters, world.simulation_time) if self.social_scheduler else []
        return WorldTickResult(actor.character_id, step, social)

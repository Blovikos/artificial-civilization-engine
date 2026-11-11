"""Actor-specific discovery of socially relevant, reachable places.

This layer proposes opportunities only. It does not move inhabitants, reveal the
population, or guarantee that another person will be present or receptive.
"""
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict

from app.domain.models import CharacterState, MemoryEntry, Relationship, SocialMotivation, SocialMotivationStatus
from app.persistence.sqlite_store import SQLiteStore


class SocialOpportunityError(ValueError):
    """Raised when a provider proposes an opportunity outside personal knowledge."""


class KnownAcquaintance(BaseModel):
    model_config = ConfigDict(extra="forbid")
    character_id: str
    relationship: Relationship | None = None


class SocialOpportunityRequest(BaseModel):
    """Only the acting character's learned spatial and social context."""
    model_config = ConfigDict(extra="forbid")
    actor_id: str
    current_location_id: str
    known_location_ids: list[str]
    known_exits: dict[str, list[str]]
    known_acquaintances: list[KnownAcquaintance]
    active_motivations: list[SocialMotivation]
    recent_memories: list[MemoryEntry]


class SocialOpportunityDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["visit", "no_action"]
    target_location_id: str | None = None
    target_character_id: str | None = None
    motivation_id: str | None = None
    rationale: str = ""


class SocialOpportunityProvider(Protocol):
    def discover(self, request: SocialOpportunityRequest) -> SocialOpportunityDecision:
        """Suggest a socially relevant place, or decline to suggest one."""


class SocialOpportunityEngine:
    """Validates provider suggestions against the actor's own learned map."""

    def __init__(self, store: SQLiteStore, provider: SocialOpportunityProvider, *, memory_limit: int = 30):
        if memory_limit < 1:
            raise ValueError("Memory limit must be positive.")
        self.store = store
        self.provider = provider
        self.memory_limit = memory_limit

    @staticmethod
    def _reachable_locations(actor: CharacterState) -> set[str]:
        known = set(actor.known_location_ids)
        known.add(actor.body.location_id)
        reached = {actor.body.location_id}
        frontier = [actor.body.location_id]
        while frontier:
            current = frontier.pop(0)
            for destination in actor.known_exits.get(current, []):
                if destination in known and destination not in reached:
                    reached.add(destination)
                    frontier.append(destination)
        return reached

    def discover(self, actor: CharacterState) -> SocialOpportunityDecision:
        memories = self.store.list_memories(actor.character_id)[-self.memory_limit:]
        acquaintance_ids = set(actor.relationships)
        acquaintance_ids.update(
            memory.source_character_id for memory in memories
            if memory.source_character_id is not None
            and memory.source_character_id != actor.character_id
        )
        request = SocialOpportunityRequest(
            actor_id=actor.character_id,
            current_location_id=actor.body.location_id,
            known_location_ids=sorted(set(actor.known_location_ids) | {actor.body.location_id}),
            known_exits={key: list(value) for key, value in actor.known_exits.items()},
            known_acquaintances=[
                KnownAcquaintance(
                    character_id=identifier,
                    relationship=actor.relationships.get(identifier),
                )
                for identifier in sorted(acquaintance_ids)
            ],
            active_motivations=[
                item for item in actor.social_motivations
                if item.status == SocialMotivationStatus.ACTIVE
            ],
            recent_memories=memories,
        )
        decision = SocialOpportunityDecision.model_validate(self.provider.discover(request))
        if decision.action == "no_action":
            if any(value is not None for value in (
                decision.target_location_id, decision.target_character_id, decision.motivation_id
            )):
                raise SocialOpportunityError("A no_action decision cannot specify targets.")
            return decision
        if decision.target_location_id is None:
            raise SocialOpportunityError("A visit decision requires a target location.")
        if decision.target_location_id not in self._reachable_locations(actor):
            raise SocialOpportunityError("The target location is not reachable through the actor's known map.")
        if decision.target_character_id is not None and decision.target_character_id not in acquaintance_ids:
            raise SocialOpportunityError("The target character is not known to the acting character.")
        if decision.motivation_id is not None:
            motivation = next(
                (item for item in request.active_motivations if item.motivation_id == decision.motivation_id),
                None,
            )
            if motivation is None:
                raise SocialOpportunityError("The referenced motivation is not active for this character.")
            if motivation.target_character_id is not None and motivation.target_character_id != decision.target_character_id:
                raise SocialOpportunityError("The target character does not match the motivation.")
        return decision

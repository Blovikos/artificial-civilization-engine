"""Provider-driven social mobility and mutually willing encounters.

This scheduler connects personal social opportunity discovery to authoritative
movement and location-bounded communication. It never exposes private state of
the encounter partner to the acting inhabitant.
"""
from dataclasses import dataclass
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict

from app.domain.models import ActionProposal, CharacterState, MemoryEntry, Relationship, WorldState
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.communication import CommunicationEngine, MessageDelivery
from app.simulation.engine import SimulationEngine, SimulationStep
from app.simulation.social_opportunities import (
    SocialOpportunityDecision,
    SocialOpportunityEngine,
    SocialOpportunityError,
)


class EncounterRequest(BaseModel):
    """One participant's private view of a possible co-located encounter."""
    model_config = ConfigDict(extra="forbid")
    actor_id: str
    actor_name: str
    other_character_id: str
    other_character_name: str
    location_id: str
    actor_traits: dict[str, float]
    relationship: Relationship | None = None
    recent_memories: list[MemoryEntry]


class EncounterDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["engage", "decline", "ignore"]
    opening_message: str | None = None
    rationale: str = ""


class EncounterProvider(Protocol):
    def assess(self, request: EncounterRequest) -> EncounterDecision:
        """Independently decide whether this inhabitant welcomes contact."""


@dataclass(frozen=True)
class SocialMobilityResult:
    character_id: str
    status: str
    opportunity: SocialOpportunityDecision | None = None
    movement: SimulationStep | None = None
    delivery: MessageDelivery | None = None
    other_character_id: str | None = None


class SocialMobilityScheduler:
    """Turns personal social opportunities into movement and consensual encounters."""

    def __init__(
        self,
        store: SQLiteStore,
        simulation_engine: SimulationEngine,
        opportunity_engine: SocialOpportunityEngine,
        encounter_provider: EncounterProvider,
        *,
        check_interval_seconds: int = 60,
        memory_limit: int = 20,
    ):
        if check_interval_seconds < 1 or memory_limit < 1:
            raise ValueError("Scheduler intervals and memory limits must be positive.")
        self.store = store
        self.simulation_engine = simulation_engine
        self.opportunity_engine = opportunity_engine
        self.encounter_provider = encounter_provider
        self.communication = CommunicationEngine(store)
        self.check_interval_seconds = check_interval_seconds
        self.memory_limit = memory_limit

    @staticmethod
    def _next_known_step(actor: CharacterState, destination_id: str) -> str | None:
        if actor.body.location_id == destination_id:
            return None
        known = set(actor.known_location_ids) | {actor.body.location_id}
        queue: list[tuple[str, str | None]] = [(actor.body.location_id, None)]
        visited = {actor.body.location_id}
        index = 0
        while index < len(queue):
            location_id, first_step = queue[index]
            index += 1
            for neighbour in actor.known_exits.get(location_id, []):
                if neighbour not in known or neighbour in visited:
                    continue
                step = neighbour if first_step is None else first_step
                if neighbour == destination_id:
                    return step
                visited.add(neighbour)
                queue.append((neighbour, step))
        return None

    def _assess(
        self, actor: CharacterState, other: CharacterState, location_id: str
    ) -> EncounterDecision:
        memories = self.store.list_memories(actor.character_id)[-self.memory_limit:]
        request = EncounterRequest(
            actor_id=actor.character_id,
            actor_name=actor.name,
            other_character_id=other.character_id,
            other_character_name=other.name,
            location_id=location_id,
            actor_traits=dict(actor.traits),
            relationship=actor.relationships.get(other.character_id),
            recent_memories=memories,
        )
        decision = EncounterDecision.model_validate(self.encounter_provider.assess(request))
        if decision.action == "engage":
            if not decision.opening_message or not decision.opening_message.strip():
                raise SocialOpportunityError("An engage decision requires a non-empty opening message.")
            if len(decision.opening_message) > 4000:
                raise SocialOpportunityError("An opening message cannot exceed 4000 characters.")
        elif decision.opening_message is not None:
            raise SocialOpportunityError("A non-engage decision cannot include an opening message.")
        return decision

    def run_cycle(
        self, world: WorldState, characters: list[CharacterState]
    ) -> list[SocialMobilityResult]:
        ids = [item.character_id for item in characters]
        if len(ids) != len(set(ids)):
            raise ValueError("Social mobility character IDs must be unique.")
        if any(item.world_id != world.world_id for item in characters):
            raise ValueError("All social mobility participants must belong to the supplied world.")
        results: list[SocialMobilityResult] = []
        for actor in sorted(characters, key=lambda item: item.character_id):
            if not self.store.claim_social_mobility_check(
                actor.character_id, world.simulation_time, self.check_interval_seconds
            ):
                results.append(SocialMobilityResult(actor.character_id, "cooldown"))
                continue
            try:
                opportunity = self.opportunity_engine.discover(actor)
            except SocialOpportunityError:
                results.append(SocialMobilityResult(actor.character_id, "invalid_opportunity"))
                continue
            if opportunity.action == "no_action":
                results.append(SocialMobilityResult(actor.character_id, "no_action", opportunity))
                continue

            movement = None
            next_step = self._next_known_step(actor, opportunity.target_location_id or "")
            if actor.body.location_id != opportunity.target_location_id:
                if next_step is None:
                    results.append(SocialMobilityResult(actor.character_id, "no_known_route", opportunity))
                    continue
                proposal = ActionProposal(
                    world_id=world.world_id,
                    actor_character_id=actor.character_id,
                    action_type="move",
                    parameters={"destination_id": next_step},
                    rationale="Following a personally known route toward a social opportunity.",
                    proposed_at=world.simulation_time,
                )
                movement = self.simulation_engine.step(
                    world, actor, proposal, world_characters=characters
                )
                if not movement.result.accepted:
                    results.append(SocialMobilityResult(
                        actor.character_id, "movement_rejected", opportunity, movement
                    ))
                    continue

            candidates = [
                item for item in characters
                if item.character_id != actor.character_id
                and item.world_id == world.world_id
                and item.body.location_id == actor.body.location_id
            ]
            selected = next(
                (item for item in candidates
                 if opportunity.target_character_id is None
                 or item.character_id == opportunity.target_character_id),
                None,
            )
            if selected is None:
                results.append(SocialMobilityResult(
                    actor.character_id, "arrived_no_encounter", opportunity, movement
                ))
                continue

            actor_decision = self._assess(actor, selected, actor.body.location_id)
            if actor_decision.action != "engage":
                results.append(SocialMobilityResult(
                    actor.character_id, actor_decision.action, opportunity, movement,
                    other_character_id=selected.character_id,
                ))
                continue
            other_decision = self._assess(selected, actor, selected.body.location_id)
            if other_decision.action != "engage":
                # The other participant's private decision is not disclosed.
                results.append(SocialMobilityResult(
                    actor.character_id, "no_mutual_contact", opportunity, movement,
                    other_character_id=selected.character_id,
                ))
                continue

            session = self.communication.start_conversation([actor, selected])
            delivery = self.communication.send_turn(
                session.conversation_id, actor, selected,
                actor_decision.opening_message or "",
                source_motivation_id=opportunity.motivation_id,
                occurred_at=world.simulation_time,
            )
            results.append(SocialMobilityResult(
                actor.character_id, "encounter_started", opportunity, movement,
                delivery, selected.character_id,
            ))
        return results

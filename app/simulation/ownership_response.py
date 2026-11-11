"""Autonomous owner-side decisions for pending ownership requests.

The provider receives only the owner's personal context and the requests
addressed to that owner. Its output is a proposal; the ownership service
revalidates and applies any accepted or declined response.
"""
from datetime import datetime
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict

from app.domain.models import (
    CharacterState,
    Goal,
    MemoryEntry,
    OwnershipRequest,
    Relationship,
    WorldState,
)
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.ownership_requests import OwnershipRequestEngine
from app.simulation.social_reactions import SocialReactionEngine


class OwnershipResponseCandidate(BaseModel):
    """A request visible in the owner's own inbox."""

    model_config = ConfigDict(extra="forbid")

    request_id: str
    requester_character_id: str
    requester_name: str
    object_id: str
    object_name: str
    created_at: datetime
    relationship: Relationship | None = None


class OwnershipResponseContext(BaseModel):
    """Bounded context for one owner's independent decision."""

    model_config = ConfigDict(extra="forbid")

    actor_id: str
    actor_name: str
    world_id: str
    location_id: str
    actor_traits: dict[str, float]
    actor_goals: list[Goal]
    actor_relationships: list[Relationship]
    recent_memories: list[MemoryEntry]
    incoming_requests: list[OwnershipResponseCandidate]


class OwnershipResponseDecision(BaseModel):
    """A proposed response to one request, or an explicit decision to defer."""

    model_config = ConfigDict(extra="forbid")

    action: Literal["accept", "decline", "no_action"]
    request_id: str | None = None
    note: str = ""
    rationale: str = ""

    @staticmethod
    def validate_for(decision: "OwnershipResponseDecision", context: OwnershipResponseContext):
        available = {item.request_id for item in context.incoming_requests}
        if decision.action == "no_action":
            if decision.request_id is not None or decision.note:
                raise ValueError("A no_action decision cannot select a request or include a response note.")
            return decision
        if decision.request_id not in available:
            raise ValueError("The selected request is not in the owner's available inbox.")
        return decision


class OwnershipResponseProvider(Protocol):
    """Provider-independent decision interface; implementations may use any model."""

    def decide(self, context: OwnershipResponseContext) -> OwnershipResponseDecision:
        """Choose to accept, decline, or defer one incoming request."""


class OwnershipResponseError(ValueError):
    """Raised when a provider decision is invalid for the current context."""


class OwnershipResponseScheduleResult(BaseModel):
    actor_character_id: str
    status: str
    decision: OwnershipResponseDecision | None = None
    request_id: str | None = None


class OwnershipResponseScheduler:
    """Periodically lets each owner consider pending, currently actionable requests."""

    def __init__(
        self,
        store: SQLiteStore,
        provider: OwnershipResponseProvider,
        *,
        check_interval_seconds: int = 900,
        memory_limit: int = 20,
        reaction_engine: SocialReactionEngine | None = None,
    ):
        if check_interval_seconds < 1 or memory_limit < 1:
            raise ValueError("Ownership response scheduler limits must be positive.")
        self.store = store
        self.provider = provider
        self.check_interval_seconds = check_interval_seconds
        self.memory_limit = memory_limit
        self.request_engine = OwnershipRequestEngine()
        self.reaction_engine = reaction_engine

    def run_cycle(
        self, world: WorldState, characters: list[CharacterState]
    ) -> list[OwnershipResponseScheduleResult]:
        ids = [item.character_id for item in characters]
        if len(ids) != len(set(ids)):
            raise ValueError("Ownership response scheduler character IDs must be unique.")
        if any(item.world_id != world.world_id for item in characters):
            raise ValueError("All ownership response participants must belong to the world.")
        by_id = {item.character_id: item for item in characters}
        pending = self.store.list_ownership_requests(world.world_id, "pending")
        results: list[OwnershipResponseScheduleResult] = []

        for owner in sorted(characters, key=lambda item: item.character_id):
            candidates: list[tuple[OwnershipRequest, CharacterState, object]] = []
            for request in pending:
                if request.owner_character_id != owner.character_id:
                    continue
                requester = by_id.get(request.requester_character_id)
                item = world.objects.get(request.object_id)
                if requester is None or item is None:
                    continue
                if item.owner_character_id != owner.character_id:
                    continue
                if (
                    owner.body.location_id != requester.body.location_id
                    or owner.body.location_id != item.location_id
                ):
                    continue
                candidates.append((request, requester, item))

            if not candidates:
                results.append(OwnershipResponseScheduleResult(
                    actor_character_id=owner.character_id,
                    status="no_pending_requests",
                ))
                continue
            if not self.store.claim_ownership_check(
                owner.character_id, world.simulation_time, self.check_interval_seconds
            ):
                results.append(OwnershipResponseScheduleResult(
                    actor_character_id=owner.character_id,
                    status="cooldown",
                ))
                continue

            context = OwnershipResponseContext(
                actor_id=owner.character_id,
                actor_name=owner.name,
                world_id=owner.world_id,
                location_id=owner.body.location_id,
                actor_traits=dict(owner.traits),
                actor_goals=list(owner.goals),
                actor_relationships=list(owner.relationships.values()),
                recent_memories=self.store.list_memories(owner.character_id)[-self.memory_limit:],
                incoming_requests=[
                    OwnershipResponseCandidate(
                        request_id=request.request_id,
                        requester_character_id=requester.character_id,
                        requester_name=requester.name,
                        object_id=item.object_id,
                        object_name=item.name,
                        created_at=request.created_at,
                        relationship=owner.relationships.get(requester.character_id),
                    )
                    for request, requester, item in candidates
                ],
            )
            try:
                decision = OwnershipResponseDecision.model_validate(
                    self.provider.decide(context)
                )
                OwnershipResponseDecision.validate_for(decision, context)
            except (TypeError, ValueError) as exc:
                results.append(OwnershipResponseScheduleResult(
                    actor_character_id=owner.character_id,
                    status="invalid_decision",
                ))
                continue

            if decision.action == "no_action":
                results.append(OwnershipResponseScheduleResult(
                    actor_character_id=owner.character_id,
                    status="deferred",
                    decision=decision,
                ))
                continue

            selected = next(
                entry for entry in candidates if entry[0].request_id == decision.request_id
            )
            request, requester, _item = selected
            try:
                self.request_engine.respond_to_request(
                    world, owner, requester, request.request_id,
                    decision.action, self.store, note=decision.note,
                    reaction_engine=self.reaction_engine,
                )
            except ValueError:
                results.append(OwnershipResponseScheduleResult(
                    actor_character_id=owner.character_id,
                    status="stale_or_rejected",
                    decision=decision,
                    request_id=request.request_id,
                ))
                continue

            results.append(OwnershipResponseScheduleResult(
                actor_character_id=owner.character_id,
                status=f"responded_{decision.action}",
                decision=decision,
                request_id=request.request_id,
            ))
        return results

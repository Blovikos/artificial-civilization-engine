"""Provider-driven evolution of active interpersonal conflict episodes."""
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field

from app.domain.models import (
    CharacterState, ConflictPerspective, ConflictResolutionState, MemoryEntry,
    SocialConflict,
)
from app.simulation.social_conflicts import SocialConflictContext


class ConflictDynamicsContext(BaseModel):
    model_config = ConfigDict(extra="forbid")

    interaction: SocialConflictContext
    conflict_id: str
    topic: str
    current_tension: float
    current_resolution_state: ConflictResolutionState
    current_stance: str
    current_private_note: str


class ConflictDynamicsDecision(BaseModel):
    """One participant's bounded response to a later interaction."""

    model_config = ConfigDict(extra="forbid")

    tension_delta: float = Field(default=0.0, ge=-0.25, le=0.25)
    recognizes_conflict: bool = False
    resolution_action: Literal["maintain", "resolve", "withdraw"] = "maintain"
    stance: str = Field(default="", max_length=500)
    private_note: str = Field(default="", max_length=500)


class ConflictDynamicsProvider(Protocol):
    def assess(self, context: ConflictDynamicsContext) -> ConflictDynamicsDecision:
        """Assess how the latest interaction changes this participant's conflict."""


class ConflictDynamicsEngine:
    def __init__(self, provider: ConflictDynamicsProvider, *, memory_limit: int = 20):
        if memory_limit < 1:
            raise ValueError("memory_limit must be positive.")
        self.provider = provider
        self.memory_limit = memory_limit

    def update_participant(
        self,
        conflict: SocialConflict,
        subject: CharacterState,
        target: CharacterState,
        perspective: ConflictPerspective,
        *,
        event_id: str,
        interaction_id: str,
        interaction_kind: str,
        interaction_content: str,
        memories: list[MemoryEntry],
    ) -> tuple[ConflictPerspective, ConflictDynamicsDecision]:
        interaction = SocialConflictContext(
            event_id=event_id,
            interaction_id=interaction_id,
            interaction_kind=interaction_kind,
            interaction_content=interaction_content,
            subject_id=subject.character_id,
            target_id=target.character_id,
            subject_name=subject.name,
            target_name=target.name,
            subject_traits=dict(subject.traits),
            subject_goals=list(subject.goals),
            subject_relationships=list(subject.relationships.values()),
            recent_memories=memories[-self.memory_limit:],
        )
        context = ConflictDynamicsContext(
            interaction=interaction,
            conflict_id=conflict.conflict_id,
            topic=conflict.topic,
            current_tension=perspective.tension,
            current_resolution_state=perspective.resolution_state,
            current_stance=perspective.stance,
            current_private_note=perspective.private_note,
        )
        decision = ConflictDynamicsDecision.model_validate(self.provider.assess(context))
        updated = perspective.model_copy(deep=True)
        if perspective.resolution_state == ConflictResolutionState.UNAWARE and decision.recognizes_conflict:
            updated.perceives_conflict = True
            updated.resolution_state = ConflictResolutionState.ONGOING
            updated.tension = min(1.0, max(0.0, perspective.perceived_severity + decision.tension_delta))
        elif perspective.resolution_state == ConflictResolutionState.ONGOING:
            updated.tension = min(1.0, max(0.0, perspective.tension + decision.tension_delta))
        if decision.stance:
            updated.stance = decision.stance
        if decision.private_note:
            updated.private_note = decision.private_note
        if decision.resolution_action == "resolve":
            updated.resolution_state = ConflictResolutionState.RESOLVED
            updated.tension = 0.0
        elif decision.resolution_action == "withdraw":
            updated.resolution_state = ConflictResolutionState.WITHDRAWN
            updated.tension = 0.0
        return updated, decision

    @staticmethod
    def refresh_status(conflict: SocialConflict, occurred_at) -> SocialConflict:
        updated = conflict.model_copy(deep=True)
        states = [item.resolution_state for item in updated.perspectives.values()]
        terminal = {
            ConflictResolutionState.RESOLVED,
            ConflictResolutionState.WITHDRAWN,
            ConflictResolutionState.UNAWARE,
        }
        if all(state in terminal for state in states):
            if any(state == ConflictResolutionState.RESOLVED for state in states):
                from app.domain.models import SocialConflictStatus
                updated.status = SocialConflictStatus.RESOLVED
            else:
                from app.domain.models import SocialConflictStatus
                updated.status = SocialConflictStatus.ABANDONED
            updated.resolved_at = occurred_at
        updated.updated_at = occurred_at
        return updated

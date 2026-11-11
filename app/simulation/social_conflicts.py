"""Participant-specific identification of interpersonal conflict episodes.

Conflict is not inferred from sentiment scores alone. A replaceable provider
assesses each participant independently; no provider means no automatic conflict.
"""
from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.domain.models import (
    CharacterState, ConflictPerspective, Goal, MemoryEntry, Relationship,
    SocialConflict,
)


class SocialConflictContext(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: str
    interaction_id: str
    interaction_kind: str
    interaction_content: str
    subject_id: str
    target_id: str
    subject_name: str
    target_name: str
    subject_traits: dict[str, float]
    subject_goals: list[Goal]
    subject_relationships: list[Relationship]
    recent_memories: list[MemoryEntry]


class ConflictAssessment(BaseModel):
    """A single actor's assessment; severity is subjective, not global truth."""

    model_config = ConfigDict(extra="forbid")

    perceives_conflict: bool
    perceived_severity: float = Field(default=0.0, ge=0.0, le=1.0)
    stance: str = Field(default="", max_length=500)
    private_note: str = Field(default="", max_length=500)

    @model_validator(mode="after")
    def validate_non_conflict_severity(self):
        if not self.perceives_conflict and self.perceived_severity != 0.0:
            raise ValueError("A participant who perceives no conflict must have zero severity.")
        return self


class SocialConflictProvider(Protocol):
    def assess(self, context: SocialConflictContext) -> ConflictAssessment:
        """Assess whether this interaction constitutes a conflict for the subject."""


class SocialConflictEngine:
    def __init__(self, provider: SocialConflictProvider, *, memory_limit: int = 20):
        if memory_limit < 1:
            raise ValueError("memory_limit must be positive.")
        self.provider = provider
        self.memory_limit = memory_limit

    def assess_participant(
        self, subject: CharacterState, target: CharacterState, *,
        event_id: str, interaction_id: str, interaction_kind: str,
        interaction_content: str, memories: list[MemoryEntry],
    ) -> ConflictAssessment:
        context = SocialConflictContext(
            event_id=event_id, interaction_id=interaction_id,
            interaction_kind=interaction_kind, interaction_content=interaction_content,
            subject_id=subject.character_id, target_id=target.character_id,
            subject_name=subject.name, target_name=target.name,
            subject_traits=dict(subject.traits),
            subject_goals=list(subject.goals),
            subject_relationships=list(subject.relationships.values()),
            recent_memories=memories[-self.memory_limit:],
        )
        return ConflictAssessment.model_validate(self.provider.assess(context))

    @staticmethod
    def create_episode(
        *,
        world_id: str, participant_ids: list[str], trigger_event_id: str,
        interaction_id: str, interaction_kind: str, topic: str,
        perspectives: dict[str, ConflictPerspective], occurred_at,
    ) -> SocialConflict:
        if not any(item.perceives_conflict for item in perspectives.values()):
            raise ValueError("At least one participant must perceive a conflict.")
        return SocialConflict(
            world_id=world_id, participant_ids=participant_ids,
            trigger_event_id=trigger_event_id, interaction_id=interaction_id,
            interaction_kind=interaction_kind, topic=topic,
            perspectives=perspectives, created_at=occurred_at, updated_at=occurred_at,
        )

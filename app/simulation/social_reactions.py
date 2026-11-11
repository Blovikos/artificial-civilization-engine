"""Actor-specific, provider-driven social reactions to interpersonal outcomes.

No universal rule says that acceptance increases affection or refusal reduces
trust. Each participant gets a separate assessment from their own perspective.
"""
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field

from app.domain.models import CharacterState, Goal, MemoryEntry, Relationship


class SocialReactionContext(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: str
    request_id: str = ""
    outcome: Literal["accepted", "declined"] = "accepted"
    object_name: str = ""
    interaction_kind: str | None = None
    interaction_content: str | None = None
    subject_id: str
    target_id: str
    subject_name: str
    target_name: str
    subject_traits: dict[str, float]
    subject_goals: list[Goal]
    subject_relationships: list[Relationship]
    recent_memories: list[MemoryEntry]


class SocialReaction(BaseModel):
    """Small directional changes to one character's view of another."""

    model_config = ConfigDict(extra="forbid")

    familiarity_delta: float = Field(default=0.0, ge=-0.1, le=0.1)
    trust_delta: float = Field(default=0.0, ge=-0.1, le=0.1)
    affection_delta: float = Field(default=0.0, ge=-0.1, le=0.1)
    respect_delta: float = Field(default=0.0, ge=-0.1, le=0.1)
    note: str = Field(default="", max_length=500)


class SocialReactionProvider(Protocol):
    """Replaceable model interface for one-sided interpretation of an event."""

    def assess(self, context: SocialReactionContext) -> SocialReaction:
        """Assess how the subject interprets the event and target."""


class SocialReactionEngine:
    def __init__(self, provider: SocialReactionProvider, *, memory_limit: int = 20):
        if memory_limit < 1:
            raise ValueError("memory_limit must be positive.")
        self.provider = provider
        self.memory_limit = memory_limit

    def assess(
        self,
        subject: CharacterState,
        target: CharacterState,
        *,
        event_id: str,
        request_id: str,
        outcome: Literal["accepted", "declined"],
        object_name: str,
        memories: list[MemoryEntry],
    ) -> SocialReaction:
        context = SocialReactionContext(
            event_id=event_id,
            request_id=request_id,
            outcome=outcome,
            object_name=object_name,
            subject_id=subject.character_id,
            target_id=target.character_id,
            subject_name=subject.name,
            target_name=target.name,
            subject_traits=dict(subject.traits),
            subject_goals=list(subject.goals),
            subject_relationships=list(subject.relationships.values()),
            recent_memories=memories[-self.memory_limit:],
        )
        reaction = SocialReaction.model_validate(self.provider.assess(context))
        return reaction

    def assess_interaction(
        self,
        subject: CharacterState,
        target: CharacterState,
        *,
        event_id: str,
        interaction_id: str,
        interaction_kind: str,
        interaction_content: str,
        memories: list[MemoryEntry],
    ) -> SocialReaction:
        """Interpret a shared interaction from one participant's private perspective."""
        context = SocialReactionContext(
            event_id=event_id,
            request_id=interaction_id,
            outcome="accepted",
            object_name="",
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
        return SocialReaction.model_validate(self.provider.assess(context))
    @staticmethod
    def apply(
        subject: CharacterState,
        target_character_id: str,
        reaction: SocialReaction,
        *,
        event_id: str,
        occurred_at,
    ) -> Relationship:
        relationship = subject.relationships.get(target_character_id)
        if relationship is None:
            relationship = Relationship(target_character_id=target_character_id)
            subject.relationships[target_character_id] = relationship

        for field in ("familiarity", "trust", "affection", "respect"):
            value = getattr(relationship, field) + getattr(reaction, f"{field}_delta")
            if not 0.0 <= value <= 1.0:
                raise ValueError(f"Social reaction would move {field} outside [0, 1].")
            setattr(relationship, field, value)
        return relationship

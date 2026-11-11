"""Provider-driven, character-specific social motivation assessment."""
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.domain.models import (
    CharacterState, EventType, Goal, MemoryEntry, MemorySource, Relationship, SocialMotivation,
    SocialMotivationStatus, WorldEvent,
)


class SocialMotivationProposal(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: str = Field(min_length=1, max_length=64)
    target_character_id: str | None = None
    description: str = Field(min_length=1, max_length=500)
    reason: str = Field(default="", max_length=500)
    intensity: float = Field(default=0.5, ge=0.0, le=1.0)


class SocialMotivationContext(BaseModel):
    model_config = ConfigDict(extra="forbid")

    world_id: str
    character_id: str
    character_name: str
    traits: dict[str, float]
    goals: list[Goal]
    relationships: list[Relationship]
    current_motivations: list[SocialMotivation]
    recent_memories: list[MemoryEntry]


class SocialMotivationAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    motivations: list[SocialMotivationProposal] = Field(default_factory=list)
    completed_motivation_ids: list[str] = Field(default_factory=list)
    abandoned_motivation_ids: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_unique_decisions(self):
        keys = [(item.kind, item.target_character_id) for item in self.motivations]
        if len(keys) != len(set(keys)):
            raise ValueError("Social motivation proposals must have unique kind/target pairs.")
        if len(self.completed_motivation_ids) != len(set(self.completed_motivation_ids)):
            raise ValueError("Completed motivation IDs must be unique.")
        if len(self.abandoned_motivation_ids) != len(set(self.abandoned_motivation_ids)):
            raise ValueError("Abandoned motivation IDs must be unique.")
        if set(self.completed_motivation_ids) & set(self.abandoned_motivation_ids):
            raise ValueError("A motivation cannot be completed and abandoned together.")
        return self


class SocialMotivationProvider(Protocol):
    def assess(self, context: SocialMotivationContext) -> SocialMotivationAssessment:
        """Return this character's current social intentions and explicit endings."""


@dataclass
class SocialMotivationResult:
    character: CharacterState
    events: list[WorldEvent]
    memories: list[MemoryEntry]


class SocialMotivationEngine:
    def __init__(self, provider: SocialMotivationProvider, *, memory_limit: int = 30):
        if memory_limit < 1:
            raise ValueError("memory_limit must be positive.")
        self.provider = provider
        self.memory_limit = memory_limit

    def reconcile(
        self,
        character: CharacterState,
        *,
        memories: list[MemoryEntry],
        occurred_at: datetime,
    ) -> SocialMotivationResult:
        """Assess on a working copy; callers persist the returned result atomically."""
        working = character.model_copy(deep=True)
        context = SocialMotivationContext(
            world_id=working.world_id,
            character_id=working.character_id,
            character_name=working.name,
            traits=dict(working.traits),
            goals=list(working.goals),
            relationships=list(working.relationships.values()),
            current_motivations=[
                item for item in working.social_motivations
                if item.status == SocialMotivationStatus.ACTIVE
            ],
            recent_memories=memories[-self.memory_limit:],
        )
        assessment = SocialMotivationAssessment.model_validate(self.provider.assess(context))
        active = {
            item.motivation_id: item
            for item in working.social_motivations
            if item.status == SocialMotivationStatus.ACTIVE
        }
        requested_terminal = set(assessment.completed_motivation_ids) | set(assessment.abandoned_motivation_ids)
        unknown = requested_terminal - set(active)
        if unknown:
            raise ValueError(f"Provider referenced unknown active motivation IDs: {sorted(unknown)}")
        terminal_keys = {
            (active[motivation_id].kind, active[motivation_id].target_character_id)
            for motivation_id in requested_terminal
        }
        proposed_keys = {(item.kind, item.target_character_id) for item in assessment.motivations}
        if terminal_keys & proposed_keys:
            raise ValueError("A motivation cannot be updated and terminated in the same assessment.")
        existing_keys = [(item.kind, item.target_character_id) for item in active.values()]
        if len(existing_keys) != len(set(existing_keys)):
            raise ValueError("Character has duplicate active social motivation keys.")

        events: list[WorldEvent] = []
        new_memories: list[MemoryEntry] = []

        def record(motivation: SocialMotivation, event_type: EventType, description: str) -> None:
            event = WorldEvent(
                world_id=working.world_id,
                event_type=event_type,
                occurred_at=occurred_at,
                actor_character_id=working.character_id,
                location_id=working.body.location_id,
                payload={
                    "motivation_id": motivation.motivation_id,
                    "kind": motivation.kind,
                    "target_character_id": motivation.target_character_id,
                    "intensity": motivation.intensity,
                    "status": motivation.status.value,
                },
            )
            events.append(event)
            new_memories.append(MemoryEntry(
                character_id=working.character_id,
                source=MemorySource.EXPERIENCED,
                content=description,
                event_id=event.event_id,
                occurred_at=occurred_at,
                recorded_at=occurred_at,
                tags=["social", "social_motivation", f"motivation:{motivation.motivation_id}", f"kind:{motivation.kind}"],
            ))
            working.memory_ids.append(new_memories[-1].memory_id)

        existing_by_key = {
            (item.kind, item.target_character_id): item
            for item in active.values()
        }
        for proposal in assessment.motivations:
            if proposal.target_character_id == working.character_id:
                raise ValueError("A social motivation cannot target its own character.")
            existing = existing_by_key.get((proposal.kind, proposal.target_character_id))
            if existing is None:
                motivation = SocialMotivation(
                    kind=proposal.kind,
                    target_character_id=proposal.target_character_id,
                    description=proposal.description,
                    reason=proposal.reason,
                    intensity=proposal.intensity,
                    created_at=occurred_at,
                    updated_at=occurred_at,
                )
                working.social_motivations.append(motivation)
                record(motivation, EventType.SOCIAL_MOTIVATION_CREATED,
                       proposal.reason or proposal.description)
                continue
            changed = any((
                existing.description != proposal.description,
                existing.reason != proposal.reason,
                existing.intensity != proposal.intensity,
            ))
            if changed:
                existing.description = proposal.description
                existing.reason = proposal.reason
                existing.intensity = proposal.intensity
                existing.updated_at = occurred_at
                record(existing, EventType.SOCIAL_MOTIVATION_UPDATED,
                       proposal.reason or proposal.description)

        for motivation_id, status, event_type in (
            (item, SocialMotivationStatus.COMPLETED, EventType.SOCIAL_MOTIVATION_COMPLETED)
            for item in assessment.completed_motivation_ids
        ):
            motivation = active[motivation_id]
            motivation.status = status
            motivation.updated_at = occurred_at
            record(motivation, event_type, f"I no longer need to pursue this social intention: {motivation.description}")
        for motivation_id, status, event_type in (
            (item, SocialMotivationStatus.ABANDONED, EventType.SOCIAL_MOTIVATION_ABANDONED)
            for item in assessment.abandoned_motivation_ids
        ):
            motivation = active[motivation_id]
            motivation.status = status
            motivation.updated_at = occurred_at
            record(motivation, event_type, f"I have abandoned this social intention: {motivation.description}")

        return SocialMotivationResult(character=working, events=events, memories=new_memories)

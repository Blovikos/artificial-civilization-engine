"""Social information, testimony evaluation, and evidence-based trust updates.

This module keeps reported claims separate from authoritative world state.
It does not decide whether a speaker is honest from a single unsupported claim.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum

from app.domain.models import (
    CharacterState,
    MemoryEntry,
    MemorySource,
    Relationship,
    utc_now,
)


@dataclass(frozen=True)
class SocialClaim:
    """A structured proposition communicated by one inhabitant to another."""

    subject_id: str
    predicate: str
    object_value: str

    def __post_init__(self) -> None:
        if not self.subject_id.strip():
            raise ValueError("Claim subject_id must not be empty.")
        if not self.predicate.strip():
            raise ValueError("Claim predicate must not be empty.")
        if not self.object_value.strip():
            raise ValueError("Claim object_value must not be empty.")

    @property
    def statement(self) -> str:
        return f"{self.subject_id} {self.predicate} {self.object_value}"


class ClaimVerdict(str, Enum):
    CORROBORATED = "corroborated"
    CONTRADICTED = "contradicted"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class ClaimAssessment:
    verdict: ClaimVerdict
    matching_belief_ids: tuple[str, ...] = ()
    conflicting_belief_ids: tuple[str, ...] = ()


class SocialInformationEngine:
    """Stores another inhabitant's claim as reported personal information."""

    def receive(
        self,
        recipient: CharacterState,
        source_character_id: str,
        claim: SocialClaim,
        *,
        testimony_id: str,
        occurred_at: datetime | None = None,
        confidence: float = 0.7,
    ) -> MemoryEntry:
        if not source_character_id.strip():
            raise ValueError("A testimony source is required.")
        if source_character_id == recipient.character_id:
            raise ValueError("A character cannot be its own testimony source.")
        if not testimony_id.strip():
            raise ValueError("testimony_id must not be empty.")
        return MemoryEntry(
            character_id=recipient.character_id,
            source=MemorySource.REPORTED,
            source_character_id=source_character_id,
            content=f"{source_character_id} reported: {claim.statement}",
            confidence=confidence,
            occurred_at=occurred_at or utc_now(),
            tags=[
                "social:testimony",
                f"testimony:{testimony_id}",
                f"claim:subject:{claim.subject_id}",
                f"claim:predicate:{claim.predicate}",
                f"claim:value:{claim.object_value}",
            ],
        )


class ClaimEvaluator:
    """Compares structured testimony with the recipient's current beliefs only."""

    def evaluate(
        self,
        recipient: CharacterState,
        claim: SocialClaim,
    ) -> ClaimAssessment:
        relevant = [
            belief for belief in recipient.beliefs
            if belief.is_current
            and belief.subject_id == claim.subject_id
            and belief.predicate == claim.predicate
        ]
        matching = tuple(
            belief.belief_id for belief in relevant
            if belief.object_value == claim.object_value
        )
        conflicting = tuple(
            belief.belief_id for belief in relevant
            if belief.object_value != claim.object_value
        )
        if matching:
            return ClaimAssessment(ClaimVerdict.CORROBORATED, matching)
        if conflicting:
            return ClaimAssessment(
                ClaimVerdict.CONTRADICTED,
                conflicting_belief_ids=conflicting,
            )
        return ClaimAssessment(ClaimVerdict.UNKNOWN)


class TrustModel:
    """Updates a recipient's estimate of a source using explicitly verified outcomes.

    A Beta(1, 1) prior prevents one outcome from forcing trust to 0 or 1.
    Only externally/otherwise verified outcomes should be submitted here.
    """

    def record_verified_outcome(
        self,
        recipient: CharacterState,
        source_character_id: str,
        testimony_id: str,
        *,
        was_accurate: bool,
    ) -> Relationship:
        if not source_character_id.strip():
            raise ValueError("A testimony source is required.")
        if source_character_id == recipient.character_id:
            raise ValueError("A character cannot assess itself as a source.")
        if not testimony_id.strip():
            raise ValueError("testimony_id must not be empty.")

        relationship = recipient.relationships.get(source_character_id)
        if relationship is None:
            relationship = Relationship(target_character_id=source_character_id)
            recipient.relationships[source_character_id] = relationship
        if testimony_id in relationship.evaluated_testimony_ids:
            return relationship

        relationship.evaluated_testimony_ids.append(testimony_id)
        relationship.testimony_count += 1
        if was_accurate:
            relationship.verified_testimonies += 1
        else:
            relationship.disproved_testimonies += 1
        relationship.familiarity = min(1.0, relationship.familiarity + 0.05)
        relationship.trust = (
            (relationship.verified_testimonies + 1)
            / (relationship.testimony_count + 2)
        )
        return relationship


def select_location_report(
    recipient: CharacterState, memories: list[MemoryEntry], object_id: str, at: datetime,
) -> tuple[str, str] | None:
    """Pick a recent, credible lead for an object, using the recipient's evidence."""
    latest_by_source = {}
    for memory in memories:
        source = memory.source_character_id
        if (
            memory.character_id != recipient.character_id or memory.source != MemorySource.REPORTED
            or not source or source == recipient.character_id
            or f"world:{recipient.world_id}" not in memory.tags
            or "social:message" not in memory.tags or "social:testimony" not in memory.tags
            or f"claim:subject:{object_id}" not in memory.tags
            or "claim:predicate:current_location" not in memory.tags
            or not at - timedelta(days=1) <= memory.occurred_at <= at
        ):
            continue
        prior = latest_by_source.get(source)
        if prior is None or (memory.occurred_at, memory.memory_id) > (prior.occurred_at, prior.memory_id):
            latest_by_source[source] = memory

    candidates = []
    for source, memory in latest_by_source.items():
        relationship = recipient.relationships.get(source)
        if relationship is None or relationship.trust < 0.6:
            continue
        destinations = [tag.removeprefix("claim:value:") for tag in memory.tags
                        if tag.startswith("claim:value:")]
        if len(destinations) != 1 or not destinations[0]:
            continue
        destination = destinations[0]
        fresher_location = any(
            belief.is_current and belief.subject_id == object_id
            and belief.predicate == "current_location" and belief.object_value != destination
            and belief.last_updated_at >= memory.occurred_at
            for belief in recipient.beliefs
        )
        already_checked = any(
            visit.character_id == recipient.character_id and visit.source == MemorySource.OBSERVED
            and memory.occurred_at <= visit.occurred_at <= at
            and f"world:{recipient.world_id}" in visit.tags
            and f"observed-location:{destination}" in visit.tags
            for visit in memories
        )
        if not fresher_location and not already_checked:
            candidates.append((relationship.trust, memory, destination))

    if not candidates:
        return None
    strongest_trust = max(trust for trust, _, _ in candidates)
    strongest = [(memory, destination) for trust, memory, destination in candidates
                 if trust == strongest_trust]
    if len({destination for _, destination in strongest}) != 1:
        return None
    memory, destination = max(strongest, key=lambda item: (item[0].occurred_at, item[0].memory_id))
    return destination, memory.memory_id

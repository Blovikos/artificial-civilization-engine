"""Social information, testimony evaluation, and evidence-based trust updates.

This module keeps reported claims separate from authoritative world state.
It does not decide whether a speaker is honest from a single unsupported claim.
"""
from dataclasses import dataclass
from datetime import datetime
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


class TestimonyVerdict(str, Enum):
    CORROBORATED = "corroborated"
    CONTRADICTED = "contradicted"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class TestimonyEvaluation:
    verdict: TestimonyVerdict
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


class TestimonyEvaluator:
    """Compares structured testimony with the recipient's current beliefs only."""

    def evaluate(
        self,
        recipient: CharacterState,
        claim: SocialClaim,
    ) -> TestimonyEvaluation:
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
            return TestimonyEvaluation(TestimonyVerdict.CORROBORATED, matching)
        if conflicting:
            return TestimonyEvaluation(
                TestimonyVerdict.CONTRADICTED,
                conflicting_belief_ids=conflicting,
            )
        return TestimonyEvaluation(TestimonyVerdict.UNKNOWN)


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

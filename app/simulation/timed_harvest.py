"""Core-owned, opt-in transactional interface for voluntary timed extraction.

No ecology, body-readiness, production, or wage coefficients live here.
The trusted domain adapter owns authorization and material settlement; a
policy/LLM can only submit a TimedHarvestRequest via ActionProposal.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from pydantic import Field

from app.domain.models import ACEModel, ActionProposal, CharacterState, WorldState
from app.persistence.sqlite_store import SQLiteStore


class TimedHarvestRequest(ACEModel):
    """Version 1 proposal payload; duration is deliberately NOT proposal-owned."""

    source_id: str = Field(min_length=1)
    organization_id: str = Field(min_length=1)
    facility_id: str = Field(min_length=1)
    local_day: int = Field(ge=0, strict=True)
    quantity: int = Field(gt=0, strict=True)


class TimedHarvestAuthorization(ACEModel):
    """Trusted biology/authority answer; no implicit or default elapsed time."""

    duration_seconds: int = Field(gt=0, strict=True)
    # Trusted exertion scalar; no agent-supplied body effect. None keeps
    # pre-domain Core fake authorities backward-compatible (no exertion).
    labor_intensity: float | None = Field(
        default=None, gt=0, le=1, strict=True, allow_inf_nan=False,
    )


class TimedHarvestReceipt(ACEModel):
    """Material evidence supplied by the trusted domain transaction."""

    action_id: str = Field(min_length=1)
    harvest_id: str = Field(min_length=1)
    world_id: str = Field(min_length=1)
    actor_id: str = Field(min_length=1)
    source_id: str = Field(min_length=1)
    organization_id: str = Field(min_length=1)
    facility_id: str = Field(min_length=1)
    local_day: int = Field(ge=0, strict=True)
    quantity: int = Field(gt=0, strict=True)
    resulting_stack_id: str = Field(min_length=1)
    harvest_event_id: str = Field(min_length=1)


class TimedHarvestAuthority(Protocol):
    """Trusted adapter, NOT a resident decision provider.

    authorize performs non-mutating preflight, including body availability,
    local rights and domain-defined duration. settle REVALIDATES those rules
    under BEGIN IMMEDIATE and applies finite source debit and owned inventory
    credit using the supplied connection. It must not commit/rollback itself.
    """

    def authorize(
        self, world: WorldState, actor: CharacterState,
        request: TimedHarvestRequest, store: SQLiteStore,
    ) -> TimedHarvestAuthorization: ...

    def settle(
        self, connection: sqlite3.Connection, world: WorldState,
        actor: CharacterState, request: TimedHarvestRequest,
        authorization: TimedHarvestAuthorization, completed_at: datetime,
        action_id: str,
    ) -> TimedHarvestReceipt: ...


@dataclass(frozen=True)
class TimedHarvestPreconditions:
    """Immutable complete pre-step snapshots, required even for denied harvests."""

    expected_world_json: str
    expected_characters: dict[str, str]


@dataclass(frozen=True)
class TimedHarvestCommit:
    """Prepared core transaction envelope, never exposed to a provider."""

    action_id: str
    world_id: str
    actor_id: str
    request: TimedHarvestRequest
    authorization: TimedHarvestAuthorization
    authority: TimedHarvestAuthority
    expected_world_json: str
    expected_characters: dict[str, str]

    def settle(
        self, connection: sqlite3.Connection, world: WorldState,
        actor: CharacterState, completed_at: datetime,
    ) -> TimedHarvestReceipt:
        receipt = TimedHarvestReceipt.model_validate(self.authority.settle(
            connection, world, actor, self.request, self.authorization,
            completed_at, self.action_id,
        ))
        expected = {
            "action_id": self.action_id,
            "world_id": self.world_id,
            "actor_id": self.actor_id,
            "source_id": self.request.source_id,
            "organization_id": self.request.organization_id,
            "facility_id": self.request.facility_id,
            "local_day": self.request.local_day,
            "quantity": self.request.quantity,
        }
        if any(getattr(receipt, key) != value for key, value in expected.items()):
            raise ValueError("Timed harvest receipt disagrees with committed proposal.")
        return receipt


def proposal_identity(world_id: str, actor_id: str, request: TimedHarvestRequest) -> str:
    """Hashed replay identity; no raw proposal or rationale persisted."""
    canonical = json.dumps({
        "api": "ace.timed_harvest.v1",
        "world_id": world_id,
        "actor_id": actor_id,
        "request": request.model_dump(mode="json"),
    }, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

def attempt_identity(proposal: ActionProposal) -> str:
    """SHA-256 replay envelope, including rejected proposals without raw parameters."""
    canonical = json.dumps({
        "api": "ace.timed_harvest.attempt.v1",
        "world_id": proposal.world_id,
        "actor_id": proposal.actor_character_id,
        "action_type": proposal.action_type,
        "parameters": proposal.model_dump(mode="json")["parameters"],
    }, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

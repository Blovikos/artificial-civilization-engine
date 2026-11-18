"""Biology-only opt-in B harvest completion on a post-passive actor.

Core owns [start, due), active occupancy, the single SQLite transaction and
exactly-once terminal receipt. Economy owns the finite source/wage settlement.
This helper applies only the existing signed labor law, never world time.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.domain.models import CharacterState
from app.simulation.physical_adaptation import PhysicalAdaptationEngine
from app.simulation.timed_harvest import TimedHarvestAuthorization
from app.simulation.timed_renewable_harvest import HarvestPhysicalPolicy, RenewableResourceError


HARVEST_BODY_COMPLETION_V1 = "biology.harvest_body_completion.v1"


class HarvestBodyCompletionV1(BaseModel):
    """Trusted body-effect metadata, to be linked to actual material/pay receipts."""

    model_config = ConfigDict(frozen=True, extra="forbid")
    contract_version: Literal["biology.harvest_body_completion.v1"] = HARVEST_BODY_COMPLETION_V1
    action_id: str = Field(min_length=1)
    actor_id: str = Field(min_length=1)
    started_at: datetime
    completed_at: datetime
    duration_seconds: int = Field(gt=0, strict=True)
    labor_intensity: float = Field(gt=0, le=1, allow_inf_nan=False)
    energy_cost: float = Field(ge=0, le=0.5, allow_inf_nan=False)
    energy_before: float = Field(ge=0, le=1, allow_inf_nan=False)
    energy_after: float = Field(ge=0, le=1, allow_inf_nan=False)
    acute_fatigue_before: float = Field(ge=0, le=1, allow_inf_nan=False)
    acute_fatigue_after: float = Field(ge=0, le=1, allow_inf_nan=False)


def _check_limits(actor: CharacterState, policy: HarvestPhysicalPolicy) -> None:
    """Same end-state eligibility thresholds as historical _verify_body.

    No future-time approximation here: B passive time has ALREADY elapsed.
    """
    body = actor.body
    if body.physical_condition is None:
        raise RenewableResourceError("Timed harvest needs an explicit physical-condition profile.")
    if body.health < policy.minimum_health:
        raise RenewableResourceError("Actor health is insufficient for extraction.")
    if body.energy < policy.minimum_energy:
        raise RenewableResourceError("Actor energy prevents harvest.")
    if body.hunger > policy.maximum_hunger:
        raise RenewableResourceError("Actor hunger prevents harvest.")
    if body.thirst > policy.maximum_thirst:
        raise RenewableResourceError("Actor thirst prevents harvest.")
    if body.physical_condition.acute_fatigue > policy.maximum_acute_fatigue:
        raise RenewableResourceError("Actor is too fatigued to harvest.")


def complete_harvest_exertion(
    end_actor: CharacterState, *, signed_policy: HarvestPhysicalPolicy,
    authorization: TimedHarvestAuthorization, action_id: str,
    started_at: datetime, completed_at: datetime,
) -> HarvestBodyCompletionV1:
    """Apply exactly one occupational load to the real post-passive B actor.

    Call only once, from trusted Core's completion branch, after shared
    physical_time.v1 advancement and Economy's actual successful harvest,
    inside the SAME BEGIN IMMEDIATE. The caller supplies the authoritative
    start-bound policy/authorization, not provider payload. Core persists the
    returned receipt with the material/wage receipt and an at-most-once terminal
    action. If this raises, the entire boundary and Economy writes roll back.

    Preflight TimedRenewableHarvestAuthority._verify_body is predictive only.
    Do NOT re-run that preflight or any NeedsEngine/physical-time advance here.
    """
    if (type(end_actor) is not CharacterState
            or type(signed_policy) is not HarvestPhysicalPolicy
            or type(authorization) is not TimedHarvestAuthorization
            or not isinstance(action_id, str) or not 0 < len(action_id) <= 200
            or type(started_at) is not datetime
            or type(completed_at) is not datetime
            or started_at.utcoffset() != timedelta(0)
            or completed_at.utcoffset() != timedelta(0)
            or started_at.microsecond or completed_at.microsecond
            or completed_at - started_at != timedelta(seconds=authorization.duration_seconds)
            or authorization.labor_intensity != signed_policy.labor_intensity):
        raise RenewableResourceError("Unsigned or mismatched completed harvest body terms.")

    _check_limits(end_actor, signed_policy)
    # Keep the caller's post-passive actor untouched if physical limits reject
    # the load. Core uses a detached 12-resident snapshot until SQL commit.
    candidate = end_actor.model_copy(deep=True)
    before_energy = candidate.body.energy
    before_fatigue = candidate.body.physical_condition.acute_fatigue
    energy_cost, _ = PhysicalAdaptationEngine().record_labor(
        candidate.body, signed_policy.labor_intensity, authorization.duration_seconds,
    )
    candidate.body.energy = max(0.0, candidate.body.energy - energy_cost)
    _check_limits(candidate, signed_policy)
    receipt = HarvestBodyCompletionV1(
        action_id=action_id, actor_id=end_actor.character_id,
        started_at=started_at, completed_at=completed_at,
        duration_seconds=authorization.duration_seconds,
        labor_intensity=signed_policy.labor_intensity,
        energy_cost=energy_cost, energy_before=before_energy,
        energy_after=candidate.body.energy,
        acute_fatigue_before=before_fatigue,
        acute_fatigue_after=candidate.body.physical_condition.acute_fatigue,
    )
    end_actor.body = candidate.body
    return receipt

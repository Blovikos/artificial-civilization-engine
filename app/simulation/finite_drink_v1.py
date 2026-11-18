"""Biology-owned opt-in finite lawful drink terms for Core #178's writer.

No wallet, stock, reservation, clock or authoritative snapshot is persisted
here. Core owns start/complete/cancel CAS and persistence in one SQLite writer.
Legacy ActionExecutor.drink must NOT be used as this contract's settlement.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from math import isfinite
from typing import Literal, Sequence

from pydantic import BaseModel, ConfigDict, Field

from app.domain.models import CharacterState, WorldObject, WorldState


FINITE_DRINK_CONTRACT_V1 = "biology.finite_drink.v1"
MAX_WATER_ML = 10_000_000


class FiniteDrinkDenied(ValueError):
    """Fail-closed physical or access authorization failure."""

    def __init__(self, failure_code: str):
        super().__init__(failure_code)
        self.failure_code = failure_code


class FiniteDrinkRequestV1(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    world_id: str = Field(min_length=1)
    actor_id: str = Field(min_length=1)
    action_id: str = Field(min_length=1)
    source_object_id: str = Field(min_length=1)


class TrustedDrinkGrantV1(BaseModel):
    """Fetched from authoritative permissions storage; NEVER provider parameters."""

    model_config = ConfigDict(frozen=True, extra="forbid")
    grant_id: str = Field(min_length=1)
    world_id: str = Field(min_length=1)
    source_object_id: str = Field(min_length=1)
    owner_character_id: str = Field(min_length=1)
    grantee_character_id: str = Field(min_length=1)


class FiniteDrinkReservationV1(BaseModel):
    """Core must durably reserve this exact amount in its transaction at start."""

    model_config = ConfigDict(frozen=True, extra="forbid")
    contract_version: Literal["biology.finite_drink.v1"] = FINITE_DRINK_CONTRACT_V1
    action_id: str
    world_id: str
    actor_id: str
    source_object_id: str
    location_id: str
    source_owner_id: str | None
    access_kind: Literal["public", "owner", "trusted_grant"]
    grant_id: str | None = None
    origin_receipt: str
    volume_ml: int = Field(ge=1, le=MAX_WATER_ML)
    source_capacity_ml: int = Field(ge=1, le=MAX_WATER_ML)
    duration_seconds: int = Field(ge=1, le=86400)
    thirst_relief: float = Field(gt=0, le=1, allow_inf_nan=False)
    started_at: datetime
    due_at: datetime


class FiniteDrinkCompletionV1(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    contract_version: Literal["biology.finite_drink.v1"] = FINITE_DRINK_CONTRACT_V1
    action_id: str
    source_object_id: str
    origin_receipt: str
    grant_id: str | None
    access_kind: str
    volume_ml: int
    stock_before_ml: int
    stock_after_ml: int
    thirst_before: float
    thirst_after: float
    thirst_relief: float
    started_at: datetime
    completed_at: datetime


def _positive_int(value: object, minimum: int, maximum: int, failure: str) -> int:
    if type(value) is not int or not minimum <= value <= maximum:
        raise FiniteDrinkDenied(failure)
    return value


def _parameters(item: WorldObject) -> tuple[int, int, int, int, float, str]:
    p = item.properties
    if p.get("consumable_type") != "water" or "quantity" in p:
        # Forbid a dual legacy quantity ledger on this opt-in source.
        raise FiniteDrinkDenied("wrong_or_legacy_source")
    capacity = _positive_int(p.get("water_capacity_ml"), 1, MAX_WATER_ML, "invalid_water_capacity")
    stock = _positive_int(p.get("water_quantity_ml"), 0, capacity, "invalid_water_stock")
    portion = _positive_int(p.get("water_portion_ml"), 1, capacity, "invalid_water_portion")
    duration = _positive_int(p.get("water_duration_seconds"), 1, 86400, "invalid_water_duration")
    relief = p.get("water_thirst_relief")
    if type(relief) not in (int, float) or not isfinite(relief) or not 0 < relief <= 1:
        raise FiniteDrinkDenied("invalid_thirst_relief")
    receipt = p.get("water_origin_receipt")
    if not isinstance(receipt, str) or not receipt.strip():
        raise FiniteDrinkDenied("missing_water_origin")
    return capacity, stock, portion, duration, float(relief), receipt


def _legal_access(
    item: WorldObject, actor_id: str, world_id: str,
    trusted_grants: Sequence[TrustedDrinkGrantV1],
) -> tuple[str, str | None]:
    owner = item.owner_character_id
    if owner is None:
        if item.properties.get("water_access_policy") == "public":
            return "public", None
        raise FiniteDrinkDenied("water_not_public")
    if owner == actor_id:
        return "owner", None
    # Grant rows may only be supplied by Core's trusted ownership authority,
    # not action parameters or item.properties.
    matches = [
        grant for grant in trusted_grants
        if isinstance(grant, TrustedDrinkGrantV1)
        and grant.world_id == world_id
        and grant.source_object_id == item.object_id
        and grant.owner_character_id == owner
        and grant.grantee_character_id == actor_id
    ]
    if len(matches) != 1:
        raise FiniteDrinkDenied("water_access_denied")
    return "trusted_grant", matches[0].grant_id


def _validate_local(
    world: WorldState, actor: CharacterState, source_object_id: str
) -> WorldObject:
    if world.properties.get("biology_finite_drink_contract") != FINITE_DRINK_CONTRACT_V1:
        raise FiniteDrinkDenied("finite_drink_opt_in_required")
    if actor.world_id != world.world_id:
        raise FiniteDrinkDenied("wrong_world")
    if actor.body.location_id not in world.locations:
        raise FiniteDrinkDenied("invalid_actor_location")
    item = world.objects.get(source_object_id)
    if item is None or item.location_id != actor.body.location_id:
        raise FiniteDrinkDenied("water_not_local")
    return item


def _validate_utc(time: datetime) -> None:
    if time.tzinfo is None or time.utcoffset() != timedelta(0):
        raise FiniteDrinkDenied("utc_time_required")


def authorize_drink(
    world: WorldState,
    actor: CharacterState,
    request: FiniteDrinkRequestV1,
    active_reservations: Sequence[FiniteDrinkReservationV1] = (),
    trusted_grants: Sequence[TrustedDrinkGrantV1] = (),
) -> FiniteDrinkReservationV1:
    """Pure preflight; repeat INSIDE Core BEGIN IMMEDIATE before reserving."""
    if not isinstance(request, FiniteDrinkRequestV1):
        raise FiniteDrinkDenied("invalid_drink_request")
    if request.world_id != world.world_id or request.actor_id != actor.character_id:
        raise FiniteDrinkDenied("drink_identity_mismatch")
    _validate_utc(world.simulation_time)
    item = _validate_local(world, actor, request.source_object_id)
    capacity, stock, portion, duration, relief, origin = _parameters(item)
    kind, grant_id = _legal_access(item, actor.character_id, world.world_id, trusted_grants)

    if any(r.action_id == request.action_id for r in active_reservations):
        raise FiniteDrinkDenied("duplicate_drink_action")
    if any(r.actor_id == actor.character_id for r in active_reservations):
        # Core also checks occupancy by other action types.
        raise FiniteDrinkDenied("actor_already_drinking")
    claimed = sum(
        r.volume_ml for r in active_reservations
        if r.world_id == world.world_id and r.source_object_id == item.object_id
    )
    if stock - claimed < portion:
        raise FiniteDrinkDenied("water_depleted_or_reserved")
    return FiniteDrinkReservationV1(
        action_id=request.action_id, world_id=world.world_id,
        actor_id=actor.character_id, source_object_id=item.object_id,
        location_id=item.location_id, source_owner_id=item.owner_character_id,
        access_kind=kind, grant_id=grant_id, origin_receipt=origin,
        volume_ml=portion, source_capacity_ml=capacity,
        duration_seconds=duration, thirst_relief=relief,
        started_at=world.simulation_time,
        due_at=world.simulation_time + timedelta(seconds=duration),
    )


def complete_drink(
    world: WorldState,
    actor: CharacterState,
    reservation: FiniteDrinkReservationV1,
    active_reservations: Sequence[FiniteDrinkReservationV1],
    trusted_grants: Sequence[TrustedDrinkGrantV1] = (),
) -> FiniteDrinkCompletionV1:
    """Settle *only on detached working copies* after passive [start,due).

    Core owns the CAS, at-most-once action ledger and atomic transaction.
    Caller must remove the reservation and commit world, bodies, event and
    receipt together. No effect on rejected or interrupted activity.
    """
    if not isinstance(reservation, FiniteDrinkReservationV1):
        raise FiniteDrinkDenied("invalid_drink_reservation")
    if reservation.world_id != world.world_id or reservation.actor_id != actor.character_id:
        raise FiniteDrinkDenied("drink_identity_mismatch")
    _validate_utc(world.simulation_time)
    if world.simulation_time != reservation.due_at:
        raise FiniteDrinkDenied("drink_not_due")
    matches = [r for r in active_reservations if r.action_id == reservation.action_id]
    if len(matches) != 1 or matches[0] != reservation:
        raise FiniteDrinkDenied("reservation_missing_or_changed")
    if actor.body.location_id != reservation.location_id:
        raise FiniteDrinkDenied("actor_moved_before_completion")
    item = _validate_local(world, actor, reservation.source_object_id)
    capacity, stock, portion, duration, relief, origin = _parameters(item)
    kind, grant = _legal_access(item, actor.character_id, world.world_id, trusted_grants)
    if (
        capacity != reservation.source_capacity_ml
        or portion != reservation.volume_ml
        or duration != reservation.duration_seconds
        or relief != reservation.thirst_relief
        or origin != reservation.origin_receipt
        or item.owner_character_id != reservation.source_owner_id
        or kind != reservation.access_kind
        or grant != reservation.grant_id
    ):
        raise FiniteDrinkDenied("drink_terms_or_rights_changed")
    if stock < reservation.volume_ml:
        raise FiniteDrinkDenied("reserved_water_missing")
    # Other reservations must remain physically backed after this debit.
    others = sum(
        r.volume_ml for r in active_reservations
        if r.action_id != reservation.action_id
        and r.world_id == world.world_id and r.source_object_id == item.object_id
    )
    if stock - reservation.volume_ml < others:
        raise FiniteDrinkDenied("other_water_reservations_unbacked")
    thirst_before = actor.body.thirst
    thirst_after = max(0.0, thirst_before - reservation.thirst_relief)
    item.properties["water_quantity_ml"] = stock - reservation.volume_ml
    actor.body.thirst = thirst_after
    return FiniteDrinkCompletionV1(
        action_id=reservation.action_id, source_object_id=item.object_id,
        origin_receipt=origin, grant_id=grant, access_kind=kind,
        volume_ml=reservation.volume_ml,
        stock_before_ml=stock, stock_after_ml=stock - reservation.volume_ml,
        thirst_before=thirst_before, thirst_after=thirst_after,
        thirst_relief=reservation.thirst_relief,
        started_at=reservation.started_at, completed_at=world.simulation_time,
    )


def cancel_drink(
    reservation: FiniteDrinkReservationV1,
    active_reservations: Sequence[FiniteDrinkReservationV1],
) -> dict:
    """Cancellation receipt data; Core deletes reservation, never stock/body."""
    if not isinstance(reservation, FiniteDrinkReservationV1):
        raise FiniteDrinkDenied("invalid_drink_reservation")
    matches = [r for r in active_reservations if r.action_id == reservation.action_id]
    if len(matches) != 1 or matches[0] != reservation:
        raise FiniteDrinkDenied("reservation_missing_or_changed")
    return {
        "contract_version": FINITE_DRINK_CONTRACT_V1,
        "action_id": reservation.action_id,
        "source_object_id": reservation.source_object_id,
        "released_ml": reservation.volume_ml,
        "thirst_relief": 0.0,
        "stock_debit_ml": 0,
    }

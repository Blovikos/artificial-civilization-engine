"""Opt-in Biology #210 body terms for completed, actually debited paid food.

Economist validates SQL/JSON ownership, purchase provenance and debits real
stock; Core reserves across activity time and commits in one SQLite writer.
This domain module never grants food, touches ledgers or advances world time.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from math import isfinite
from typing import Literal, Sequence

from pydantic import BaseModel, ConfigDict, Field
from app.domain.enterprise import EnterprisePurchase
from app.domain.inventory import ResourceStack
from app.domain.models import CharacterState, WorldState


OWNED_FOOD_EAT_CONTRACT_V1 = "biology.owned_food_eat.v1"


class OwnedFoodDenied(ValueError):
    def __init__(self, failure_code: str):
        super().__init__(failure_code)
        self.failure_code = failure_code


class OwnedFoodReservationV1(BaseModel):
    """Core-owned durable terms; not authorizable from resident/provider JSON."""
    model_config = ConfigDict(frozen=True, extra="forbid")
    contract_version: Literal["biology.owned_food_eat.v1"] = OWNED_FOOD_EAT_CONTRACT_V1
    action_id: str = Field(min_length=1)
    world_id: str = Field(min_length=1)
    actor_id: str = Field(min_length=1)
    location_id: str = Field(min_length=1)
    stack_id: str = Field(min_length=1)
    purchase_id: str = Field(min_length=1)
    purchase_transaction_id: str = Field(min_length=1)
    resource_type: Literal["flour"] = "flour"
    unit: Literal["units"] = "units"
    portion_units: Literal[1] = 1
    quantity_at_start_units: int = Field(ge=1)
    hunger_relief: float = Field(gt=0, le=1, allow_inf_nan=False)
    duration_seconds: int = Field(ge=1, le=86400)
    started_at: datetime
    due_at: datetime


class TrustedOwnedFoodDebitV1(BaseModel):
    """Economist-only receipt of a REAL debit inside Core BEGIN IMMEDIATE.

    Typing alone is NOT authenticity. Core must inject the trusted Economy
    writer, not parse this from a provider or an unverified message.
    """
    model_config = ConfigDict(frozen=True, extra="forbid")
    world_id: str = Field(min_length=1)
    action_id: str = Field(min_length=1)
    actor_id: str = Field(min_length=1)
    location_id: str = Field(min_length=1)
    stack_id: str = Field(min_length=1)
    purchase_id: str = Field(min_length=1)
    purchase_transaction_id: str = Field(min_length=1)
    debit_receipt_id: str = Field(min_length=1)
    resource_type: Literal["flour"] = "flour"
    unit: Literal["units"] = "units"
    consumed_units: Literal[1] = 1
    quantity_before_units: int = Field(ge=1)
    quantity_after_units: int = Field(ge=0)
    completed_at: datetime


class OwnedFoodCompletionV1(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    contract_version: Literal["biology.owned_food_eat.v1"] = OWNED_FOOD_EAT_CONTRACT_V1
    action_id: str
    actor_id: str
    stack_id: str
    purchase_id: str
    purchase_transaction_id: str
    debit_receipt_id: str
    quantity_before_units: int
    quantity_after_units: int
    consumed_units: Literal[1] = 1
    hunger_before: float
    hunger_after: float
    hunger_relief: float
    started_at: datetime
    completed_at: datetime


def _utc_second(value: datetime) -> bool:
    return isinstance(value, datetime) and value.utcoffset() == timedelta(0) and value.microsecond == 0


def _configuration(world: WorldState) -> tuple[int, float]:
    if world.properties.get("biology_owned_food_contract") != OWNED_FOOD_EAT_CONTRACT_V1:
        raise OwnedFoodDenied("owned_food_opt_in_required")
    duration = world.properties.get("paid_food_duration_seconds", 1800)
    if type(duration) is not int or not 1 <= duration <= 86400:
        raise OwnedFoodDenied("invalid_food_duration")
    relief = world.properties.get("paid_flour_hunger_relief", 0.55)
    if type(relief) not in (int, float) or not isfinite(relief) or not 0 < relief <= 1:
        raise OwnedFoodDenied("invalid_food_nutrition")
    return duration, float(relief)


def authorize_owned_food(
    world: WorldState, actor: CharacterState, action_id: str,
    owned_stack: ResourceStack, paid_purchase: EnterprisePurchase,
    active: Sequence[OwnedFoodReservationV1] = (),
) -> OwnedFoodReservationV1:
    """Pure preflight on trusted, SQL-reconciled Economy entities only."""
    duration, relief = _configuration(world)
    if (not isinstance(action_id, str) or not 0 < len(action_id) <= 200
            or actor.world_id != world.world_id
            or actor.body.location_id not in world.locations
            or not _utc_second(world.simulation_time)):
        raise OwnedFoodDenied("invalid_food_actor_or_time")
    if not isinstance(owned_stack, ResourceStack) or not isinstance(paid_purchase, EnterprisePurchase):
        raise OwnedFoodDenied("untrusted_food_records")
    if (owned_stack.world_id != world.world_id
            or paid_purchase.world_id != world.world_id
            or owned_stack.owner_character_id != actor.character_id
            or paid_purchase.buyer_character_id != actor.character_id
            or paid_purchase.buyer_organization_id is not None
            or owned_stack.location_id != actor.body.location_id
            or not owned_stack.is_carried
            or owned_stack.resource_type != "flour"
            or owned_stack.unit != "units"
            or paid_purchase.received_stack_id != owned_stack.stack_id
            or not paid_purchase.purchase_id or not paid_purchase.transaction_id):
        raise OwnedFoodDenied("food_not_owned_paid_local")
    if actor.body.hunger < 0.4:
        raise OwnedFoodDenied("food_not_hungry")
    if any(not isinstance(r, OwnedFoodReservationV1) for r in active):
        raise OwnedFoodDenied("invalid_food_reservation_ledger")
    if any(r.action_id == action_id for r in active):
        raise OwnedFoodDenied("duplicate_food_action")
    if any(r.world_id == world.world_id and r.actor_id == actor.character_id for r in active):
        raise OwnedFoodDenied("actor_already_eating")
    reserved = sum(r.portion_units for r in active if
                   r.world_id == world.world_id and r.stack_id == owned_stack.stack_id)
    if owned_stack.quantity - reserved < 1:
        raise OwnedFoodDenied("food_depleted_or_reserved")
    return OwnedFoodReservationV1(
        action_id=action_id, world_id=world.world_id, actor_id=actor.character_id,
        location_id=actor.body.location_id, stack_id=owned_stack.stack_id,
        purchase_id=paid_purchase.purchase_id,
        purchase_transaction_id=paid_purchase.transaction_id,
        quantity_at_start_units=owned_stack.quantity, hunger_relief=relief,
        duration_seconds=duration, started_at=world.simulation_time,
        due_at=world.simulation_time + timedelta(seconds=duration),
    )


def complete_owned_food(
    world: WorldState, actor: CharacterState,
    reservation: OwnedFoodReservationV1, actual_debit: TrustedOwnedFoodDebitV1,
    active: Sequence[OwnedFoodReservationV1],
) -> OwnedFoodCompletionV1:
    """Apply body effect after trusted Economy debit, passive [start,due).

    Core guarantees one terminal effect per action, persistence, rollback and
    replay. Caller MUST use detached working copies in the same writer.
    """
    _configuration(world)
    if not isinstance(reservation, OwnedFoodReservationV1) or not isinstance(actual_debit, TrustedOwnedFoodDebitV1):
        raise OwnedFoodDenied("missing_trusted_food_debit")
    if (not _utc_second(world.simulation_time)
            or world.simulation_time != reservation.due_at
            or actual_debit.completed_at != reservation.due_at
            or reservation.due_at - reservation.started_at != timedelta(
                seconds=reservation.duration_seconds)):
        raise OwnedFoodDenied("food_not_completed")
    if (actor.world_id != world.world_id
            or actor.character_id != reservation.actor_id
            or actor.body.location_id != reservation.location_id):
        raise OwnedFoodDenied("food_actor_moved_or_changed")
    if (reservation.world_id != world.world_id
            or actual_debit.world_id != reservation.world_id
            or actual_debit.action_id != reservation.action_id
            or actual_debit.actor_id != reservation.actor_id
            or actual_debit.location_id != reservation.location_id
            or actual_debit.stack_id != reservation.stack_id
            or actual_debit.purchase_id != reservation.purchase_id
            or actual_debit.purchase_transaction_id != reservation.purchase_transaction_id
            or actual_debit.resource_type != reservation.resource_type
            or actual_debit.unit != reservation.unit
            or actual_debit.consumed_units != reservation.portion_units
            or actual_debit.quantity_before_units - actual_debit.quantity_after_units != 1):
        raise OwnedFoodDenied("food_debit_provenance_mismatch")
    if (sum(r.action_id == reservation.action_id and r == reservation for r in active) != 1
            or sum(r.action_id == reservation.action_id for r in active) != 1):
        raise OwnedFoodDenied("food_reservation_missing_or_changed")
    other_holds = sum(r.portion_units for r in active if
                      r.action_id != reservation.action_id
                      and r.world_id == world.world_id and r.stack_id == reservation.stack_id)
    if actual_debit.quantity_after_units < other_holds:
        raise OwnedFoodDenied("other_food_reservations_unbacked")
    if (actual_debit.quantity_before_units > reservation.quantity_at_start_units
            or not 0 <= actor.body.hunger <= 1):
        raise OwnedFoodDenied("invalid_food_body_or_stock")
    before = actor.body.hunger
    actor.body.hunger = max(0.0, before - reservation.hunger_relief)
    return OwnedFoodCompletionV1(
        action_id=reservation.action_id, actor_id=reservation.actor_id,
        stack_id=reservation.stack_id, purchase_id=reservation.purchase_id,
        purchase_transaction_id=reservation.purchase_transaction_id,
        debit_receipt_id=actual_debit.debit_receipt_id,
        quantity_before_units=actual_debit.quantity_before_units,
        quantity_after_units=actual_debit.quantity_after_units,
        hunger_before=before, hunger_after=actor.body.hunger,
        hunger_relief=reservation.hunger_relief,
        started_at=reservation.started_at, completed_at=world.simulation_time,
    )


def cancel_owned_food(
    reservation: OwnedFoodReservationV1,
    active: Sequence[OwnedFoodReservationV1],
) -> dict:
    if (not isinstance(reservation, OwnedFoodReservationV1)
            or sum(r.action_id == reservation.action_id and r == reservation for r in active) != 1
            or sum(r.action_id == reservation.action_id for r in active) != 1):
        raise OwnedFoodDenied("food_reservation_missing_or_changed")
    return {"contract_version": OWNED_FOOD_EAT_CONTRACT_V1,
            "action_id": reservation.action_id, "released_units": 1,
            "debited_units": 0, "hunger_relief": 0.0}

"""Economist #194: persisted, versioned authoritative production-starter provenance.

All APIs use the caller-owned SQLite connection; no second transaction, clock,
or historical reconstruction from the mutable world-event JSON.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from hashlib import sha256
import json
import sqlite3

from app.domain.models import EventType, WorldEvent
from app.domain.organization import OrganizationFacility, OrganizationProductionOrder


class ProductionStarterProvenanceError(ValueError):
    """A production order cannot prove its original authorized starter."""


@dataclass(frozen=True)
class ProductionStarterBindingV1:
    version: int
    order_id: str
    world_id: str
    organization_id: str
    facility_id: str
    starter_character_id: str
    started_at: str
    start_event_id: str
    idempotency_key: str
    event_json_sha256: str



class ProductionStarterRecoveryKind(str, Enum):
    """What the complete owner-side provenance check established."""

    VERIFIED = "verified"
    ACTOR_ONLY_EVENT_JSON_CORRUPTION = "actor_only_event_json_corruption"


@dataclass(frozen=True)
class ProductionStarterRecoveryV1:
    """Read-only classification; never itself authorizes a manager payment."""

    binding: ProductionStarterBindingV1
    kind: ProductionStarterRecoveryKind

    @property
    def starter_character_id(self) -> str:
        return self.binding.starter_character_id

    @property
    def manager_fee_provenance_verified(self) -> bool:
        return self.kind == ProductionStarterRecoveryKind.VERIFIED


def install_production_starter_schema(c: sqlite3.Connection) -> None:
    """Additive, empty-on-upgrade migration; legacy orders are NEVER backfilled."""
    c.execute("""CREATE TABLE IF NOT EXISTS organization_order_starters_v1(
        order_id TEXT PRIMARY KEY,
        version INTEGER NOT NULL CHECK(version=1),
        world_id TEXT NOT NULL,
        organization_id TEXT NOT NULL,
        facility_id TEXT NOT NULL,
        starter_character_id TEXT NOT NULL,
        started_at TEXT NOT NULL,
        start_event_id TEXT NOT NULL UNIQUE,
        idempotency_key TEXT NOT NULL,
        event_json_sha256 TEXT NOT NULL,
        UNIQUE(world_id,idempotency_key),
        CHECK(length(starter_character_id)>0),
        CHECK(length(event_json_sha256)=64)
    )""")


def insert_production_starter_in_transaction(
    c: sqlite3.Connection, *, order: OrganizationProductionOrder,
    starter_character_id: str, event: WorldEvent,
) -> ProductionStarterBindingV1:
    """Only call after accepted manager authorization, in the order/event writer."""
    if (not starter_character_id or event.event_type != EventType.ORGANIZATION_PRODUCTION_STARTED
        or event.world_id != order.world_id
        or event.actor_character_id != starter_character_id
        or event.occurred_at != order.started_at
        or event.payload.get("order_id") != order.order_id
        or event.payload.get("organization_id") != order.organization_id):
        raise ProductionStarterProvenanceError("Accepted starter/order/event differ")
    install_production_starter_schema(c)
    binding = ProductionStarterBindingV1(
        version=1, order_id=order.order_id, world_id=order.world_id,
        organization_id=order.organization_id, facility_id=order.facility_id,
        starter_character_id=starter_character_id,
        started_at=order.started_at.isoformat(), start_event_id=event.event_id,
        idempotency_key=order.idempotency_key,
        event_json_sha256=sha256(event.model_dump_json().encode("utf-8")).hexdigest())
    c.execute("""INSERT INTO organization_order_starters_v1
        (order_id,version,world_id,organization_id,facility_id,starter_character_id,
         started_at,start_event_id,idempotency_key,event_json_sha256)
        VALUES(?,?,?,?,?,?,?,?,?,?)""",
        (binding.order_id,binding.version,binding.world_id,binding.organization_id,
         binding.facility_id,binding.starter_character_id,binding.started_at,
         binding.start_event_id,binding.idempotency_key,binding.event_json_sha256))
    return binding


def load_production_starter_in_transaction(
    c: sqlite3.Connection, *, world_id: str, order_id: str,
) -> ProductionStarterBindingV1 | None:
    """Read independent SQL binding. Missing old table/row means unbound legacy."""
    if c.execute("""SELECT 1 FROM sqlite_master
        WHERE type='table' AND name='organization_order_starters_v1'""").fetchone() is None:
        return None
    r = c.execute("SELECT * FROM organization_order_starters_v1 WHERE order_id=?",
                  (order_id,)).fetchone()
    if r is None:
        return None
    try:
        b = ProductionStarterBindingV1(
            version=r["version"], order_id=r["order_id"], world_id=r["world_id"],
            organization_id=r["organization_id"], facility_id=r["facility_id"],
            starter_character_id=r["starter_character_id"], started_at=r["started_at"],
            start_event_id=r["start_event_id"], idempotency_key=r["idempotency_key"],
            event_json_sha256=r["event_json_sha256"])
        order_row = c.execute("SELECT * FROM organization_production_orders WHERE order_id=?",
                              (order_id,)).fetchone()
        if order_row is None:
            raise ProductionStarterProvenanceError("Starter points to missing order")
        order = OrganizationProductionOrder.model_validate_json(order_row["order_json"])
        if (b.version != 1 or b.world_id != world_id or not b.starter_character_id
            or b.order_id != order_id or b.order_id != order_row["order_id"]
            or b.world_id != order_row["world_id"] or b.world_id != order.world_id
            or b.organization_id != order_row["organization_id"]
            or b.organization_id != order.organization_id
            or b.facility_id != order_row["facility_id"]
            or b.facility_id != order.facility_id
            or b.idempotency_key != order_row["idempotency_key"]
            or b.idempotency_key != order.idempotency_key
            or order.status.value != order_row["status"]
            or b.started_at != order.started_at.isoformat()
            or len(b.event_json_sha256) != 64
            or len(b.start_event_id) == 0):
            raise ProductionStarterProvenanceError("Starter SQL/order JSON binding mismatch")
        facility_row = c.execute(
            "SELECT * FROM organization_facilities WHERE facility_id=?",
            (b.facility_id,)).fetchone()
        if facility_row is None:
            raise ProductionStarterProvenanceError("Starter facility missing")
        facility = OrganizationFacility.model_validate_json(facility_row["facility_json"])
        if (facility.facility_id != b.facility_id
            or facility.facility_id != facility_row["facility_id"]
            or facility.world_id != b.world_id
            or facility.world_id != facility_row["world_id"]
            or facility.organization_id != b.organization_id
            or facility.organization_id != facility_row["organization_id"]
            or facility.location_id != facility_row["location_id"]):
            raise ProductionStarterProvenanceError("Starter facility SQL/JSON mismatch")
        datetime.fromisoformat(b.started_at)
    except (ValueError, TypeError, KeyError) as exc:
        raise ProductionStarterProvenanceError("Invalid order-starter binding") from exc
    return b


def _verify_bound_start_event_in_transaction(
    c: sqlite3.Connection, b: ProductionStarterBindingV1, *,
    event_json_override: str | None = None,
) -> None:
    """The one complete owner predicate shared by strict and recovery reads.

    The override is an IN-MEMORY reconstruction of the original event JSON.
    The persisted event SQL and ALL other start-event uniqueness/order/facility
    predicates are still checked by this same function. No SQL is modified.
    """
    er = c.execute("SELECT * FROM world_events WHERE event_id=?",
                   (b.start_event_id,)).fetchone()
    if er is None:
        raise ProductionStarterProvenanceError("Original production start event missing")
    event_json = er["event_json"] if event_json_override is None else event_json_override
    if (er["event_id"] != b.start_event_id
        or er["world_id"] != b.world_id
        or er["occurred_at"] != b.started_at
        or er["event_type"] != EventType.ORGANIZATION_PRODUCTION_STARTED.value
        or sha256(event_json.encode("utf-8")).hexdigest() != b.event_json_sha256):
        raise ProductionStarterProvenanceError("Original production start event altered")
    try:
        e = WorldEvent.model_validate_json(event_json)
        facility_row = c.execute(
            "SELECT location_id FROM organization_facilities WHERE facility_id=?",
            (b.facility_id,)).fetchone()
        order_row = c.execute(
            "SELECT order_json FROM organization_production_orders WHERE order_id=?",
            (b.order_id,)).fetchone()
        order = OrganizationProductionOrder.model_validate_json(order_row["order_json"])
        if (e.event_id != b.start_event_id
            or e.world_id != b.world_id
            or e.event_type != EventType.ORGANIZATION_PRODUCTION_STARTED
            or e.occurred_at.isoformat() != b.started_at
            or e.actor_character_id != b.starter_character_id
            or facility_row is None or e.location_id != facility_row["location_id"]
            or e.payload.get("order_id") != b.order_id
            or e.payload.get("organization_id") != b.organization_id
            or e.payload.get("recipe_id") != order.recipe.recipe_id
            or e.payload.get("required_labor_seconds") != order.required_labor_seconds):
            raise ProductionStarterProvenanceError("Production event JSON/SQL/order mismatch")
        # A second production-start claim for the same order also invalidates
        # provenance; selecting the first/last matching mutable JSON is unsafe.
        for row in c.execute("""SELECT event_id,event_json FROM world_events
                WHERE world_id=? AND event_type=? AND event_id<>?""",
                (b.world_id, EventType.ORGANIZATION_PRODUCTION_STARTED.value,
                 b.start_event_id)):
            try:
                duplicate = json.loads(row["event_json"])
            except (ValueError, TypeError):
                continue
            if duplicate.get("payload", {}).get("order_id") == b.order_id:
                raise ProductionStarterProvenanceError("Duplicate production start event")
    except (ValueError, TypeError, KeyError) as exc:
        raise ProductionStarterProvenanceError("Unverified production-start event") from exc

def verify_production_starter_in_transaction(
    c: sqlite3.Connection, *, world_id: str, order_id: str,
) -> ProductionStarterBindingV1:
    """Strict persisted SQL/JSON verification; actor tampering ALWAYS raises.

    This API is intentionally unchanged in behavior. It never recovers a
    modified start event and never grants management entitlement.
    """
    b = load_production_starter_in_transaction(
        c, world_id=world_id, order_id=order_id)
    if b is None:
        raise ProductionStarterProvenanceError("Unbound historical production order")
    _verify_bound_start_event_in_transaction(c, b)
    return b


def classify_production_starter_in_transaction(
    c: sqlite3.Connection, *, world_id: str, order_id: str,
) -> ProductionStarterRecoveryV1:
    """Classify an exact event-JSON actor-only corruption using ALL owner guards.

    A verified event is fee-eligible only subject to the independent fee writer.
    An actor-only event returns the ORIGINAL SQL-bound starter for an explicit
    unpaid management receipt while genuine worker/physical effects may commit.
    Any additional corruption, duplicate start, stale SQL or broken replay
    identity raises ProductionStarterProvenanceError. Read-only, no new BEGIN.
    """
    try:
        verified = verify_production_starter_in_transaction(
            c, world_id=world_id, order_id=order_id)
    except ProductionStarterProvenanceError as strict_error:
        # An event actor can be recovered only when every other owner invariant
        # passes. Reuse the ENTIRE strict owner event predicate against the
        # reconstructed original JSON, not Core's partial duplicate-blind test.
        b = load_production_starter_in_transaction(
            c, world_id=world_id, order_id=order_id)
        if b is None:
            raise strict_error
        try:
            row = c.execute(
                "SELECT event_json FROM world_events WHERE event_id=?",
                (b.start_event_id,)).fetchone()
            if row is None:
                raise ProductionStarterProvenanceError("Missing original event")
            changed_json = row["event_json"]
            changed = WorldEvent.model_validate_json(changed_json)
            if (not changed.actor_character_id
                or changed.actor_character_id == b.starter_character_id
                or changed_json != changed.model_dump_json()):
                raise ProductionStarterProvenanceError(
                    "Start event is not an exact actor-only JSON mutation")
            original = changed.model_copy(
                update={"actor_character_id": b.starter_character_id})
            original_json = original.model_dump_json()
            if sha256(original_json.encode("utf-8")).hexdigest() != b.event_json_sha256:
                raise ProductionStarterProvenanceError(
                    "Other start-event JSON fields or original digest changed")
            _verify_bound_start_event_in_transaction(
                c, b, event_json_override=original_json)
        except (ValueError, TypeError, KeyError) as exc:
            raise ProductionStarterProvenanceError(
                "Recovery refused: start provenance not exclusively actor-only") from exc
        return ProductionStarterRecoveryV1(
            binding=b, kind=ProductionStarterRecoveryKind.ACTOR_ONLY_EVENT_JSON_CORRUPTION)
    return ProductionStarterRecoveryV1(
        binding=verified, kind=ProductionStarterRecoveryKind.VERIFIED)

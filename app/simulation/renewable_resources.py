"""Finite, day-regenerating world deposits with authorized local extraction.

World-owned ecological flows are not cash, purchases, or free inventory profit.
This setup-driven source registry is separate from any actor/LLM decision API.
"""
from __future__ import annotations

from contextlib import nullcontext

from datetime import datetime
from pydantic import Field

from app.domain.models import ACEModel, CharacterState, EventType, WorldEvent, new_id
from app.domain.organization import OrganizationFacility, OrganizationResourceStack, OrganizationStatus
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.organizations import OrganizationEngine


class RenewableResourceError(ValueError):
    """A world-resource operation violates a material or authority invariant."""


class RenewableSource(ACEModel):
    source_id: str = Field(default_factory=new_id)
    world_id: str
    location_id: str
    resource_type: str = Field(min_length=1,max_length=100)
    unit: str = Field(min_length=1,max_length=32)
    capacity: int = Field(ge=1)
    available_quantity: int = Field(ge=0)
    # Persist setup provenance independently. Historical records without it
    # are unverified, never silently assigned an inferred opening balance.
    opening_quantity: int | None = Field(default=None,ge=0)
    regeneration_per_day: int = Field(ge=0)
    last_advanced_day: int = -1


class RenewableHarvest(ACEModel):
    harvest_id: str = Field(default_factory=new_id)
    source_id: str
    world_id: str
    organization_id: str
    facility_id: str
    day: int = Field(ge=0)
    quantity: int = Field(gt=0)
    resulting_stack_id: str
    occurred_at: datetime


class RenewableResourceEngine:
    def __init__(self, store: SQLiteStore):
        self.store=store
        with store._connect() as c:
            c.execute("""CREATE TABLE IF NOT EXISTS renewable_sources(
                source_id TEXT PRIMARY KEY,world_id TEXT NOT NULL,
                location_id TEXT NOT NULL,source_json TEXT NOT NULL)""")
            c.execute("""CREATE TABLE IF NOT EXISTS renewable_regeneration(
                source_id TEXT NOT NULL,day INTEGER NOT NULL,
                generated_quantity INTEGER NOT NULL CHECK(generated_quantity>=0),
                PRIMARY KEY(source_id,day))""")
            c.execute("""CREATE TABLE IF NOT EXISTS renewable_harvests(
                harvest_id TEXT PRIMARY KEY,source_id TEXT NOT NULL,
                organization_id TEXT NOT NULL,day INTEGER NOT NULL,
                harvest_json TEXT NOT NULL,
                UNIQUE(source_id,organization_id,day))""")

    @staticmethod
    def _source(c, source_id):
        row=c.execute("SELECT source_json FROM renewable_sources WHERE source_id=?",
                      (source_id,)).fetchone()
        if row is None:
            raise RenewableResourceError("Natural resource source does not exist.")
        return RenewableSource.model_validate_json(row["source_json"])

    def create_source(self, world_id, location_id, resource_type, unit,
                      capacity, initial_quantity, regeneration_per_day):
        """Trusted scenario configuration only; never exposed to an actor provider."""
        if (type(capacity) is not int or capacity<1 or
                type(initial_quantity) is not int or not 0<=initial_quantity<=capacity or
                type(regeneration_per_day) is not int or regeneration_per_day<0):
            raise RenewableResourceError("Invalid finite ecological parameters.")
        with self.store._connect() as c:
            c.execute("BEGIN IMMEDIATE")
            world=c.execute("SELECT state_json FROM world_snapshots WHERE world_id=?",
                            (world_id,)).fetchone()
            if world is None:
                raise RenewableResourceError("Persisted world does not exist.")
            from app.domain.models import WorldState
            persisted=WorldState.model_validate_json(world["state_json"])
            if location_id not in persisted.locations:
                raise RenewableResourceError("Source must have a real world location.")
            source=RenewableSource(world_id=world_id,location_id=location_id,
                resource_type=resource_type,unit=unit,capacity=capacity,
                available_quantity=initial_quantity,opening_quantity=initial_quantity,
                regeneration_per_day=regeneration_per_day)
            c.execute("INSERT INTO renewable_sources VALUES(?,?,?,?)",
                      (source.source_id,world_id,location_id,source.model_dump_json()))
            return source

    def get_source(self, source_id):
        with self.store._connect() as c:
            return self._source(c,source_id)

    def advance_day(self, source_id, day, occurred_at, *, _connection=None):
        """Exactly-once sequential ecological growth; never skip virtual days."""
        if type(day) is not int or day<0:
            raise RenewableResourceError("Day must be a nonnegative integer.")
        with (self.store._connect() if _connection is None
              else nullcontext(_connection)) as c:
            if _connection is None:
                c.execute("BEGIN IMMEDIATE")
            source=self._source(c,source_id)
            if day==source.last_advanced_day:
                return 0
            if day!=source.last_advanced_day+1:
                raise RenewableResourceError("Source regeneration requires sequential days.")
            # Initial day uses opening source stock, without an extra day of growth.
            gained=min(source.regeneration_per_day,
                source.capacity-source.available_quantity) if day>0 else 0
            changed=source.model_copy(update={
                "available_quantity":source.available_quantity+gained,
                "last_advanced_day":day})
            c.execute("UPDATE renewable_sources SET source_json=? WHERE source_id=?",
                      (changed.model_dump_json(),source_id))
            c.execute("INSERT INTO renewable_regeneration VALUES(?,?,?)",
                      (source_id,day,gained))
            self.store._insert_event(c,WorldEvent(world_id=source.world_id,
                event_type=EventType.NATURAL_RESOURCE_REGENERATED,
                occurred_at=occurred_at,location_id=source.location_id,
                payload={"source_id":source_id,"day":day,
                         "resource_type":source.resource_type,"quantity":gained}))
            return gained

    @staticmethod
    def _harvest_in_connection(c, source_id, organization_id, actor_id,
                               facility_id, day, quantity, occurred_at, *,
                               action_id=None, validate_worker=None):
        """Canonical finite transfer; caller owns the SQLite transaction.

        The same material and organization authority path is used by the
        historical instant API and Core's time-bearing domain settlement.
        Never commits, rolls back or advances a separate clock.
        """
        source = RenewableResourceEngine._source(c, source_id)
        # Biology #106 authoritative receipt-index audit, inside the Core lock.
        RenewableResourceEngine._verified_harvest_receipts(c, source)
        if c.execute("""SELECT 1 FROM renewable_harvests
            WHERE source_id=? AND organization_id=? AND day=?""",
            (source_id, organization_id, day)).fetchone():
            raise RenewableResourceError("Source organization already harvested this day.")
        org = OrganizationEngine._org(c, organization_id)
        if validate_worker is None:
            OrganizationEngine._manager(c, organization_id, actor_id)
        else:
            # Only an opted-in trusted timed worker adapter may supply this.
            # Legacy instant harvesting remains manager-only.
            validate_worker(c, source_id, organization_id, actor_id, facility_id)
        if org.world_id != source.world_id or org.status != OrganizationStatus.ACTIVE:
            raise RenewableResourceError("Harvesting organization is not active in source world.")
        facility_row = c.execute("""SELECT facility_json FROM organization_facilities
            WHERE facility_id=? AND organization_id=? AND active=1""",
            (facility_id, organization_id)).fetchone()
        if facility_row is None:
            raise RenewableResourceError("Active local facility required.")
        facility = OrganizationFacility.model_validate_json(facility_row["facility_json"])
        if facility.location_id != source.location_id:
            raise RenewableResourceError("Source and facility must be co-located.")
        actor_row = c.execute("""SELECT state_json FROM character_snapshots
            WHERE world_id=? AND character_id=?""",
            (source.world_id, actor_id)).fetchone()
        if actor_row is None or CharacterState.model_validate_json(
                actor_row["state_json"]).body.location_id != source.location_id:
            raise RenewableResourceError("Authorized manager must be physically at source.")
        if source.last_advanced_day != day:
            raise RenewableResourceError("Source must advance to this day first.")
        if quantity > source.available_quantity:
            raise RenewableResourceError("Insufficient regenerating natural stock.")

        from uuid import NAMESPACE_URL, uuid5
        stack_kwargs = (
            {"stack_id": str(uuid5(NAMESPACE_URL, f"ace:harvest:stack:{source.world_id}:{action_id}"))}
            if action_id is not None else {}
        )
        receipt_kwargs = (
            {"harvest_id": str(uuid5(NAMESPACE_URL, f"ace:harvest:receipt:{source.world_id}:{action_id}"))}
            if action_id is not None else {}
        )
        changed = source.model_copy(update={
            "available_quantity": source.available_quantity - quantity,
        })
        stack = OrganizationResourceStack(
            world_id=source.world_id, organization_id=org.organization_id,
            location_id=source.location_id, resource_type=source.resource_type,
            name=source.resource_type.title(), quantity=quantity, unit=source.unit,
            inventory_cost_minor=None, created_at=occurred_at, updated_at=occurred_at,
            **stack_kwargs,
        )
        receipt = RenewableHarvest(
            source_id=source_id, world_id=source.world_id,
            organization_id=organization_id, facility_id=facility_id, day=day,
            quantity=quantity, resulting_stack_id=stack.stack_id,
            occurred_at=occurred_at, **receipt_kwargs,
        )
        c.execute("UPDATE renewable_sources SET source_json=? WHERE source_id=?",
                  (changed.model_dump_json(), source_id))
        c.execute("INSERT INTO organization_resources VALUES(?,?,?,?,?,?,?)", (
            stack.stack_id, stack.world_id, stack.organization_id,
            stack.location_id, stack.resource_type, quantity, stack.model_dump_json(),
        ))
        c.execute("INSERT INTO renewable_harvests VALUES(?,?,?,?,?)", (
            receipt.harvest_id, source_id, organization_id, day,
            receipt.model_dump_json(),
        ))
        payload = {
            "source_id": source_id, "harvest_id": receipt.harvest_id,
            "organization_id": organization_id, "day": day, "quantity": quantity,
            "stack_id": stack.stack_id,
        }
        if action_id is not None:
            payload.update({
                "facility_id": facility_id, "resource_type": source.resource_type,
                "unit": source.unit,
            })
        event = WorldEvent(
            world_id=source.world_id,
            event_type=EventType.NATURAL_RESOURCE_HARVESTED,
            occurred_at=occurred_at, actor_character_id=actor_id,
            location_id=source.location_id, correlation_id=action_id,
            payload=payload,
        )
        SQLiteStore._insert_event(c, event)
        return receipt, event

    def harvest(self, source_id, organization_id, actor_id, facility_id,
                day, quantity, occurred_at):
        """Historical instantaneous local transfer (still no clock effects)."""
        if type(day) is not int or day < 0 or type(quantity) is not int or quantity <= 0:
            raise RenewableResourceError("Harvest needs a day and positive integer quantity.")
        with self.store._connect() as c:
            c.execute("BEGIN IMMEDIATE")
            source = self._source(c, source_id)
            self._verified_harvest_receipts(c, source)
            existing = c.execute("""SELECT harvest_json FROM renewable_harvests
                WHERE source_id=? AND organization_id=? AND day=?""",
                (source_id, organization_id, day)).fetchone()
            if existing:
                old = RenewableHarvest.model_validate_json(existing["harvest_json"])
                if (old.facility_id, old.quantity) != (facility_id, quantity):
                    raise RenewableResourceError("Harvest replay changed its parameters.")
                OrganizationEngine._manager(c, organization_id, actor_id)
                return old
            receipt, _ = self._harvest_in_connection(
                c, source_id, organization_id, actor_id, facility_id,
                day, quantity, occurred_at,
            )
            return receipt

    @staticmethod
    def _verified_regeneration_total(c, source):
        """Validate every persisted checkpoint, not merely its COUNT and SUM.

        Regeneration starts at day zero with no growth; later days must be
        contiguous, bounded by the source's recorded day, and individually
        limited to the configured finite daily flow. Reading ordered rows
        avoids allocating a range from a potentially corrupted day index.
        """
        if source.last_advanced_day < -1:
            raise RenewableResourceError("Source regeneration day is invalid.")
        total = 0
        count = 0
        rows = c.execute(
            """SELECT day, generated_quantity FROM renewable_regeneration
               WHERE source_id=? ORDER BY day""",
            (source.source_id,),
        )
        for expected_day, row in enumerate(rows):
            day, generated = row["day"], row["generated_quantity"]
            if type(day) is not int or day != expected_day or day > source.last_advanced_day:
                raise RenewableResourceError(
                    "Source regeneration checkpoints must be contiguous from day 0."
                )
            if (type(generated) is not int or generated < 0
                    or (day == 0 and generated != 0)
                    or (day > 0 and generated > source.regeneration_per_day)):
                raise RenewableResourceError("Source regeneration flow is invalid.")
            total += generated
            count += 1
        if count != source.last_advanced_day + 1:
            raise RenewableResourceError("Source regeneration checkpoints are incomplete.")
        return total

    @staticmethod
    def _verified_harvest_receipts(c, source):
        """Validate each receipt's indexed identity against its JSON provenance.

        SQL uniqueness alone is insufficient: a forged indexed day could
        reopen the same organization's claim while leaving material totals
        unchanged. This check is called from preflight, locked settlement,
        legacy extraction/replay and the independent ecological audit.
        Historical receipts retain their original schema and need no backfill.
        """
        receipts = []
        claims = set()
        # Inspect indexed rows plus receipts whose indexed source was moved to
        # another source by corruption. A source_id-filtered query would miss
        # those rows and could reopen the old firm's legacy claim.
        rows = c.execute(
            """SELECT harvest_id, source_id, organization_id, day, harvest_json
               FROM renewable_harvests ORDER BY source_id, day, organization_id, harvest_id"""
        )
        for row in rows:
            try:
                receipt = RenewableHarvest.model_validate_json(row["harvest_json"])
            except ValueError as exc:
                raise RenewableResourceError(
                    "Source harvest journal contains an invalid receipt."
                ) from exc
            if (row["source_id"] != source.source_id
                    and receipt.source_id != source.source_id):
                continue
            if (row["harvest_id"] != receipt.harvest_id
                    or row["source_id"] != receipt.source_id
                    or row["organization_id"] != receipt.organization_id
                    or type(row["day"]) is not int
                    or row["day"] != receipt.day
                    or receipt.source_id != source.source_id
                    or receipt.world_id != source.world_id
                    or receipt.day > source.last_advanced_day):
                raise RenewableResourceError(
                    "Source harvest journal indexed identity or day is inconsistent."
                )
            claim = (receipt.source_id, receipt.organization_id, receipt.day)
            if claim in claims:
                raise RenewableResourceError(
                    "Source harvest journal contains a duplicate daily claim."
                )
            claims.add(claim)
            receipts.append(receipt)
        return receipts

    def audit_source(self, source_id):
        """Validate physical pool conservation from immutable emission journals."""
        with self.store._connect() as c:
            source=self._source(c,source_id)
            try:
                regenerated=self._verified_regeneration_total(c, source)
                # Biology's audit API reports physical corruption as AssertionError.
                # Keep the receipt validator under the same exception boundary.
                receipts=self._verified_harvest_receipts(c, source)
            except RenewableResourceError as exc:
                raise AssertionError(str(exc)) from exc
            harvested=sum(r.quantity for r in receipts)
            # The opening source quantity must be independent of current stock
            # and journal totals; otherwise a missing debit could 'redefine'
            # its own inferred opening amount and pass conservation.
            opening=source.opening_quantity
            if opening is None:
                raise AssertionError("Renewable source lacks verified opening provenance.")
            if not 0<=opening<=source.capacity:
                raise AssertionError("Renewable source opening balance is impossible.")
            if opening+int(regenerated)-harvested!=source.available_quantity:
                raise AssertionError("Renewable source physical balance does not reconcile.")
            if source.available_quantity>source.capacity:
                raise AssertionError("Renewable source exceeded environmental capacity.")
            return {"source_id":source_id,"resource_type":source.resource_type,
                "unit":source.unit,"opening_quantity":opening,"regenerated_quantity":int(regenerated),
                "harvested_quantity":harvested,
                "closing_quantity":source.available_quantity,
                "capacity":source.capacity,"days_advanced":source.last_advanced_day+1}

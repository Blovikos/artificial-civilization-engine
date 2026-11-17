"""Opt-in Biology & Ecology authority for Core's time-bearing renewable harvest.

Pure preflight, shared SQLite in-connection material settlement, and opt-in
scenario physics. No resident controls duration, body effects, stock or wages.
"""
from __future__ import annotations

from datetime import datetime, timedelta

from pydantic import Field

from app.domain.models import (
    ACEModel, CharacterState, WorldState,
)
from app.domain.organization import OrganizationFacility, OrganizationStatus
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.needs import NeedsEngine
from app.simulation.organizations import OrganizationEngine, OrganizationError
from app.simulation.physical_adaptation import PhysicalAdaptationEngine
from app.simulation.renewable_resources import (
    RenewableHarvest, RenewableResourceEngine, RenewableResourceError,
)
from app.simulation.timed_harvest import (
    TimedHarvestAuthorization, TimedHarvestReceipt, TimedHarvestRequest,
)


class HarvestPhysicalPolicy(ACEModel):
    """Explicit, uncalibrated scenario assumptions; no production defaults.

    Each quantity unit needs `seconds_per_unit` of serial world time.
    Intensity reuses the existing occupational exertion model; thresholds are
    dimensionless within the current normalized 0..1 physiology abstraction.
    """

    seconds_per_unit: int = Field(gt=0, le=86400, strict=True)
    max_duration_seconds: int = Field(gt=0, le=86400, strict=True)
    labor_intensity: float = Field(gt=0, le=1, strict=True, allow_inf_nan=False)
    minimum_health: float = Field(ge=0, le=1, strict=True, allow_inf_nan=False)
    minimum_energy: float = Field(ge=0, le=1, strict=True, allow_inf_nan=False)
    maximum_hunger: float = Field(ge=0, le=1, strict=True, allow_inf_nan=False)
    maximum_thirst: float = Field(ge=0, le=1, strict=True, allow_inf_nan=False)
    maximum_acute_fatigue: float = Field(
        ge=0, le=1, strict=True, allow_inf_nan=False,
    )


class TimedRenewableHarvestAuthority:
    """Reviewable production adapter for Core's trusted authority protocol.

    The world snapshot opts in through:
      world.properties["timed_harvest_epoch_utc_v1"] = ISO-8601 UTC instant
      world.properties["timed_harvest_physics_v1"] = {
          "<resource_type>|<unit>": HarvestPhysicalPolicy.model_dump()
      }

    Calendar epoch and physics are authoritative scenario configuration. An
    old snapshot missing these properties stays valid but denies timed harvest.
    A day is exactly 86400 virtual seconds; cross-day harvests are rejected
    rather than assuming mid-action regeneration or inventing parallel time.
    """

    @staticmethod
    def _day(world: WorldState, at: datetime) -> int:
        anchor_text = world.properties.get("timed_harvest_epoch_utc_v1")
        if not isinstance(anchor_text, str):
            raise RenewableResourceError("Timed harvest requires a persisted UTC calendar anchor.")
        try:
            anchor = datetime.fromisoformat(anchor_text)
        except ValueError as exc:
            raise RenewableResourceError("Invalid timed harvest calendar anchor.") from exc
        if (anchor.tzinfo is None or anchor.utcoffset() != timedelta(0)
                or at.tzinfo is None or at < anchor):
            raise RenewableResourceError("Timed harvest calendar must be UTC and not in the future.")
        return (at - anchor).days

    @staticmethod
    def _policy(world: WorldState, resource_type: str, unit: str) -> HarvestPhysicalPolicy:
        policies = world.properties.get("timed_harvest_physics_v1")
        if not isinstance(policies, dict):
            raise RenewableResourceError("Timed harvest physics requires explicit scenario opt-in.")
        value = policies.get(f"{resource_type}|{unit}")
        if value is None:
            raise RenewableResourceError("Resource has no approved physical harvest parameters.")
        return HarvestPhysicalPolicy.model_validate(value)

    @staticmethod
    def _verify_material_balance(c, source) -> None:
        """Reject unverified/forged source pools, also inside Core's transaction."""
        opening = source.opening_quantity
        if opening is None or not 0 <= opening <= source.capacity:
            raise RenewableResourceError("Resource lacks verified opening provenance.")
        if not 0 <= source.available_quantity <= source.capacity:
            raise RenewableResourceError("Resource stock exceeds finite capacity.")
        checkpoints = c.execute(
            """SELECT COALESCE(SUM(generated_quantity),0) amount, COUNT(*) n
               FROM renewable_regeneration WHERE source_id=?""",
            (source.source_id,),
        ).fetchone()
        if checkpoints["n"] != source.last_advanced_day + 1:
            raise RenewableResourceError("Resource regeneration checkpoints are incomplete.")
        harvest_rows = c.execute(
            "SELECT harvest_json FROM renewable_harvests WHERE source_id=?",
            (source.source_id,),
        ).fetchall()
        harvested = 0
        for row in harvest_rows:
            old = RenewableHarvest.model_validate_json(row["harvest_json"])
            if (old.source_id != source.source_id or old.world_id != source.world_id
                    or old.quantity <= 0):
                raise RenewableResourceError("Resource harvest journal is inconsistent.")
            harvested += old.quantity
        if opening + checkpoints["amount"] - harvested != source.available_quantity:
            raise RenewableResourceError("Finite source stock does not reconcile to journals.")

    @staticmethod
    def _verify_body(actor: CharacterState, policy: HarvestPhysicalPolicy,
                     duration_seconds: int) -> None:
        body = actor.body
        if body.physical_condition is None:
            raise RenewableResourceError("Timed harvest needs an explicit physical-condition profile.")
        if body.health < policy.minimum_health:
            raise RenewableResourceError("Actor health is insufficient for extraction.")
        for label, current in (("energy", body.energy), ("hunger", body.hunger),
                               ("thirst", body.thirst)):
            bound = (policy.minimum_energy if label == "energy" else
                     policy.maximum_hunger if label == "hunger" else policy.maximum_thirst)
            if (label == "energy" and current < bound) or (label != "energy" and current > bound):
                raise RenewableResourceError(f"Actor {label} prevents harvest.")
        if body.physical_condition.acute_fatigue > policy.maximum_acute_fatigue:
            raise RenewableResourceError("Actor is too fatigued to harvest.")

        # Dry-run only: same deterministic rates and order as the authoritative
        # SimulationEngine. The real body is updated ONCE by Core after approval.
        future = body.model_copy(deep=True)
        needs = NeedsEngine()
        physical = PhysicalAdaptationEngine()
        needs.advance(future, duration_seconds)
        physical.advance(future, duration_seconds)
        energy_cost, _ = physical.record_labor(
            future, policy.labor_intensity, duration_seconds,
        )
        future.energy = max(0.0, future.energy - energy_cost)
        if (future.energy < policy.minimum_energy
                or future.hunger > policy.maximum_hunger
                or future.thirst > policy.maximum_thirst
                or future.physical_condition.acute_fatigue > policy.maximum_acute_fatigue):
            raise RenewableResourceError("Predicted post-harvest body exceeds physical limits.")

    def __init__(self, compensation=None):
        # Economist's optional trusted worker authority; default keeps the
        # historical Biology manager-only and *unpaid* route unchanged.
        self.compensation = compensation

    def _inspect(self, c, world: WorldState, actor: CharacterState,
                 request: TimedHarvestRequest) -> TimedHarvestAuthorization:
        source = RenewableResourceEngine._source(c, request.source_id)
        if source.world_id != world.world_id or actor.world_id != world.world_id:
            raise RenewableResourceError("Source and actor must belong to this world.")
        if (source.location_id != actor.body.location_id
                or source.location_id not in world.locations):
            raise RenewableResourceError("Actor must be at the actual local source.")
        org = OrganizationEngine._org(c, request.organization_id)
        try:
            OrganizationEngine._manager(c, request.organization_id, actor.character_id)
        except OrganizationError:
            # Employee rights are distinct from management office. The trusted
            # in-connection economic service requires manager offer, worker
            # acceptance, active employment, locality and company liquidity.
            if self.compensation is None:
                raise
            self.compensation.resolve(c, world, actor, request)
        if org.world_id != world.world_id or org.status != OrganizationStatus.ACTIVE:
            raise RenewableResourceError("Harvest organization is not active in this world.")
        facility_row = c.execute(
            """SELECT facility_json FROM organization_facilities
               WHERE facility_id=? AND organization_id=? AND active=1""",
            (request.facility_id, request.organization_id),
        ).fetchone()
        if facility_row is None:
            raise RenewableResourceError("Harvest requires an active organization facility.")
        facility = OrganizationFacility.model_validate_json(facility_row["facility_json"])
        if facility.location_id != source.location_id:
            raise RenewableResourceError("Facility and source must be co-located.")
        actor_row = c.execute(
            """SELECT state_json FROM character_snapshots
               WHERE world_id=? AND character_id=?""",
            (world.world_id, actor.character_id),
        ).fetchone()
        if actor_row is None or CharacterState.model_validate_json(
                actor_row["state_json"]).body.location_id != source.location_id:
            raise RenewableResourceError("Persisted actor is not physically at source.")
        day = self._day(world, world.simulation_time)
        if request.local_day != day or source.last_advanced_day != day:
            raise RenewableResourceError("Request day must match the virtual day and checkpoint.")
        self._verify_material_balance(c, source)
        if c.execute(
            """SELECT 1 FROM renewable_harvests
               WHERE source_id=? AND organization_id=? AND day=?""",
            (source.source_id, org.organization_id, day),
        ).fetchone():
            raise RenewableResourceError("Organization already extracted this source today.")
        if request.quantity > source.available_quantity:
            raise RenewableResourceError("Insufficient finite source stock.")

        policy = self._policy(world, source.resource_type, source.unit)
        duration = policy.seconds_per_unit * request.quantity
        if duration > policy.max_duration_seconds or duration > 86400:
            raise RenewableResourceError("Extraction exceeds the configured physical duration limit.")
        completed_at = world.simulation_time + timedelta(seconds=duration)
        if self._day(world, completed_at) != day:
            raise RenewableResourceError("Harvest crossing a regeneration day is unsupported.")
        self._verify_body(actor, policy, duration)
        return TimedHarvestAuthorization(
            duration_seconds=duration, labor_intensity=policy.labor_intensity,
        )

    def authorize(self, world: WorldState, actor: CharacterState,
                  request: TimedHarvestRequest,
                  store: SQLiteStore) -> TimedHarvestAuthorization:
        with store._connect() as connection:
            return self._inspect(connection, world, actor, request)

    def settle(self, connection, world: WorldState, actor: CharacterState,
               request: TimedHarvestRequest,
               authorization: TimedHarvestAuthorization,
               completed_at: datetime, action_id: str) -> TimedHarvestReceipt:
        # Core owns BEGIN IMMEDIATE, writer isolation, snapshots, replay and
        # commit/rollback. Re-run ALL material/body/rights checks in that TX.
        terms = self._inspect(connection, world, actor, request)
        if (terms != authorization
                or completed_at != world.simulation_time + timedelta(
                    seconds=terms.duration_seconds)):
            raise RenewableResourceError("Harvest authorization or completion time changed.")
        worker_agreement = None
        try:
            OrganizationEngine._manager(connection, request.organization_id,
                                        actor.character_id)
        except OrganizationError:
            if self.compensation is None:
                raise
            worker_agreement = self.compensation.resolve(
                connection, world, actor, request,
            )

        def validate_worker(c, source_id, organization_id, actor_id, facility_id):
            if (source_id, organization_id, actor_id, facility_id) != (
                    request.source_id, request.organization_id,
                    actor.character_id, request.facility_id):
                raise RenewableResourceError("Harvest worker authority mismatches source or owner.")
            self.compensation.resolve(c, world, actor, request)

        material, event = RenewableResourceEngine._harvest_in_connection(
            connection, request.source_id, request.organization_id,
            actor.character_id, request.facility_id, request.local_day,
            request.quantity, completed_at, action_id=action_id,
            validate_worker=validate_worker if worker_agreement is not None else None,
        )
        if worker_agreement is not None:
            # After genuine material and event receipts, before Core commits
            # snapshots/action result. Any payroll failure aborts ALL writes.
            self.compensation.settle(
                connection, world, actor, request, worker_agreement,
                material, event, action_id, completed_at,
            )
        return TimedHarvestReceipt(
            action_id=action_id, harvest_id=material.harvest_id,
            world_id=world.world_id, actor_id=actor.character_id,
            source_id=material.source_id, organization_id=material.organization_id,
            facility_id=material.facility_id, local_day=material.day,
            quantity=material.quantity,
            resulting_stack_id=material.resulting_stack_id,
            harvest_event_id=event.event_id,
        )

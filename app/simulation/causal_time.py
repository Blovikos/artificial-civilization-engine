"""Opt-in, Core-authoritative ordinary world intervals for Research v3.

No resident proposal, observer receipt, or provider may advance this clock.
Only a trusted WorldSimulationScheduler dispatch can supply the transactional
domain clock adapter. Incomplete adapters fail closed.
"""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import sqlite3
from typing import Protocol

from app.domain.models import CharacterState, EventType, WorldEvent, WorldState
from app.simulation.engine import SimulationEngine

V3_START_UTC = datetime(2035, 1, 1, tzinfo=timezone.utc)
V3_END_UTC = datetime(2035, 1, 31, tzinfo=timezone.utc)
V3_MAX_INTERVAL_SECONDS = 3600
V3_RESIDENTS = frozenset(f"resident-{i:03d}" for i in range(12))
V3_OPT_IN_PROPERTY = "research_v3_core_idle_v1"
V3_ECONOMIC_TIME_PROPERTY = "v3_transactional_domain_time_v1"


class WorldIntervalBlocked(ValueError):
    """A strict v3 transition cannot be proved or committed."""


@dataclass(frozen=True)
class _CoreEconomicSettlementClaim:
    """Process-local authority for one in-flight Core SQLite writer.

    The claim is not a persisted clock or an externally supplied receipt.
    It exists only while Core is executing its own validated time transition.
    """
    connection: sqlite3.Connection
    world_id: str
    end_utc: datetime
    seconds: int
    production_key: str


_CORE_SETTLEMENT: ContextVar[_CoreEconomicSettlementClaim | None] = ContextVar(
    "ace_core_economic_settlement", default=None,
)


@contextmanager
def _trusted_economic_settlement(
    connection: sqlite3.Connection, world_id: str,
    end_utc: datetime, seconds: int, interval_id: str,
):
    """Core-only scope; a passed SQLite connection is not sufficient authority."""
    if not connection.in_transaction:
        raise WorldIntervalBlocked("Economic settlement requires Core SQLite writer.")
    claim = _CoreEconomicSettlementClaim(
        connection, world_id, end_utc, seconds, f"world-interval:{interval_id}",
    )
    token = _CORE_SETTLEMENT.set(claim)
    try:
        yield
    finally:
        _CORE_SETTLEMENT.reset(token)


def _is_trusted_production_interval(
    connection: sqlite3.Connection, world_id: str, end_utc: datetime,
    seconds: int, idempotency_key: str,
) -> bool:
    claim = _CORE_SETTLEMENT.get()
    return bool(
        claim is not None and connection.in_transaction
        and claim.connection is connection and claim.world_id == world_id
        and claim.end_utc == end_utc and claim.seconds == seconds
        and claim.production_key == idempotency_key
    )


class TransactionalWorldTimeHooks(Protocol):
    """Owner-supplied deterministic queue and SAME-transaction domain settlement.

    The adapter MUST cover every relevant pending time-coupled process in the
    opted-in world, including production progress. It must not open another
    connection or commit. Domain owners approve its concrete implementation.
    """

    contract_version: str

    def require_quiet(self, connection: sqlite3.Connection, world: WorldState) -> None:
        """Fail if any eligible action or due event must be dispatched first."""

    def next_due_at(self, connection: sqlite3.Connection, world: WorldState) -> datetime | None:
        """Earliest pending authoritative event across all participating domains."""

    def settle_elapsed(
        self, connection: sqlite3.Connection, world: WorldState,
        end_utc: datetime, seconds: int, interval_id: str,
    ) -> tuple[str, ...]:
        """Record non-action time-dependent effects and durable receipt IDs."""


@dataclass(frozen=True)
class CoreWorldIntervalRequestV1:
    world_id: str
    interval_id: str
    start_utc: datetime
    expected_tick: int
    reason_code: str = "quiet_no_eligible_action"
    max_seconds: int = V3_MAX_INTERVAL_SECONDS
    version: int = 1

    def fingerprint(self, domain_version: str) -> str:
        payload = {**asdict(self), "start_utc": self.start_utc.isoformat(),
                   "domain_contract_version": domain_version}
        return sha256(json.dumps(payload, sort_keys=True,
                                 separators=(",", ":")).encode()).hexdigest()


@dataclass(frozen=True)
class CoreWorldIntervalReceiptV1:
    world_id: str
    interval_id: str
    request_fingerprint: str
    start_utc: str
    end_utc: str
    duration_seconds: int
    old_tick: int
    new_tick: int
    before_body_sha256: str
    after_body_sha256: str
    event_ids: tuple[str, ...]
    domain_receipt_ids: tuple[str, ...]
    version: int = 1

    def to_json(self) -> str:
        return json.dumps(asdict(self), sort_keys=True, separators=(",", ":"))

    @classmethod
    def from_json(cls, encoded: str) -> CoreWorldIntervalReceiptV1:
        data = json.loads(encoded)
        data["event_ids"] = tuple(data["event_ids"])
        data["domain_receipt_ids"] = tuple(data["domain_receipt_ids"])
        return cls(**data)


@dataclass(frozen=True)
class CoreWorldDueDrainReceiptV1:
    """Zero elapsed seconds, no population mutation or invented action."""
    world_id: str
    head_utc: str
    tick: int
    domain_receipt_ids: tuple[str, ...]
    version: int = 1

    def to_json(self) -> str:
        return json.dumps(asdict(self), sort_keys=True, separators=(",", ":"))

    @classmethod
    def from_json(cls, encoded: str) -> CoreWorldDueDrainReceiptV1:
        data = json.loads(encoded)
        data["domain_receipt_ids"] = tuple(data["domain_receipt_ids"])
        return cls(**data)


def _body_hash(people: list[CharacterState]) -> str:
    bodies = [(person.character_id, person.body.model_dump(mode="json"))
              for person in sorted(people, key=lambda person: person.character_id)]
    return sha256(json.dumps(bodies, sort_keys=True,
                             separators=(",", ":")).encode()).hexdigest()


def _utc_second(instant: datetime) -> bool:
    return (isinstance(instant, datetime)
            and instant.tzinfo is not None
            and instant.utcoffset() == timedelta(0)
            and instant.microsecond == 0)


class CoreWorldIntervalEngine:
    """Transaction coordinator, deliberately NOT a second scheduler."""

    def __init__(self, engine: SimulationEngine, domain_time: TransactionalWorldTimeHooks):
        if (not isinstance(getattr(domain_time, "contract_version", None), str)
                or not domain_time.contract_version.strip()):
            raise WorldIntervalBlocked("Missing domain clock adapter version.")
        for method in ("require_quiet", "next_due_at", "settle_elapsed"):
            if not callable(getattr(domain_time, method, None)):
                raise WorldIntervalBlocked(f"Missing mandatory domain clock hook: {method}")
        self.engine = engine
        self.domain_time = domain_time

    def drain_due_at_head(
        self, world: WorldState, characters: list[CharacterState],
    ) -> CoreWorldDueDrainReceiptV1 | None:
        """Recover an already-due event, including after restart, without time.

        Domain SQL and the receipt share one BEGIN IMMEDIATE. No quiet
        attestation is needed: delivery is an obligation, not a resident choice.
        A past-due event is not backdated onto an illegally advanced clock.
        """
        if "core_resident_activity_lifecycle_v1" in world.properties:
            raise WorldIntervalBlocked("B lifecycle cannot use legacy due drain.")
        if (len(characters) != 12
                or {p.character_id for p in characters} != V3_RESIDENTS
                or any(p.world_id != world.world_id for p in characters)):
            raise WorldIntervalBlocked("Due drain requires all 12 unique residents.")
        store = self.engine.store
        with store._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            from app.simulation.v3_day_evidence import assert_rc3_enrollment
            assert_rc3_enrollment(connection, world.world_id)
            saved = connection.execute(
                "SELECT state_json FROM world_snapshots WHERE world_id=?",
                (world.world_id,),
            ).fetchone()
            if saved is None or saved["state_json"] != world.model_dump_json():
                raise WorldIntervalBlocked("Stale world at due drain.")
            original = WorldState.model_validate_json(saved["state_json"])
            if (original.properties.get(V3_OPT_IN_PROPERTY) is not True
                    or original.properties.get(V3_ECONOMIC_TIME_PROPERTY)
                       != self.domain_time.contract_version
                    or original.tick_duration_seconds != 60
                    or not _utc_second(original.simulation_time)
                    or not V3_START_UTC <= original.simulation_time < V3_END_UTC):
                raise WorldIntervalBlocked("Due drain requires opted-in v3 economic time.")
            rows = connection.execute(
                "SELECT character_id,state_json FROM character_snapshots WHERE world_id=?",
                (world.world_id,),
            ).fetchall()
            expected = {p.character_id: p.model_dump_json() for p in characters}
            if {r["character_id"]: r["state_json"] for r in rows} != expected:
                raise WorldIntervalBlocked("Stale or incomplete population at due drain.")
            due = self.domain_time.next_due_at(connection, original)
            cached = connection.execute(
                "SELECT receipt_json FROM core_world_due_drains_v1 WHERE world_id=? AND head_utc=?",
                (world.world_id, original.simulation_time.isoformat()),
            ).fetchone()
            if due is None:
                return (CoreWorldDueDrainReceiptV1.from_json(cached["receipt_json"])
                        if cached is not None else None)
            if not _utc_second(due) or due < original.simulation_time:
                raise WorldIntervalBlocked("Overdue past-head economic event cannot be backdated.")
            if due > original.simulation_time:
                return (CoreWorldDueDrainReceiptV1.from_json(cached["receipt_json"])
                        if cached is not None else None)
            if cached is not None:
                raise WorldIntervalBlocked("New due event at already-drained head.")
            with _trusted_economic_settlement(
                connection, original.world_id, original.simulation_time, 0,
                f"head:{original.simulation_time.isoformat()}",
            ):
                receipts = self.domain_time.settle_elapsed(
                    connection, original, original.simulation_time, 0,
                    f"head:{original.simulation_time.isoformat()}",
                )
            if (not isinstance(receipts, tuple)
                    or any(not isinstance(x, str) or not x for x in receipts)):
                raise WorldIntervalBlocked("Invalid domain head-drain receipts.")
            remaining = self.domain_time.next_due_at(connection, original)
            if remaining is not None and remaining <= original.simulation_time:
                raise WorldIntervalBlocked("Head drain left an unprocessed due event.")
            receipt = CoreWorldDueDrainReceiptV1(
                world_id=world.world_id,
                head_utc=original.simulation_time.isoformat(),
                tick=original.simulation_tick,
                domain_receipt_ids=receipts,
            )
            connection.execute(
                "INSERT INTO core_world_due_drains_v1(world_id,head_utc,receipt_json) VALUES(?,?,?)",
                (world.world_id, receipt.head_utc, receipt.to_json()),
            )
        return receipt

    def commit(self, request: CoreWorldIntervalRequestV1, world: WorldState,
               characters: list[CharacterState]) -> CoreWorldIntervalReceiptV1:
        """Settle clock, 12 bodies, event, domain effects and receipt in ONE writer.

        Exact ID replay returns the durable original receipt without reapplying
        metabolism, time, or economic effects. The old request remains required.
        """
        if "core_resident_activity_lifecycle_v1" in world.properties:
            raise WorldIntervalBlocked("B lifecycle cannot use legacy quiet intervals.")
        if (request.version != 1 or request.reason_code != "quiet_no_eligible_action"
                or not request.world_id or not request.interval_id
                or len(request.interval_id) > 200 or
                type(request.expected_tick) is not int or request.expected_tick < 0
                or type(request.max_seconds) is not int
                or not 1 <= request.max_seconds <= V3_MAX_INTERVAL_SECONDS
                or not _utc_second(request.start_utc)):
            raise WorldIntervalBlocked("Invalid versioned Core quiet-interval request.")
        if world.world_id != request.world_id or (
            world.simulation_time != request.start_utc and
            world.simulation_tick == request.expected_tick
        ):
            raise WorldIntervalBlocked("Request world or initial clock mismatch.")
        if (len(characters) != 12
                or {p.character_id for p in characters} != V3_RESIDENTS
                or any(p.world_id != request.world_id for p in characters)):
            raise WorldIntervalBlocked("Requires the complete, unique 12-resident v3 population.")
        request_fingerprint = request.fingerprint(self.domain_time.contract_version)
        store = self.engine.store
        publish = None

        with store._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            from app.simulation.v3_day_evidence import assert_rc3_enrollment
            assert_rc3_enrollment(connection, request.world_id)
            replay = connection.execute(
                """SELECT request_fingerprint, receipt_json FROM core_world_intervals_v1
                   WHERE world_id=? AND interval_id=?""",
                (request.world_id, request.interval_id),
            ).fetchone()
            if replay is not None:
                if replay["request_fingerprint"] != request_fingerprint:
                    raise WorldIntervalBlocked("Reused interval ID has a different request or domain contract.")
                return CoreWorldIntervalReceiptV1.from_json(replay["receipt_json"])

            saved = connection.execute(
                "SELECT state_json FROM world_snapshots WHERE world_id=?",
                (request.world_id,),
            ).fetchone()
            if saved is None or saved["state_json"] != world.model_dump_json():
                raise WorldIntervalBlocked("Stale or absent authoritative world snapshot.")
            original = WorldState.model_validate_json(saved["state_json"])
            if (original.properties.get(V3_OPT_IN_PROPERTY) is not True
                    or original.tick_duration_seconds != 60
                    or original.simulation_tick != request.expected_tick
                    or original.simulation_time != request.start_utc
                    or not _utc_second(original.simulation_time)
                    or not V3_START_UTC <= original.simulation_time < V3_END_UTC):
                raise WorldIntervalBlocked("Not an opted-in v3 clock with valid epoch/tick.")
            rows = connection.execute(
                """SELECT character_id,state_json FROM character_snapshots
                   WHERE world_id=?""", (request.world_id,),
            ).fetchall()
            preconditions = {p.character_id: p.model_dump_json() for p in characters}
            if ({r["character_id"]: r["state_json"] for r in rows} != preconditions):
                raise WorldIntervalBlocked("Stale, incomplete or foreign persisted population.")

            # All checks and domain time ordering run under the same write lock.
            self.domain_time.require_quiet(connection, original)
            due = self.domain_time.next_due_at(connection, original)
            if due is not None and (
                not _utc_second(due) or due <= request.start_utc
            ):
                raise WorldIntervalBlocked("Dispatch the nearest already-due event first.")
            midnight = datetime.combine(
                (request.start_utc + timedelta(days=1)).date(),
                datetime.min.time(), tzinfo=timezone.utc,
            )
            end = min(
                request.start_utc + timedelta(seconds=request.max_seconds),
                midnight, V3_END_UTC,
                *( [due] if due is not None else [] ),
            )
            seconds = int((end - request.start_utc).total_seconds())
            if seconds <= 0 or seconds > V3_MAX_INTERVAL_SECONDS:
                raise WorldIntervalBlocked("No lawful positive ordinary interval remains.")

            next_world = original.model_copy(deep=True)
            next_world.simulation_time = end
            next_world.simulation_tick += 1
            updated = [p.model_copy(deep=True) for p in sorted(
                characters, key=lambda person: person.character_id
            )]
            events = []
            before_hash = _body_hash(updated)
            for person in updated:
                before_age = person.body.age_days
                changed_stage = self.engine.biological_engine.advance(
                    person.body, seconds, original.properties.get("life_stage_thresholds_days"),
                )
                if changed_stage is not None:
                    events.append(WorldEvent(
                        world_id=request.world_id, event_type=EventType.LIFE_STAGE_CHANGED,
                        actor_character_id=person.character_id, occurred_at=end,
                        location_id=person.body.location_id, correlation_id=request.interval_id,
                        payload={"previous_stage": changed_stage[0],
                                 "new_stage": changed_stage[1],
                                 "age_days": person.body.age_days, "elapsed_seconds": seconds},
                    ))
                changed_adaptation = self.engine.physical_adaptation_engine.advance(
                    person.body, seconds
                )
                if changed_adaptation is not None:
                    events.append(WorldEvent(
                        world_id=request.world_id,
                        event_type=EventType.PHYSICAL_ADAPTATION_UPDATED,
                        actor_character_id=person.character_id, occurred_at=end,
                        location_id=person.body.location_id, correlation_id=request.interval_id,
                        payload=changed_adaptation,
                    ))
                changed_development = self.engine.physical_development_engine.advance(
                    person.body, before_age
                )
                if changed_development is not None:
                    events.append(WorldEvent(
                        world_id=request.world_id,
                        event_type=EventType.PHYSICAL_DEVELOPMENT_UPDATED,
                        actor_character_id=person.character_id, occurred_at=end,
                        location_id=person.body.location_id, correlation_id=request.interval_id,
                        payload=changed_development,
                    ))
            after_hash = _body_hash(updated)
            # A mandatory transactional hook is part of commit, never after it.
            # Zero effects are a valid explicit result; absent settlement is not.
            # Writer-visible end clock precedes domain due settlement, but any
            # failure rolls the world snapshot back in this same transaction.
            store._upsert_world(connection, next_world)
            with _trusted_economic_settlement(
                connection, original.world_id, end, seconds, request.interval_id,
            ):
                domain_receipts = self.domain_time.settle_elapsed(
                    connection, original, end, seconds, request.interval_id,
                )
            if (not isinstance(domain_receipts, tuple)
                    or any(not isinstance(x, str) or not x for x in domain_receipts)):
                raise WorldIntervalBlocked("Domain time effects were not fully settled.")
            events.append(WorldEvent(
                world_id=request.world_id, event_type=EventType.WORLD_INTERVAL_ELAPSED,
                occurred_at=end, correlation_id=request.interval_id,
                payload={"contract_version": 1, "reason_code": request.reason_code,
                         "start_utc": request.start_utc.isoformat(),
                         "end_utc": end.isoformat(), "duration_seconds": seconds,
                         "before_body_sha256": before_hash, "after_body_sha256": after_hash,
                         "domain_receipt_ids": list(domain_receipts)},
            ))
            receipt = CoreWorldIntervalReceiptV1(
                world_id=request.world_id, interval_id=request.interval_id,
                request_fingerprint=request_fingerprint,
                start_utc=request.start_utc.isoformat(), end_utc=end.isoformat(),
                duration_seconds=seconds, old_tick=original.simulation_tick,
                new_tick=next_world.simulation_tick,
                before_body_sha256=before_hash, after_body_sha256=after_hash,
                event_ids=tuple(e.event_id for e in events),
                domain_receipt_ids=domain_receipts,
            )
            for person in updated:
                store._upsert_character(connection, person)
            for event in events:
                store._insert_event(connection, event)
            connection.execute(
                """INSERT INTO core_world_intervals_v1
                   (world_id,interval_id,request_fingerprint,receipt_json)
                   VALUES(?,?,?,?)""",
                (request.world_id, request.interval_id, request_fingerprint,
                 receipt.to_json()),
            )
            from app.simulation.v3_day_evidence import record_v3_boundary_transition
            record_v3_boundary_transition(
                connection, before_world=original, after_world=next_world,
                before_people=characters, after_people=updated,
                cause_kind="quiet", cause_id=request.interval_id,
                event_ids=tuple(event.event_id for event in events),
                domain_receipt_ids=domain_receipts,
            )
            publish = (next_world, updated)
        # Only after successful SQLite commit may in-memory state change.
        assert publish is not None
        world.simulation_tick = publish[0].simulation_tick
        world.simulation_time = publish[0].simulation_time
        people_by_id = {p.character_id: p for p in publish[1]}
        for person in characters:
            person.body = people_by_id[person.character_id].body
        return receipt

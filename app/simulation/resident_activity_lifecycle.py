"""Issue #178: opt-in durable overlapping resident activity *infrastructure*.

This is NOT a second world scheduler, a sleep executor or an economy runner.
Only trusted Core dispatch may call it. No domain completion/time adapter is
certified here pending Biology #181 and Economist's timestamp-priority signoff.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import sqlite3
from typing import Protocol

from app.domain.models import CharacterState, WorldState
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.causal_time import V3_START_UTC, V3_END_UTC, V3_RESIDENTS, _body_hash, _utc_second
from app.simulation.b_livelihood_horizon_v1 import (
    proposed_b_horizon_end_v1, authoritative_b_horizon_end_v1,
)

LIFECYCLE_PROPERTY = "core_resident_activity_lifecycle_v1"
PHYSICAL_PROPERTY = "core_activity_physical_contract_v1"
DUE_PROPERTY = "core_activity_due_contract_v1"
RESOURCE_PROPERTY = "core_activity_resource_contract_v1"
KINDS = frozenset(("sleep", "eat", "drink", "work", "harvest", "travel", "buy"))
# Until the domain owners sign and implement their adapters, real time and
# completion are deliberately disabled. Tests use explicit fixture mode.
APPROVED_PHYSICAL_CONTRACTS: frozenset[str] = frozenset(('biology.physical_time.v1',))
APPROVED_COMPLETION_CONTRACTS: frozenset[str] = frozenset(('biology.activity_completion.v1', 'core.biology_economy_completion.v1', 'core.biology_livelihood_completion.v1'))


class ActivityBlocked(ValueError):
    """A proposed transition cannot be proved under the authoritative writer."""


@dataclass(frozen=True)
class ResourceClaimV1:
    resource_key: str
    units: int


@dataclass(frozen=True)
class PaidWorkTermsV1:
    """Signed owner contract reference; never provider-asserted payroll amounts."""
    contract_id: str
    production_order_id: str | None = None


@dataclass(frozen=True)
class LivelihoodTermsV1:
    """Frozen Core intent: handles only, never prices, wages, calories or duration."""
    offer_id: str | None = None
    stack_id: str | None = None
    source_id: str | None = None
    organization_id: str | None = None
    facility_id: str | None = None
    contract_id: str | None = None
    quantity: int | None = None
    local_day: int | None = None


@dataclass(frozen=True)
class ActivityStartV1:
    world_id: str
    action_id: str
    actor_id: str
    kind: str
    started_at: datetime
    duration_seconds: int
    phase_order: int = 0
    claims: tuple[ResourceClaimV1, ...] = ()
    version: int = 1
    paid_work: PaidWorkTermsV1 | None = None
    livelihood: LivelihoodTermsV1 | None = None


@dataclass(frozen=True)
class ActivityBoundaryV1:
    world_id: str
    boundary_id: str
    at_utc: datetime
    expected_tick: int
    horizon_utc: datetime
    version: int = 1


@dataclass(frozen=True)
class ActivityTerminalV1:
    world_id: str
    action_id: str
    operation_id: str
    at_utc: datetime
    outcome: str  # cancel or complete; only owner-signed completion is allowed
    version: int = 1


class ActivityResources(Protocol):
    contract_version: str

    def authorize(self, connection: sqlite3.Connection, world: WorldState,
                  actor: CharacterState, kind: str,
                  claims: tuple[ResourceClaimV1, ...]) -> None:
        """Validate voluntary action, actor rights, position and genuine asset."""

    def capacity(self, connection: sqlite3.Connection, world: WorldState,
                 actor: CharacterState, resource_key: str) -> int:
        """Authoritative currently reservable units, excluding Core claims."""


class ActivityPhysicalTime(Protocol):
    contract_version: str

    def advance_all(self, people: list[CharacterState], seconds: int,
                    at_utc: datetime) -> None:
        """Owner-approved partition-stable passive time for EVERY resident."""


class ActivityDueTime(Protocol):
    contract_version: str

    def next_due_at(self, connection: sqlite3.Connection,
                    world: WorldState) -> datetime | None: ...

    def next_opportunity_at(self, connection: sqlite3.Connection,
                            world: WorldState) -> datetime | None: ...

    def settle_progress(self, connection: sqlite3.Connection, world: WorldState,
                        end_utc: datetime, seconds: int,
                        boundary_id: str) -> tuple[str, ...]: ...

    def settle_due(self, connection: sqlite3.Connection, world: WorldState,
                   end_utc: datetime, boundary_id: str) -> tuple[str, ...]: ...


class ActivityCompletion(Protocol):
    contract_version: str

    def complete(self, connection: sqlite3.Connection, world: WorldState,
                 actor: CharacterState, action: dict) -> tuple[str, ...]:
        """Perform validated physical/material/payroll effects in SAME writer."""


def _json(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def _fingerprint(payload: object) -> str:
    return sha256(_json(payload).encode("utf-8")).hexdigest()


def _start_fingerprint(req: ActivityStartV1) -> str:
    payload = asdict(req)
    # Old opt-in physical-only action IDs have exactly their previous hash.
    if req.paid_work is None:
        payload.pop("paid_work", None)
    # Old action ids retain their original immutable start hashes.
    if req.livelihood is None:
        payload.pop("livelihood", None)
    return _fingerprint({
        **payload, "started_at": req.started_at.isoformat(),
        "claims": [asdict(x) for x in sorted(req.claims, key=lambda c: c.resource_key)],
    })


def _event(connection: sqlite3.Connection, world_id: str, cause: str,
           kind: str, instant: datetime, actor: str | None,
           details: dict) -> str:
    event_id = _fingerprint((world_id, cause, kind))
    connection.execute(
        """INSERT INTO core_activity_events_v1
           (event_id,world_id,at_utc,actor_id,kind,cause_id,event_json)
           VALUES(?,?,?,?,?,?,?)""",
        (event_id, world_id, instant.isoformat(), actor, kind, cause,
         _json({"event_id": event_id, "world_id": world_id,
                "at_utc": instant.isoformat(), "actor_id": actor,
                "kind": kind, "cause_id": cause, "details": details})),
    )
    return event_id


class ResidentActivityLifecycleV1:
    """A Core SQLite transaction gateway; never chooses residents or actions.

    install_schema is explicit and additive. A dispatcher must inject audited
    rights, physics and due adapters; arbitrary resident providers cannot call
    these methods or attest trust. fixture_mode is ONLY for deterministic tests.
    """

    def __init__(self, store: SQLiteStore, resources: ActivityResources,
                 physical: ActivityPhysicalTime, due: ActivityDueTime,
                 completion: ActivityCompletion | None = None,
                 *, fixture_mode: bool = False, fault=None):
        self.store, self.resources = store, resources
        self.physical, self.due, self.completion = physical, due, completion
        self.fixture_mode, self.fault = fixture_mode, fault
        # Ephemeral in-process trusted gateway capability; never serialized,
        # persisted, exposed to provider context or included in event payload.
        self._livelihood_gateway_token = object()
        for service, methods in (
            (resources, ("authorize", "capacity")),
            (physical, ("advance_all",)),
            (due, ("next_due_at", "next_opportunity_at",
                   "settle_progress", "settle_due")),
        ):
            if not isinstance(getattr(service, "contract_version", None), str) or not service.contract_version:
                raise ActivityBlocked("Missing mandatory versioned domain adapter.")
            if any(not callable(getattr(service, method, None)) for method in methods):
                raise ActivityBlocked("Missing mandatory domain adapter method.")
        if completion is not None and (
            not isinstance(getattr(completion, "contract_version", None), str)
            or not completion.contract_version
            or not callable(getattr(completion, "complete", None))
        ):
            raise ActivityBlocked("Incomplete domain completion adapter.")

    @staticmethod
    def _install_livelihood_schema(c):
        """Versioned, additive private-decision and B enrollment state."""
        c.execute("""CREATE TABLE IF NOT EXISTS core_activity_livelihood_decisions_v1(
            decision_id TEXT PRIMARY KEY,
            world_id TEXT NOT NULL,actor_id TEXT NOT NULL,
            head_utc TEXT NOT NULL,expected_tick INTEGER NOT NULL,
            observation_id TEXT NOT NULL,opportunity_id TEXT NOT NULL,
            origin TEXT NOT NULL,choice TEXT NOT NULL,
            action_id TEXT,status TEXT NOT NULL,reason_code TEXT,
            decision_digest TEXT NOT NULL,
            UNIQUE(world_id,actor_id,head_utc))""")
        c.execute("""CREATE TABLE IF NOT EXISTS core_activity_livelihood_enrollments_v1(
            world_id TEXT PRIMARY KEY,
            version INTEGER NOT NULL CHECK(version=1),
            origin TEXT NOT NULL,
            from_resource TEXT NOT NULL,to_resource TEXT NOT NULL,
            at_utc TEXT NOT NULL,old_world_sha256 TEXT NOT NULL,
            new_world_sha256 TEXT NOT NULL)""")

    def _fault(self, stage: str) -> None:
        if self.fault is not None:
            self.fault(stage)

    def _gate(self, world: WorldState) -> None:
        # Registration alone is insufficient: a later caller must not
        # replace a signed adapter with a version-spoofing fixture.
        if not self.fixture_mode:
            from app.simulation.resident_activity_biology_v1 import (
                BiologyPhysicalTimeAdapterV1, BiologyActivityCompletionV1,
            )
            from app.simulation.resident_activity_economy_v1 import (
                BiologyEconomyCompletionV1, BiologyEconomyResourcesV1,
                EconomyDueV1,
            )
            from app.simulation.resident_livelihood_binding_v1 import (
                BiologyLivelihoodCompletionV1, BiologyLivelihoodResourcesV1,
            )
            if (type(self.physical) is not BiologyPhysicalTimeAdapterV1
                    or type(self.completion) not in (
                        BiologyActivityCompletionV1, BiologyEconomyCompletionV1,
                        BiologyLivelihoodCompletionV1)
                    or self.physical.contract_version not in APPROVED_PHYSICAL_CONTRACTS
                    or self.completion.contract_version not in APPROVED_COMPLETION_CONTRACTS):
                raise ActivityBlocked("Unapproved production lifecycle adapter.")
            if (type(self.completion) is BiologyEconomyCompletionV1
                    and (type(self.resources) is not BiologyEconomyResourcesV1
                         or type(self.due) is not EconomyDueV1)):
                raise ActivityBlocked("Economy requires approved shared-writer due and resources.")
            if type(self.completion) is BiologyLivelihoodCompletionV1:
                if (type(self.resources) is not BiologyLivelihoodResourcesV1
                        or type(self.due) is not EconomyDueV1
                        or type(world.properties.get("core_resident_livelihood_dispatcher_v1")) is not int
                        or world.properties["core_resident_livelihood_dispatcher_v1"] != 1):
                    raise ActivityBlocked("Production livelihood requires exact B opt-in and owner gates.")
            elif type(self.resources) is BiologyLivelihoodResourcesV1:
                raise ActivityBlocked("Livelihood resources require matching approved completion.")
            elif world.properties.get("core_resident_livelihood_dispatcher_v1") is not None:
                # Never reopen an opted-in B world using the old production or
                # physical-only writer after a provider/adapter downgrade.
                raise ActivityBlocked("Signed livelihood enrollment excludes legacy B adapters.")
        try:
            maximum_utc = proposed_b_horizon_end_v1(world)
        except ValueError as exc:
            raise ActivityBlocked("Invalid or unapproved B horizon property") from exc
        if (type(world.properties.get(LIFECYCLE_PROPERTY)) is not int
                or world.properties[LIFECYCLE_PROPERTY] != 1
                or world.properties.get(PHYSICAL_PROPERTY) != self.physical.contract_version
                or world.properties.get(DUE_PROPERTY) != self.due.contract_version
                or world.properties.get(RESOURCE_PROPERTY) != self.resources.contract_version
                or not _utc_second(world.simulation_time)
                or not V3_START_UTC <= world.simulation_time <= maximum_utc):
            raise ActivityBlocked("Unknown/unconfigured opt-in lifecycle or clock contract.")

    @staticmethod
    def _assert_no_rc3(c: sqlite3.Connection, world_id: str) -> None:
        """Protect admission, boundary and replay under their BEGIN IMMEDIATE."""
        for table in (
            "core_v3_day_evidence_enrollment_v1",
            "core_v3_day_evidence_obligation_v1",
            "core_v3_day_boundaries_v1",
        ):
            if c.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                (table,),
            ).fetchone() is not None and c.execute(
                f"SELECT 1 FROM {table} WHERE world_id=? LIMIT 1", (world_id,),
            ).fetchone() is not None:
                raise ActivityBlocked("RC3 enrolled world excludes B lifecycle writer.")

    @staticmethod
    def _livelihood_enrollment(c, world_id):
        """A durable opt-in marker cannot be ignored by a legacy B writer."""
        if c.execute("""SELECT 1 FROM sqlite_master WHERE type='table'
            AND name='core_activity_livelihood_enrollments_v1'""").fetchone() is None:
            return None
        return c.execute("""SELECT * FROM core_activity_livelihood_enrollments_v1
            WHERE world_id=?""",(world_id,)).fetchone()

    def install_schema(self, world: WorldState) -> None:
        """An explicit opt-in migration; no legacy state or tables are rewritten."""
        self._gate(world)
        with self.store._connect() as c:
            c.execute("BEGIN IMMEDIATE")
            row = c.execute("SELECT state_json FROM world_snapshots WHERE world_id=?",
                            (world.world_id,)).fetchone()
            if row is None or row["state_json"] != world.model_dump_json():
                raise ActivityBlocked("Cannot install on absent/stale world.")
            # Exclusive with the serial RC3 writer, including durable proof
            # if its editable enrollment row has been lost or corrupted.
            self._assert_no_rc3(c, world.world_id)
            try:
                authoritative_b_horizon_end_v1(c, world)
            except ValueError as exc:
                raise ActivityBlocked("B horizon enrollment invalid during schema install") from exc
            previous_livelihood=self._livelihood_enrollment(c,world.world_id)
            if (previous_livelihood is not None
                    and world.properties.get("core_resident_livelihood_dispatcher_v1") != 1):
                raise ActivityBlocked("Persisted livelihood enrollment forbids legacy writer.")
            c.execute("""CREATE TABLE IF NOT EXISTS core_activity_schema_v1(
                world_id TEXT PRIMARY KEY, version INTEGER NOT NULL CHECK(version=1))""")
            c.execute("""CREATE TABLE IF NOT EXISTS core_activity_actions_v1(
                action_id TEXT PRIMARY KEY, world_id TEXT NOT NULL,
                actor_id TEXT NOT NULL, kind TEXT NOT NULL,
                started_at TEXT NOT NULL, ends_at TEXT NOT NULL,
                phase_order INTEGER NOT NULL, status TEXT NOT NULL
                    CHECK(status IN ('active','cancelled','completed')),
                fingerprint TEXT NOT NULL, start_receipt TEXT NOT NULL,
                terminal_id TEXT, terminal_fingerprint TEXT, terminal_receipt TEXT)""")
            c.execute("""CREATE UNIQUE INDEX IF NOT EXISTS core_activity_actor_occupied_v1
                ON core_activity_actions_v1(world_id,actor_id) WHERE status='active'""")
            c.execute("""CREATE TABLE IF NOT EXISTS core_activity_claims_v1(
                action_id TEXT NOT NULL, world_id TEXT NOT NULL,
                resource_key TEXT NOT NULL, units INTEGER NOT NULL CHECK(units>0),
                PRIMARY KEY(action_id,resource_key))""")
            c.execute("""CREATE INDEX IF NOT EXISTS core_activity_claims_world_v1
                ON core_activity_claims_v1(world_id,resource_key)""")
            c.execute("""CREATE TABLE IF NOT EXISTS core_activity_boundaries_v1(
                world_id TEXT NOT NULL, boundary_id TEXT NOT NULL,
                fingerprint TEXT NOT NULL, receipt_json TEXT NOT NULL,
                PRIMARY KEY(world_id,boundary_id))""")
            c.execute("""CREATE TABLE IF NOT EXISTS core_activity_events_v1(
                event_id TEXT PRIMARY KEY, world_id TEXT NOT NULL,
                at_utc TEXT NOT NULL, actor_id TEXT, kind TEXT NOT NULL,
                cause_id TEXT NOT NULL, event_json TEXT NOT NULL)""")
            c.execute("""CREATE TABLE IF NOT EXISTS core_activity_day_snapshots_v1(
                world_id TEXT NOT NULL, day_end_utc TEXT NOT NULL,
                actor_id TEXT NOT NULL, state_json TEXT NOT NULL,
                PRIMARY KEY(world_id,day_end_utc,actor_id))""")
            existing = c.execute(
                "SELECT version FROM core_activity_schema_v1 WHERE world_id=?",
                (world.world_id,),
            ).fetchone()
            if world.properties.get("core_resident_livelihood_dispatcher_v1") == 1:
                if (existing is not None and previous_livelihood is None):
                    raise ActivityBlocked("Missing versioned enrollment on existing signed B world.")
                if previous_livelihood is not None and (
                        existing is None
                        or previous_livelihood["version"] != 1
                        or previous_livelihood["to_resource"] != self.resources.contract_version):
                    raise ActivityBlocked("Unknown or mutated persisted B livelihood enrollment.")
                self._install_livelihood_schema(c)
                if previous_livelihood is None:
                    c.execute("""INSERT INTO core_activity_livelihood_enrollments_v1
                        (world_id,version,origin,from_resource,to_resource,at_utc,
                         old_world_sha256,new_world_sha256) VALUES(?,1,'fresh','',
                         ?,?,'',?)""",
                        (world.world_id,self.resources.contract_version,
                         world.simulation_time.isoformat(),
                         sha256(world.model_dump_json().encode()).hexdigest()))
            if existing is None:
                c.execute("INSERT INTO core_activity_schema_v1 VALUES(?,1)",
                          (world.world_id,))
            elif existing["version"] != 1:
                raise ActivityBlocked("Unknown persisted lifecycle schema version.")
            if not self.fixture_mode:
                self.physical.install_carries(c, world, fresh=existing is None)
                self.completion.install_schema(c, world)
            else:
                # A fixture-mode gateway cannot downgrade a world previously
                # migrated with signed Biology physical-carry authority.
                if c.execute("""SELECT 1 FROM sqlite_master WHERE type='table'
                    AND name='core_activity_physical_carry_v1'""").fetchone():
                    if c.execute("""SELECT 1 FROM core_activity_physical_carry_v1
                        WHERE world_id=? LIMIT 1""",(world.world_id,)).fetchone():
                        raise ActivityBlocked("Fixture cannot reopen signed production world.")

    def upgrade_paid_b_to_livelihood(self, world: WorldState,
                                      people: list[CharacterState]) -> dict:
        """One-writer explicit no-active-action migration from signed paid B.

        No new resources, time, actor body, money or domain law is created here.
        This does NOT work on RC3, fixture or physical-only worlds.
        """
        if self.fixture_mode:
            raise ActivityBlocked("Fixture adapter cannot migrate a signed world.")
        from app.simulation.resident_activity_biology_v1 import BiologyPhysicalTimeAdapterV1
        from app.simulation.resident_activity_economy_v1 import (
            BiologyEconomyCompletionV1, BiologyEconomyResourcesV1, EconomyDueV1,
        )
        from app.simulation.resident_livelihood_binding_v1 import (
            BiologyLivelihoodCompletionV1, BiologyLivelihoodResourcesV1,
        )
        if (type(self.physical) is not BiologyPhysicalTimeAdapterV1
                or type(self.due) is not EconomyDueV1
                or type(self.resources) is not BiologyLivelihoodResourcesV1
                or type(self.completion) is not BiologyLivelihoodCompletionV1
                or world.properties.get("core_resident_livelihood_dispatcher_v1") is not None
                or world.properties.get(RESOURCE_PROPERTY) != "core.biology_economy_resources.v1"):
            raise ActivityBlocked("Requires exact existing paid-B-to-livelihood migration.")
        old = ResidentActivityLifecycleV1(
            self.store, BiologyEconomyResourcesV1(), self.physical,
            self.due, BiologyEconomyCompletionV1(self.store))
        upgraded = world.model_copy(deep=True)
        upgraded.properties["core_resident_livelihood_dispatcher_v1"] = 1
        upgraded.properties[RESOURCE_PROPERTY] = self.resources.contract_version
        upgraded.properties["biology_owned_food_contract"] = "biology.owned_food_eat.v1"
        old_hash = sha256(world.model_dump_json().encode()).hexdigest()
        new_hash = sha256(upgraded.model_dump_json().encode()).hexdigest()
        self._gate(upgraded)
        with self.store._connect() as c:
            c.execute("BEGIN IMMEDIATE")
            old._cas(c, world, people)
            if c.execute("""SELECT 1 FROM core_activity_actions_v1
                WHERE world_id=? AND status='active' LIMIT 1""",
                (world.world_id,)).fetchone():
                raise ActivityBlocked("Drain the previous B writer before version migration.")
            due = self.due.next_due_at(c,world)
            if due is not None and due <= world.simulation_time:
                raise ActivityBlocked("Settle signed obligations before migration.")
            # The caller cannot introduce new world objects, stock or bodies;
            # only these exact three signed enrollment properties change.
            self._install_livelihood_schema(c)
            self.completion.install_schema(c,upgraded)
            self.physical.validate_carries(c,upgraded,people)
            self.store._upsert_world(c,upgraded)
            c.execute("""INSERT INTO core_activity_livelihood_enrollments_v1
                (world_id,version,origin,from_resource,to_resource,at_utc,
                 old_world_sha256,new_world_sha256)
                VALUES(?,1,'signed_paid_b',?,?,?,?,?)""",
                (world.world_id,old.resources.contract_version,
                 self.resources.contract_version,world.simulation_time.isoformat(),
                 old_hash,new_hash))
            self._fault("after_livelihood_migration_sql")
        world.properties = upgraded.properties
        return {"version":1,"world_id":world.world_id,
                "origin":"signed_paid_b","at_utc":world.simulation_time.isoformat(),
                "old_world_sha256":old_hash,"new_world_sha256":new_hash,
                "world_clock_seconds":0,"material_delta":0,"body_delta":0}

    def _cas(self, c: sqlite3.Connection, world: WorldState,
             people: list[CharacterState]) -> dict[str, CharacterState]:
        self._gate(world)
        self._assert_no_rc3(c, world.world_id)
        try:
            authoritative_b_horizon_end_v1(c, world)
        except ValueError as exc:
            raise ActivityBlocked("B horizon enrollment invalid or downgraded") from exc
        persisted_livelihood=self._livelihood_enrollment(c,world.world_id)
        if (persisted_livelihood is not None
                and world.properties.get("core_resident_livelihood_dispatcher_v1") != 1):
            raise ActivityBlocked("Persisted livelihood enrollment forbids legacy B writer.")
        if (len(people) != 12
                or {p.character_id for p in people} != V3_RESIDENTS
                or any(p.world_id != world.world_id for p in people)):
            raise ActivityBlocked("Requires exactly 12 unique same-world residents.")
        marker = c.execute("SELECT version FROM core_activity_schema_v1 WHERE world_id=?",
                           (world.world_id,)).fetchone()
        if marker is None or marker["version"] != 1:
            raise ActivityBlocked("Lifecycle schema migration missing or unknown.")
        if world.properties.get("core_resident_livelihood_dispatcher_v1") == 1:
            enrolled = persisted_livelihood
            if (enrolled is None or enrolled["version"] != 1
                    or enrolled["to_resource"] != self.resources.contract_version):
                raise ActivityBlocked("Missing signed B livelihood enrollment or migration.")
        saved = c.execute("SELECT state_json FROM world_snapshots WHERE world_id=?",
                          (world.world_id,)).fetchone()
        if saved is None or saved["state_json"] != world.model_dump_json():
            raise ActivityBlocked("Stale world snapshot.")
        persisted = c.execute(
            "SELECT character_id,state_json FROM character_snapshots WHERE world_id=?",
            (world.world_id,),
        ).fetchall()
        expected = {p.character_id: p.model_dump_json() for p in people}
        if {p["character_id"]: p["state_json"] for p in persisted} != expected:
            raise ActivityBlocked("Stale, foreign or incomplete 12-body population.")
        if not self.fixture_mode:
            self.physical.validate_carries(c, world, people)
        elif c.execute("""SELECT 1 FROM sqlite_master WHERE type='table'
            AND name='core_activity_physical_carry_v1'""").fetchone():
            if c.execute("""SELECT 1 FROM core_activity_physical_carry_v1
                WHERE world_id=? LIMIT 1""",(world.world_id,)).fetchone():
                raise ActivityBlocked("Fixture cannot access signed production world.")
        return {p.character_id: p for p in people}

    @staticmethod
    def _check_id(value: str) -> bool:
        return isinstance(value, str) and 0 < len(value) <= 200

    @staticmethod
    def _write_livelihood_decision(c, decision, action_id, status):
        if c.execute("""SELECT 1 FROM core_activity_livelihood_decisions_v1
            WHERE world_id=? AND actor_id=? AND head_utc=?""",
            (decision.world_id,decision.actor_id,
             decision.observed_head_utc)).fetchone() is not None:
            previous = c.execute("""SELECT * FROM core_activity_livelihood_decisions_v1
                WHERE world_id=? AND actor_id=? AND head_utc=?""",
                (decision.world_id,decision.actor_id,
                 decision.observed_head_utc)).fetchone()
            if (previous["decision_id"] != decision.decision_id
                    or previous["decision_digest"] != _fingerprint(asdict(decision))
                    or previous["action_id"] != action_id
                    or previous["status"] != status):
                raise ActivityBlocked("A resident already made a different same-head decision.")
            return
        c.execute("""INSERT INTO core_activity_livelihood_decisions_v1
            (decision_id,world_id,actor_id,head_utc,expected_tick,
             observation_id,opportunity_id,origin,choice,
             action_id,status,reason_code,decision_digest)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (decision.decision_id,decision.world_id,decision.actor_id,
             decision.observed_head_utc,decision.expected_world_tick,
             decision.observation_id,decision.opportunity_id,
             decision.origin,decision.choice,action_id,status,
             decision.reason_code,_fingerprint(asdict(decision))))

    def _validate_livelihood_proposal(self, c, world, actor, req, decision):
        from app.simulation.resident_livelihood_dispatcher_v1 import (
            build_actor_observation_v1, validate_decision,
        )
        view = build_actor_observation_v1(c, world, actor)
        selected = validate_decision(decision, view)
        if selected is None or view.occupied:
            raise ActivityBlocked("No affirmative, unoccupied local B consent.")
        expected_action_id = "b:" + decision.decision_id.removeprefix("decision:")
        if (req.action_id != expected_action_id
                or req.actor_id != view.actor_id
                or req.world_id != view.world_id
                or req.started_at.isoformat() != view.head_utc
                or req.kind != selected.kind
                or req.duration_seconds != selected.duration_seconds):
            raise ActivityBlocked("B proposal changed accepted opportunity or signed clock.")
        if selected.kind in ("harvest","buy","eat"):
            if (req.livelihood != selected.terms or req.paid_work is not None
                    or req.claims):
                raise ActivityBlocked("Economic B source no longer matches actor-visible intent.")
        elif selected.kind == "work":
            if (req.livelihood is not None or req.claims
                    or req.paid_work != PaidWorkTermsV1(
                        selected.terms.contract_id,selected.handle)):
                raise ActivityBlocked("Work proposal changed own signed employment.")
        elif selected.kind == "sleep":
            if (req.livelihood is not None or req.paid_work is not None
                    or req.claims != (ResourceClaimV1("bed:"+selected.handle,1),)):
                raise ActivityBlocked("Sleep proposal changed actual local bed.")
        elif selected.kind == "drink":
            if (req.livelihood is not None or req.paid_work is not None
                    or len(req.claims) != 1
                    or req.claims[0].resource_key != "water:"+selected.handle):
                raise ActivityBlocked("Drink proposal changed actual local source.")
            from app.simulation.finite_drink_v1 import (
                FiniteDrinkRequestV1, authorize_drink,
            )
            expected = authorize_drink(
                world,actor,FiniteDrinkRequestV1(
                    world_id=world.world_id,actor_id=actor.character_id,
                    action_id=req.action_id,source_object_id=selected.handle),
                self.completion._reservations(c,world),
                self.completion._grants(c,world))
            if req.claims[0].units != expected.volume_ml:
                raise ActivityBlocked("Drink proposal changed Biology-owned volume.")
        else:
            raise ActivityBlocked("Unapproved local kind.")

    def record_livelihood_decision(
            self, decision, world, people, *, blocked=False, gateway_token=None):
        """Persist voluntary refusal/defer or a benign denied invitation, no clock.

        Never store a provider trace or other residents' private context.
        """
        from app.simulation.resident_livelihood_dispatcher_v1 import (
            ResidentVoluntaryDecisionV1, build_actor_observation_v1,
            validate_decision,
        )
        if (gateway_token is not self._livelihood_gateway_token
                or self.fixture_mode
                or type(decision) is not ResidentVoluntaryDecisionV1
                or self.completion.contract_version != "core.biology_livelihood_completion.v1"):
            raise ActivityBlocked("Only the audited private gateway can persist B decisions.")
        self._gate(world)
        with self.store._connect() as c:
            c.execute("BEGIN IMMEDIATE")
            residents = self._cas(c,world,people)
            actor = residents.get(decision.actor_id)
            if actor is None:
                raise ActivityBlocked("Unknown private decision actor.")
            view = build_actor_observation_v1(c,world,actor)
            selected = validate_decision(decision,view)
            if blocked:
                if selected is None:
                    raise ActivityBlocked("Only a genuinely offered action can be blocked.")
                status = "blocked"
            else:
                if selected is not None:
                    raise ActivityBlocked("Proposed action must use Core start, not refusal.")
                status = decision.choice.lower()
            self._write_livelihood_decision(c,decision,None,status)
            receipt={"world_id":world.world_id,"actor_id":actor.character_id,
                     "decision_id":decision.decision_id,
                     "status":status,"elapsed_seconds":0}
        return receipt

    def start(self, req: ActivityStartV1, world: WorldState,
              people: list[CharacterState], *,
              decision=None, gateway_token=None) -> dict:
        if (req.version != 1 or not self._check_id(req.action_id)
                or req.kind not in KINDS or not self._check_id(req.actor_id)
                or type(req.duration_seconds) is not int or req.duration_seconds <= 0
                or type(req.phase_order) is not int or not 0 <= req.phase_order <= 1000
                or not _utc_second(req.started_at)
                or not isinstance(req.claims, tuple)
                or len(req.claims) > 32
                or any(not isinstance(x, ResourceClaimV1)
                       or not self._check_id(x.resource_key)
                       or type(x.units) is not int or x.units <= 0
                       for x in req.claims)
                or len({x.resource_key for x in req.claims}) != len(req.claims)
                or req.world_id != world.world_id
                or (req.paid_work is not None and (
                    not isinstance(req.paid_work, PaidWorkTermsV1)
                    or not self._check_id(req.paid_work.contract_id)
                    or (req.paid_work.production_order_id is not None
                        and not self._check_id(req.paid_work.production_order_id))))
                or (req.livelihood is not None and (
                    type(req.livelihood) is not LivelihoodTermsV1
                    or any(not self._check_id(v) for v in
                           (req.livelihood.offer_id, req.livelihood.stack_id,
                            req.livelihood.source_id, req.livelihood.organization_id,
                            req.livelihood.facility_id, req.livelihood.contract_id)
                           if v is not None)))):
            raise ActivityBlocked("Malformed typed activity proposal.")
        if not self.fixture_mode:
            if self.completion is None or self.completion.contract_version not in APPROVED_COMPLETION_CONTRACTS:
                raise ActivityBlocked("Unapproved production completion adapter.")
            if (req.kind in ("harvest", "buy", "eat")
                    and self.completion.contract_version == "core.biology_livelihood_completion.v1"):
                if (self.completion.contract_version != "core.biology_livelihood_completion.v1"
                        or self.due.contract_version != "core.economy_due.v1"
                        or self.resources.contract_version != "core.biology_livelihood_resources.v1"
                        or req.livelihood is None or req.paid_work is not None or req.claims):
                    raise ActivityBlocked("B livelihood requires signed typed owner binding.")
            elif req.kind == "work":
                if (self.completion.contract_version not in (
                        "core.biology_economy_completion.v1",
                        "core.biology_livelihood_completion.v1")
                        or self.due.contract_version != "core.economy_due.v1"
                        or self.resources.contract_version not in (
                            "core.biology_economy_resources.v1",
                            "core.biology_livelihood_resources.v1")
                        or req.paid_work is None or req.claims or req.livelihood is not None):
                    raise ActivityBlocked("Paid work requires signed Economic completion; no unsourced Core stock claim.")
            elif req.kind not in ("sleep", "drink") or req.paid_work is not None or req.livelihood is not None:
                raise ActivityBlocked("Unsupported paid or physical activity.")
        from app.simulation.resident_livelihood_dispatcher_v1 import (
            ResidentVoluntaryDecisionV1,
        )
        is_livelihood = (not self.fixture_mode
                         and self.completion is not None
                         and self.completion.contract_version ==
                         "core.biology_livelihood_completion.v1")
        if is_livelihood:
            if gateway_token is not self._livelihood_gateway_token:
                raise ActivityBlocked("Opted-in B action requires the audited private gateway.")
            if type(decision) is not ResidentVoluntaryDecisionV1:
                raise ActivityBlocked("Opted-in B action needs actor-private typed voluntary consent.")
            self._gate(world)
        elif decision is not None or gateway_token is not None:
            raise ActivityBlocked("Legacy B cannot consume a livelihood decision or gateway.")
        identity = _start_fingerprint(req)
        with self.store._connect() as c:
            c.execute("BEGIN IMMEDIATE")
            self._assert_no_rc3(c, world.world_id)
            prior = c.execute(
                "SELECT fingerprint,start_receipt FROM core_activity_actions_v1 WHERE action_id=?",
                (req.action_id,),
            ).fetchone()
            if prior is not None:
                if prior["fingerprint"] != identity:
                    raise ActivityBlocked("Reused action ID with changed payload.")
                if is_livelihood:
                    persisted_decision = c.execute("""SELECT * FROM
                        core_activity_livelihood_decisions_v1 WHERE action_id=?""",
                        (req.action_id,)).fetchone()
                    if (persisted_decision is None
                            or persisted_decision["decision_id"] != decision.decision_id
                            or persisted_decision["decision_digest"] !=
                            _fingerprint(asdict(decision))):
                        raise ActivityBlocked("Decision replay cannot change original consent.")
                return json.loads(prior["start_receipt"])
            residents = self._cas(c, world, people)
            if req.actor_id not in residents or req.started_at != world.simulation_time:
                raise ActivityBlocked("Wrong actor or stale start head.")
            due = self.due.next_due_at(c, world)
            if due is not None and (not _utc_second(due) or due <= world.simulation_time):
                raise ActivityBlocked("Settle due obligations before new action admission.")
            if req.started_at + timedelta(seconds=req.duration_seconds) > proposed_b_horizon_end_v1(world):
                raise ActivityBlocked("Action exceeds exclusive study horizon.")
            if c.execute("SELECT 1 FROM action_results WHERE action_id=?",
                         (req.action_id,)).fetchone():
                raise ActivityBlocked("Action ID already belongs to legacy action.")
            if c.execute("""SELECT 1 FROM core_activity_actions_v1
                WHERE world_id=? AND actor_id=? AND status='active'""",
                (req.world_id, req.actor_id)).fetchone():
                raise ActivityBlocked("Actor is occupied until terminal settlement.")
            actor = residents[req.actor_id]
            if is_livelihood:
                self._validate_livelihood_proposal(c, world, actor, req, decision)
            reservation = None
            if not self.fixture_mode:
                reservation = self.completion.authorize_start(c, world, actor, req)
            if req.kind != "drink" or self.fixture_mode:
                self.resources.authorize(c, world, actor, req.kind, req.claims)
            for claim in req.claims:
                if req.kind == "drink" and not self.fixture_mode:
                    # Biology validates actual source stock and all active holds.
                    continue
                capacity = self.resources.capacity(c, world, actor, claim.resource_key)
                if type(capacity) is not int or capacity < 0:
                    raise ActivityBlocked("Resource capacity is not authoritative.")
                reserved = c.execute("""SELECT COALESCE(SUM(r.units),0) AS n
                    FROM core_activity_claims_v1 r JOIN core_activity_actions_v1 a
                    ON a.action_id=r.action_id WHERE r.world_id=?
                    AND r.resource_key=? AND a.status='active'""",
                    (req.world_id, claim.resource_key)).fetchone()["n"]
                if claim.units + reserved > capacity:
                    raise ActivityBlocked("Insufficient unreserved resource capacity.")
            ends = req.started_at + timedelta(seconds=req.duration_seconds)
            event = _event(c, req.world_id, req.action_id, "activity.started",
                           req.started_at, req.actor_id,
                           {"kind": req.kind, "ends_at": ends.isoformat(),
                            "claims": [asdict(x) for x in req.claims]})
            receipt = {"version": 1, "world_id": req.world_id,
                       "action_id": req.action_id, "actor_id": req.actor_id,
                       "kind": req.kind, "started_at": req.started_at.isoformat(),
                       "ends_at": ends.isoformat(), "status": "active",
                       "fingerprint": identity, "event_id": event}
            c.execute("""INSERT INTO core_activity_actions_v1
                (action_id,world_id,actor_id,kind,started_at,ends_at,
                 phase_order,status,fingerprint,start_receipt)
                 VALUES(?,?,?,?,?,?,?,'active',?,?)""",
                (req.action_id,req.world_id,req.actor_id,req.kind,
                 req.started_at.isoformat(),ends.isoformat(),req.phase_order,
                 identity,_json(receipt)))
            for claim in req.claims:
                c.execute("INSERT INTO core_activity_claims_v1 VALUES(?,?,?,?)",
                          (req.action_id,req.world_id,claim.resource_key,claim.units))
            if not self.fixture_mode:
                self.completion.persist_start(c, world, reservation)
            if is_livelihood:
                self._write_livelihood_decision(
                    c, decision, req.action_id, "started")
            self._fault("after_start_sql")
        return receipt

    def advance_to_next_boundary(self, req: ActivityBoundaryV1, world: WorldState,
                                 people: list[CharacterState]) -> dict:
        if (req.version != 1 or req.world_id != world.world_id
                or not self._check_id(req.boundary_id)
                or not _utc_second(req.at_utc) or not _utc_second(req.horizon_utc)
                or type(req.expected_tick) is not int or req.expected_tick < 0
                or req.horizon_utc <= req.at_utc
                or req.horizon_utc > proposed_b_horizon_end_v1(world)): 
            raise ActivityBlocked("Malformed boundary request.")
        identity = _fingerprint({**asdict(req), "at_utc": req.at_utc.isoformat(),
                                  "horizon_utc": req.horizon_utc.isoformat(),
                                  "physical": self.physical.contract_version,
                                  "due": self.due.contract_version})
        if (not self.fixture_mode and
                self.physical.contract_version not in APPROVED_PHYSICAL_CONTRACTS):
            raise ActivityBlocked("Biology #181 partition-stable physics not yet approved.")
        with self.store._connect() as c:
            c.execute("BEGIN IMMEDIATE")
            self._assert_no_rc3(c, world.world_id)
            prior = c.execute("""SELECT fingerprint,receipt_json FROM core_activity_boundaries_v1
                WHERE world_id=? AND boundary_id=?""",
                (req.world_id,req.boundary_id)).fetchone()
            if prior is not None:
                if prior["fingerprint"] != identity:
                    raise ActivityBlocked("Reused boundary ID with changed request.")
                return json.loads(prior["receipt_json"])
            self._cas(c, world, people)
            if world.simulation_time != req.at_utc or world.simulation_tick != req.expected_tick:
                raise ActivityBlocked("Stale requested boundary head/tick.")
            active = c.execute("""SELECT * FROM core_activity_actions_v1
                WHERE world_id=? AND status='active'
                ORDER BY ends_at,phase_order,actor_id,action_id""",
                (req.world_id,)).fetchall()
            if any(datetime.fromisoformat(a["ends_at"]) <= req.at_utc for a in active):
                raise ActivityBlocked("Already finished actor action must be settled first.")
            # Claims remain conditional on actual source/role/location rights.
            # No actor may occupy a resource whose capacity has disappeared.
            by_actor = {p.character_id: p for p in people}
            for action in active:
                if action["actor_id"] not in by_actor:
                    raise ActivityBlocked("Occupied actor absent from population.")
                claim_rows = c.execute("""SELECT resource_key,units FROM core_activity_claims_v1
                    WHERE action_id=? ORDER BY resource_key""",
                    (action["action_id"],)).fetchall()
                claims = tuple(ResourceClaimV1(r["resource_key"], r["units"])
                               for r in claim_rows)
                actor = by_actor[action["actor_id"]]
                if action["kind"] in ("drink", "harvest", "buy", "eat") and not self.fixture_mode:
                    self.completion.validate_active(c, world, actor, action)
                    continue
                self.resources.authorize(c, world, actor, action["kind"], claims)
                for claim in claims:
                    capacity = self.resources.capacity(
                        c, world, actor, claim.resource_key)
                    reserved = c.execute("""SELECT COALESCE(SUM(r.units),0) AS n
                        FROM core_activity_claims_v1 r
                        JOIN core_activity_actions_v1 a ON a.action_id=r.action_id
                        WHERE r.world_id=? AND r.resource_key=? AND a.status='active'""",
                        (req.world_id, claim.resource_key)).fetchone()["n"]
                    if type(capacity) is not int or capacity < reserved:
                        raise ActivityBlocked("Active resource reservation no longer valid.")
            due = self.due.next_due_at(c, world)
            opportunity = self.due.next_opportunity_at(c, world)
            for instant in (due, opportunity):
                if instant is not None and (not _utc_second(instant) or instant <= req.at_utc):
                    raise ActivityBlocked("Due or unresolved opportunity at current head.")
            tomorrow = datetime.combine(
                (req.at_utc + timedelta(days=1)).date(), datetime.min.time(),
                tzinfo=timezone.utc,
            )
            end = min(req.horizon_utc, tomorrow, proposed_b_horizon_end_v1(world),
                      *(datetime.fromisoformat(a["ends_at"]) for a in active),
                      *([due] if due is not None else []),
                      *([opportunity] if opportunity is not None else []))
            seconds = int((end - req.at_utc).total_seconds())
            if seconds <= 0:
                raise ActivityBlocked("No positive interval may be committed.")
            ending = [a for a in active if a["ends_at"] == end.isoformat()]
            # One shared writer: prepaid completed payroll precedes same-head
            # discrete credit due; unsupported owners still fail closed.
            if ending and due == end and not self.fixture_mode and any(
                a["kind"] not in ("sleep", "drink") for a in ending
            ) and self.completion.contract_version not in (
                "core.biology_economy_completion.v1", "core.biology_livelihood_completion.v1"
            ):
                raise ActivityBlocked("Economic completion/due not integrated.")
            clones = [p.model_copy(deep=True) for p in
                      sorted(people, key=lambda p: p.character_id)]
            before = _body_hash(clones)
            effect_capture = None
            if not self.fixture_mode:
                from app.simulation.core_b_physical_effect_v2 import capture_before_effect_v2
                effect_capture = capture_before_effect_v2(
                    c, world, clones, self.physical)
            unchanged = {p.character_id: p.model_dump(mode="json", exclude={"body"})
                         for p in clones}
            physical_receipts = ()
            if self.fixture_mode:
                self.physical.advance_all(clones, seconds, end)
            else:
                physical_receipts = self.physical.advance_all_persisted(
                    c, world, clones, seconds, end, req.boundary_id)
            effect_passive = None
            if not self.fixture_mode:
                from app.simulation.core_b_physical_effect_v2 import capture_passive_effect_v2
                effect_passive = capture_passive_effect_v2(
                    c, world, clones, effect_capture)
            if {p.character_id: p.model_dump(mode="json", exclude={"body"})
                for p in clones} != unchanged:
                raise ActivityBlocked("Physical adapter attempted non-body changes.")
            after = _body_hash(clones)
            next_world = world.model_copy(deep=True)
            next_world.simulation_time = end
            next_world.simulation_tick += 1
            self.store._upsert_world(c, next_world)
            for resident in clones:
                self.store._upsert_character(c, resident)
            self._fault("after_body_sql")
            progress = self.due.settle_progress(c, world, end, seconds, req.boundary_id)
            if not isinstance(progress, tuple) or any(
                not isinstance(r, str) or not r for r in progress
            ):
                raise ActivityBlocked("Invalid production-progress receipt.")
            self._fault("after_progress_sql")
            # Passive interval, actual reserved actor completions, then discrete
            # dues share one BEGIN IMMEDIATE. Do not promise financial completions.
            completion_receipts = []
            if not self.fixture_mode:
                by_copy = {p.character_id: p for p in clones}
                for ending_action in ending:
                    action = dict(ending_action)
                    actor = by_copy[action["actor_id"]]
                    self.completion.validate_active(c, next_world, actor, action)
                    market_denial = None
                    if (action["kind"] == "buy" and
                            self.completion.contract_version == "core.biology_livelihood_completion.v1"):
                        # Ordinary last-unit competition must not undo the first
                        # lawful purchase or 12 residents' genuine time.
                        # All owner/provenance/SQLite faults remain fatal.
                        from app.simulation.b_livelihood_economy_v1 import LivelihoodEconomicError
                        c.execute("SAVEPOINT core_b_buy_v1")
                        try:
                            domain_receipts = self.completion.complete(
                                c, next_world, actor, action)
                        except LivelihoodEconomicError as exc:
                            if str(exc) not in (
                                "Offer is unavailable, foreign or not local flour.",
                                "Offer identity or price changed since acceptance.",
                                "Buyer cannot afford accepted public price.",
                            ):
                                raise
                            c.execute("ROLLBACK TO SAVEPOINT core_b_buy_v1")
                            c.execute("RELEASE SAVEPOINT core_b_buy_v1")
                            self.completion.cancel(c, next_world, action)
                            domain_receipts = ()
                            market_denial = "signed_market_unavailable"
                        else:
                            c.execute("RELEASE SAVEPOINT core_b_buy_v1")
                    else:
                        domain_receipts = self.completion.complete(c, next_world, actor, action)
                    if not isinstance(domain_receipts, tuple) or any(
                        not isinstance(v, str) or not v for v in domain_receipts
                    ):
                        raise ActivityBlocked("Invalid domain receipt.")
                    self.physical.rebind_carry(c, next_world, actor)
                    self.store._upsert_character(c, actor)
                    operation_id = "boundary:" + req.boundary_id + ":" + action["action_id"]
                    terminal_identity = _fingerprint({
                        "world_id": req.world_id, "action_id": action["action_id"],
                        "operation_id": operation_id, "at_utc": end.isoformat(),
                        "outcome": "cancel" if market_denial else "complete",
                        "version": 1, "completion": self.completion.contract_version,
                    })
                    event_id = _event(
                        c, req.world_id, operation_id,
                        "activity.blocked" if market_denial else "activity.completed",
                        end, action["actor_id"],
                        {"action_id": action["action_id"],
                         "failure_code": market_denial,
                         "domain_receipt_ids": list(domain_receipts)})
                    terminal = {"version": 1, "world_id": req.world_id,
                                "action_id": action["action_id"], "operation_id": operation_id,
                                "status": "cancelled" if market_denial else "completed",
                                "failure_code": market_denial,
                                "at_utc": end.isoformat(), "event_id": event_id,
                                "domain_receipt_ids": list(domain_receipts)}
                    result = c.execute("""UPDATE core_activity_actions_v1 SET
                        status=?,terminal_id=?,terminal_fingerprint=?,
                        terminal_receipt=? WHERE action_id=? AND status='active'""",
                        (terminal["status"],operation_id,terminal_identity,
                         _json(terminal),action["action_id"]))
                    if result.rowcount != 1:
                        raise ActivityBlocked("Lost terminal occupancy CAS.")
                    completion_receipts.extend(domain_receipts)
                if ending:
                    self.store._upsert_world(c, next_world)
                self._fault("after_biology_completion_sql")
            due_receipts = self.due.settle_due(c, world, end, req.boundary_id)
            if not isinstance(due_receipts, tuple) or any(
                not isinstance(r, str) or not r for r in due_receipts
            ):
                raise ActivityBlocked("Invalid due-event receipt.")
            remaining = self.due.next_due_at(c, next_world)
            if remaining is not None and remaining <= end:
                raise ActivityBlocked("Due event left unsettled at boundary.")
            self._fault("after_due_sql")
            after = _body_hash(clones)
            event = _event(c, req.world_id, req.boundary_id, "activity.boundary",
                           end, None, {"start": req.at_utc.isoformat(),
                           "end": end.isoformat(), "elapsed_seconds": seconds,
                           "ending_action_ids": [a["action_id"] for a in ending]})
            if end == tomorrow:
                for resident in clones:
                    c.execute("""INSERT INTO core_activity_day_snapshots_v1
                        (world_id,day_end_utc,actor_id,state_json) VALUES(?,?,?,?)""",
                        (req.world_id,end.isoformat(),resident.character_id,
                         resident.model_dump_json()))
            receipt = {"version": 1, "world_id": req.world_id,
                       "boundary_id": req.boundary_id, "fingerprint": identity,
                       "start_utc": req.at_utc.isoformat(), "end_utc": end.isoformat(),
                       "elapsed_seconds": seconds, "old_tick": req.expected_tick,
                       "new_tick": next_world.simulation_tick, "before_body_sha256": before,
                       "after_body_sha256": after, "event_id": event,
                       "ending_action_ids": [a["action_id"] for a in ending],
                       "progress_receipt_ids": list(progress),
                       "physical_receipt_ids": list(physical_receipts),
                       "completion_receipt_ids": completion_receipts,
                       "due_receipt_ids": list(due_receipts)}
            c.execute("INSERT INTO core_activity_boundaries_v1 VALUES(?,?,?,?)",
                      (req.world_id,req.boundary_id,identity,_json(receipt)))
            if not self.fixture_mode:
                from app.simulation.core_b_physical_effect_v2 import persist_boundary_effect_v2
                persist_boundary_effect_v2(
                    c, world, next_world, clones, effect_capture,
                    effect_passive, req.boundary_id, end, seconds)
                self._fault("after_physical_effect_receipt_sql")
            self._fault("after_receipt_sql")
        # In-memory state changes ONLY after successful SQLite commit.
        world.simulation_time = end
        world.simulation_tick = next_world.simulation_tick
        if not self.fixture_mode:
            world.objects = next_world.objects
        by_id = {p.character_id: p for p in clones}
        for person in people:
            person.body = by_id[person.character_id].body
        return receipt

    def complete_or_cancel(self, req: ActivityTerminalV1, world: WorldState,
                           people: list[CharacterState]) -> dict:
        if (req.version != 1 or req.world_id != world.world_id
                or not self._check_id(req.action_id)
                or not self._check_id(req.operation_id)
                or req.outcome not in ("cancel", "complete")
                or not _utc_second(req.at_utc)):
            raise ActivityBlocked("Malformed typed terminal request.")
        if req.outcome == "complete" and not self.fixture_mode:
            raise ActivityBlocked("Real completion is atomic inside authoritative boundary.")
        identity = _fingerprint({**asdict(req), "at_utc": req.at_utc.isoformat(),
                                 "completion": (self.completion.contract_version
                                                if req.outcome == "complete" and
                                                self.completion is not None else None)})
        with self.store._connect() as c:
            c.execute("BEGIN IMMEDIATE")
            self._assert_no_rc3(c, world.world_id)
            action = c.execute("SELECT * FROM core_activity_actions_v1 WHERE action_id=?",
                               (req.action_id,)).fetchone()
            if action is None or action["world_id"] != req.world_id:
                raise ActivityBlocked("No action in the requested world.")
            if action["terminal_receipt"] is not None:
                if action["terminal_id"] != req.operation_id or action["terminal_fingerprint"] != identity:
                    raise ActivityBlocked("Terminal replay changed identity or outcome.")
                return json.loads(action["terminal_receipt"])
            if req.outcome == "complete" and (
                self.completion is None or
                (not self.fixture_mode and
                 self.completion.contract_version not in APPROVED_COMPLETION_CONTRACTS)
            ):
                raise ActivityBlocked("Domain completion contracts not approved.")
            residents = self._cas(c, world, people)
            if req.at_utc != world.simulation_time or action["status"] != "active":
                raise ActivityBlocked("Stale head or inactive action.")
            ends = datetime.fromisoformat(action["ends_at"])
            if req.outcome == "complete":
                if req.at_utc != ends:
                    raise ActivityBlocked("Only full real duration can complete.")
                # Due settlement at the head may have changed rights or stock:
                # check the held source again before domain completion SQL.
                actor = residents[action["actor_id"]]
                rows = c.execute("""SELECT resource_key,units FROM core_activity_claims_v1
                    WHERE action_id=? ORDER BY resource_key""",
                    (req.action_id,)).fetchall()
                claims = tuple(ResourceClaimV1(r["resource_key"],r["units"]) for r in rows)
                self.resources.authorize(c, world, actor, action["kind"], claims)
                for claim in claims:
                    available = self.resources.capacity(
                        c, world, actor, claim.resource_key)
                    total = c.execute("""SELECT COALESCE(SUM(r.units),0) AS n
                        FROM core_activity_claims_v1 r
                        JOIN core_activity_actions_v1 a ON a.action_id=r.action_id
                        WHERE r.world_id=? AND r.resource_key=? AND a.status='active'""",
                        (req.world_id,claim.resource_key)).fetchone()["n"]
                    if type(available) is not int or available < total:
                        raise ActivityBlocked("Completion resource reservation is invalid.")
                previous = c.execute("""SELECT action_id FROM core_activity_actions_v1
                    WHERE world_id=? AND status='active' AND ends_at=?
                    ORDER BY phase_order,actor_id,action_id LIMIT 1""",
                    (req.world_id, action["ends_at"])).fetchone()
                if previous is None or previous["action_id"] != req.action_id:
                    raise ActivityBlocked("Completion violates stable same-head order.")
            elif req.at_utc > ends:
                raise ActivityBlocked("Cancellation cannot backdate a finished action.")
            receipts: tuple[str, ...] = ()
            actor_copy = None
            if req.outcome == "complete":
                actor = residents[action["actor_id"]]
                actor_copy = actor.model_copy(deep=True)
                world_copy = world.model_copy(deep=True)
                non_body = actor_copy.model_dump(mode="json", exclude={"body"})
                receipts = self.completion.complete(
                    c, world_copy, actor_copy, dict(action),
                )
                if (world_copy != world
                        or actor_copy.model_dump(mode="json", exclude={"body"}) != non_body):
                    raise ActivityBlocked("Completion may change only its actor body.")
                if not isinstance(receipts, tuple) or any(
                    not isinstance(r, str) or not r for r in receipts
                ):
                    raise ActivityBlocked("Invalid domain completion receipts.")
                self.store._upsert_character(c, actor_copy)
            if req.outcome == "cancel" and not self.fixture_mode:
                self.completion.cancel(c, world, dict(action))
            self._fault("after_completion_sql")
            event = _event(c, req.world_id, req.operation_id,
                           "activity." + ("completed" if req.outcome == "complete" else "cancelled"),
                           req.at_utc, action["actor_id"],
                           {"action_id":req.action_id, "domain_receipt_ids": list(receipts)})
            receipt = {"version":1, "world_id":req.world_id,
                       "action_id":req.action_id, "operation_id":req.operation_id,
                       "status": "completed" if req.outcome == "complete" else "cancelled",
                       "at_utc":req.at_utc.isoformat(), "event_id": event,
                       "domain_receipt_ids":list(receipts)}
            c.execute("""UPDATE core_activity_actions_v1 SET
                status=?,terminal_id=?,terminal_fingerprint=?,terminal_receipt=?
                WHERE action_id=? AND status='active'""",
                (receipt["status"],req.operation_id,identity,_json(receipt),req.action_id))
            self._fault("after_terminal_sql")
        if actor_copy is not None:
            residents[action["actor_id"]].body = actor_copy.body
        return receipt

"""Prospective RC2 appointment calendar and single-head dispatcher for Research v3."""
from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import NAMESPACE_URL, uuid5

from app.simulation.causal_time import (
    CoreWorldIntervalEngine, CoreWorldIntervalRequestV1, V3_START_UTC,
    V3_END_UTC, WorldIntervalBlocked,
)
from app.simulation.daily_personal_recovery import DailyPersonalRecovery
from app.simulation.engine import SimulationEngine
from app.simulation.six_firm_transactional_time import SixFirmTransactionalWorldTime


# Opening times are UTC on each persisted study day. These are opportunity
# windows. Actors retain the right to decline every available action.
CALENDAR_VERSION = "ace.v3_appointments.v1"
WINDOWS = ((6, "care"), (8, "harvest"), (10, "prework_market"),
           (12, "work"), (18, "postwork_market"))


@dataclass(frozen=True)
class Appointment:
    day: int
    phase: str
    opens: datetime
    closes: datetime


def appointments():
    for day in range(30):
        midnight = V3_START_UTC + timedelta(days=day)
        for index, (hour, phase) in enumerate(WINDOWS):
            end_hour = WINDOWS[index + 1][0] if index + 1 < len(WINDOWS) else 24
            yield Appointment(day, phase, midnight + timedelta(hours=hour),
                              midnight + timedelta(hours=end_hour))


def next_slot(connection, world_id):
    """Include every earlier unresolved slot, even after a process restart."""
    care_table = connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='daily_recovery_decisions'"
    ).fetchone()
    for window in appointments():
        if window.phase == "care":
            completed = set()
            if care_table:
                completed = {r["actor_id"] for r in connection.execute(
                    "SELECT actor_id FROM daily_recovery_decisions WHERE world_id=? AND local_day=?",
                    (world_id, window.day),
                )}
            for index in range(12):
                actor = f"resident-{index:03d}"
                if actor not in completed:
                    key = str(uuid5(NAMESPACE_URL, f"ace:recovery:{world_id}:{actor}:{window.day}"))
                    if connection.execute("SELECT 1 FROM action_results WHERE action_id=?", (key,)).fetchone():
                        continue
                    return window, actor
        else:
            from app.experiments.v3_economic_slots import EconomicSlots
            entry = EconomicSlots.next_pending(connection, world_id, window.phase, window.day)
            if entry is None:
                exists = connection.execute(
                    "SELECT 1 FROM v3_economic_slot_plan WHERE world_id=? AND phase=? LIMIT 1",
                    (world_id, window.phase),
                ).fetchone()
                if not exists:
                    raise WorldIntervalBlocked("Missing immutable economic slot plan.")
                continue
            return window, f"econ:{entry['ordinal']}"
    return None, None  # Every decision slot has a durable outcome.


class StudyTime(SixFirmTransactionalWorldTime):
    """Recheck eligibility against the writer snapshot and persist its evidence."""

    def __init__(self, store, world_id):
        # The base hook also accepts fixture callbacks. This path derives its
        # decision inside the Core writer and never accepts an external vote.
        super().__init__(store, world_id, quiet_authorized=self._before_opening)

    @staticmethod
    def _before_opening():
        return False  # No independent caller can attest this dispatcher's quiet.

    def require_quiet(self, connection, world):
        self._require_covered_world(connection, world)
        first, _ = next_slot(connection, world.world_id)
        boundary = first.opens if first is not None else V3_END_UTC
        if world.simulation_time >= boundary:
            raise WorldIntervalBlocked("Pending appointment requires a decision receipt.")
        due = super().next_due_at(connection, world)
        if due is not None and due <= world.simulation_time:
            raise WorldIntervalBlocked("Economic event must be settled before quiet.")
        connection.execute("""CREATE TABLE IF NOT EXISTS v3_quiet_attestations (
            world_id TEXT NOT NULL, tick INTEGER NOT NULL, head_utc TEXT NOT NULL,
            calendar_version TEXT NOT NULL, next_appointment TEXT NOT NULL,
            PRIMARY KEY(world_id,tick))""")
        connection.execute("INSERT INTO v3_quiet_attestations VALUES (?,?,?,?,?)",
                           (world.world_id, world.simulation_tick, world.simulation_time.isoformat(),
                            CALENDAR_VERSION, boundary.isoformat()))


class StudyDispatcher:
    def __init__(self, fixture):
        self.store = fixture.store
        self.world_id = fixture.world.world_id
        hooks = StudyTime(self.store, self.world_id)
        from app.simulation.economy import EconomicEngine
        from app.simulation.employment import EmploymentEngine
        from app.simulation.harvest_compensation import HarvestCompensationEngine
        from app.simulation.timed_renewable_harvest import TimedRenewableHarvestAuthority
        from app.experiments.v3_economic_slots import EconomicSlots
        self.engine = SimulationEngine(
            self.store, v3_domain_time=hooks,
            employment_engine=EmploymentEngine(self.store, EconomicEngine(self.store)),
            timed_harvest_authority=TimedRenewableHarvestAuthority(
                compensation=HarvestCompensationEngine(self.store),
            ),
        )
        self.core = CoreWorldIntervalEngine(self.engine, hooks)
        self.care = DailyPersonalRecovery(self.store)
        self.care.engine = self.engine
        self.economic = EconomicSlots(fixture, self.engine)
        # Versioned, restart-safe enrollment occurs only at the real opening
        # snapshot. Subsequent Core writers own every day-end record.
        from app.simulation.v3_day_evidence import enroll_v3_day_evidence
        enroll_v3_day_evidence(self.store, self.world_id)

    def step(self):
        """Process due obligations, then expose the earliest unresolved slot or commit quiet."""
        world = self.store.load_world(self.world_id)
        people = [self.store.load_character(f"resident-{index:03d}") for index in range(12)]
        if world is None or any(p is None for p in people):
            raise WorldIntervalBlocked("Incomplete persisted study population.")
        if not V3_START_UTC <= world.simulation_time < V3_END_UTC:
            raise WorldIntervalBlocked("Study head outside dispatch horizon.")
        from app.simulation.v3_day_evidence import assert_rc3_enrollment
        with self.store._connect() as connection:
            assert_rc3_enrollment(connection, self.world_id, required=True)
        self.core.drain_due_at_head(world, people)
        with self.store._connect() as connection:
            first, actor = next_slot(connection, self.world_id)
        if first is not None and world.simulation_time >= first.opens:
            if first.phase != "care":
                return self.economic.run(world, first, actor)
            if world.simulation_time >= first.closes and first.phase == "care":
                # Real preceding actions may consume the entire window. A missed
                # opportunity carries zero seconds and never fabricates a refusal.
                with self.store._connect() as connection:
                    connection.execute("BEGIN IMMEDIATE")
                    assert_rc3_enrollment(connection, self.world_id, required=True)
                    persisted = connection.execute(
                        "SELECT state_json FROM world_snapshots WHERE world_id=?", (self.world_id,)
                    ).fetchone()
                    if persisted["state_json"] != world.model_dump_json() or next_slot(
                        connection, self.world_id
                    ) != (first, actor):
                        raise WorldIntervalBlocked("Stale care appointment during recovery.")
                    connection.execute(
                        """INSERT INTO daily_recovery_decisions
                           (world_id,actor_id,local_day,decision,action_id) VALUES (?,?,?,?,NULL)""",
                        (self.world_id, actor, first.day, "missed_due_to_real_clock"),
                    )
                return first
            if first.phase == "care":
                return self.care.run_day(world, first.day, [actor])

        boundary = first.opens if first is not None else V3_END_UTC
        cap = min(3600, int((boundary - world.simulation_time).total_seconds()))
        request = CoreWorldIntervalRequestV1(
            world_id=self.world_id, interval_id=f"{CALENDAR_VERSION}:{world.simulation_tick}",
            start_utc=world.simulation_time, expected_tick=world.simulation_tick,
            max_seconds=cap,
        )
        return self.core.commit(request, world, people)

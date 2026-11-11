"""Recurring shift generation, attendance, and operational state."""
from datetime import datetime, time, timedelta

from app.domain.labor import (
    EmploymentContract, EmploymentStatus, WorkSchedule, WorkShift, WorkShiftStatus,
)
from app.domain.models import CharacterState, EventType, WorldEvent, WorldState
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.employment import EmploymentEngine, LaborError


class ShiftEngine:
    """Materializes recurring contract schedules into auditable shift instances."""

    def __init__(self, store: SQLiteStore, employment: EmploymentEngine):
        self.store = store
        self.employment = employment
        with self.store._connect() as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS work_shifts (
                    shift_id TEXT PRIMARY KEY,
                    world_id TEXT NOT NULL,
                    contract_id TEXT NOT NULL,
                    worker_character_id TEXT NOT NULL,
                    starts_at TEXT NOT NULL,
                    status TEXT NOT NULL,
                    shift_json TEXT NOT NULL,
                    UNIQUE(contract_id, starts_at)
                )
            """)
            connection.execute("""
                CREATE INDEX IF NOT EXISTS idx_work_shifts_worker_time
                ON work_shifts(world_id, worker_character_id, starts_at, status)
            """)

    @staticmethod
    def _shift_start(day, schedule: WorkSchedule, tzinfo):
        midnight = datetime.combine(day, time.min, tzinfo=tzinfo)
        return midnight + timedelta(seconds=schedule.start_seconds_of_day)

    def advance_world(
        self,
        world: WorldState,
        characters: list[CharacterState],
        *,
        horizon_days: int = 7,
    ) -> list[WorkShift]:
        """Generate a rolling weekly rota and process arrivals, no-shows, and expiry."""
        if not 1 <= horizon_days <= 31:
            raise ValueError("Shift generation horizon must be between 1 and 31 days.")
        population = {item.character_id: item for item in characters}
        if len(population) != len(characters):
            raise ValueError("Shift population character IDs must be unique.")
        contracts = self.employment.list_contracts(world.world_id, status=EmploymentStatus.ACTIVE)
        now = world.simulation_time
        changed: list[WorkShift] = []

        with self.store._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            for listed_contract in contracts:
                current_contract_row = connection.execute(
                    "SELECT contract_json, status FROM employment_contracts WHERE contract_id = ?",
                    (listed_contract.contract_id,),
                ).fetchone()
                if current_contract_row is None or current_contract_row["status"] != EmploymentStatus.ACTIVE.value:
                    continue
                contract = EmploymentContract.model_validate_json(current_contract_row["contract_json"])
                schedule = contract.work_schedule
                if schedule is None:
                    continue
                for offset in range(-1, horizon_days + 1):
                    day = now.date() + timedelta(days=offset)
                    if day.weekday() not in schedule.weekdays:
                        continue
                    starts_at = self._shift_start(day, schedule, now.tzinfo)
                    if starts_at < contract.started_at:
                        continue
                    ends_at = starts_at + timedelta(seconds=schedule.duration_seconds + schedule.break_duration_seconds)
                    shift = WorkShift(
                        world_id=contract.world_id,
                        contract_id=contract.contract_id,
                        worker_character_id=contract.worker_character_id,
                        employer_character_id=contract.employer_character_id,
                        location_id=contract.location_id,
                        starts_at=starts_at,
                        ends_at=ends_at,
                        overtime_ends_at=ends_at + timedelta(seconds=schedule.overtime_limit_seconds),
                    )
                    cursor = connection.execute(
                        """INSERT OR IGNORE INTO work_shifts(
                            shift_id, world_id, contract_id, worker_character_id,
                            starts_at, status, shift_json
                        ) VALUES (?, ?, ?, ?, ?, ?, ?)""",
                        (shift.shift_id, shift.world_id, shift.contract_id,
                         shift.worker_character_id, shift.starts_at.isoformat(),
                         shift.status.value, shift.model_dump_json()),
                    )
                    if cursor.rowcount:
                        self.store._insert_event(connection, WorldEvent(
                            world_id=world.world_id, event_type=EventType.WORK_SHIFT_SCHEDULED,
                            occurred_at=starts_at,
                            actor_character_id=contract.employer_character_id,
                            location_id=contract.location_id,
                            payload={"shift_id": shift.shift_id, "contract_id": contract.contract_id,
                                     "worker_character_id": contract.worker_character_id,
                                     "starts_at": starts_at.isoformat(), "ends_at": ends_at.isoformat()},
                        ))

            rows = connection.execute(
                """SELECT shift_json FROM work_shifts
                   WHERE world_id = ? AND status IN ('scheduled', 'active')
                   ORDER BY starts_at, shift_id""",
                (world.world_id,),
            ).fetchall()
            for row in rows:
                shift = WorkShift.model_validate_json(row["shift_json"])
                worker = population.get(shift.worker_character_id)
                updated = None
                if shift.status == WorkShiftStatus.SCHEDULED:
                    grace_deadline = shift.starts_at + timedelta(
                        seconds=self._schedule_for_contract(shift.contract_id).grace_period_seconds
                    )
                    if now > grace_deadline:
                        updated = shift.model_copy(update={
                            "status": WorkShiftStatus.MISSED,
                            "clocked_out_at": None,
                        })
                        event_type = EventType.WORK_SHIFT_MISSED
                    elif now >= shift.starts_at and worker is not None and worker.body.location_id == shift.location_id:
                        updated = shift.model_copy(update={
                            "status": WorkShiftStatus.ACTIVE,
                            "clocked_in_at": now,
                        })
                        event_type = EventType.WORK_SHIFT_STARTED
                elif shift.status == WorkShiftStatus.ACTIVE and now >= shift.overtime_ends_at:
                    updated = shift.model_copy(update={
                        "status": WorkShiftStatus.COMPLETED,
                        "clocked_out_at": shift.overtime_ends_at,
                    })
                    event_type = EventType.WORK_SHIFT_COMPLETED

                if updated is None:
                    continue
                connection.execute(
                    "UPDATE work_shifts SET status = ?, shift_json = ? WHERE shift_id = ?",
                    (updated.status.value, updated.model_dump_json(), updated.shift_id),
                )
                self.store._insert_event(connection, WorldEvent(
                    world_id=world.world_id, event_type=event_type,
                    occurred_at=now,
                    actor_character_id=updated.worker_character_id,
                    location_id=updated.location_id,
                    payload={"shift_id": updated.shift_id, "contract_id": updated.contract_id,
                             "status": updated.status.value},
                ))
                changed.append(updated)

        return self.list_shifts(world.world_id)

    def _schedule_for_contract(self, contract_id: str) -> WorkSchedule:
        contract = self.employment.get_contract(contract_id)
        if contract is None or contract.work_schedule is None:
            raise LaborError("Contract has no recurring work schedule.")
        return contract.work_schedule

    def list_shifts(
        self,
        world_id: str,
        worker_character_id: str | None = None,
        status: WorkShiftStatus | None = None,
    ) -> list[WorkShift]:
        query = "SELECT shift_json FROM work_shifts WHERE world_id = ?"
        params: list = [world_id]
        if worker_character_id is not None:
            query += " AND worker_character_id = ?"
            params.append(worker_character_id)
        if status is not None:
            query += " AND status = ?"
            params.append(status.value)
        query += " ORDER BY starts_at, shift_id"
        with self.store._connect() as connection:
            rows = connection.execute(query, params).fetchall()
        return [WorkShift.model_validate_json(row["shift_json"]) for row in rows]

    def get_shift(self, shift_id: str) -> WorkShift | None:
        with self.store._connect() as connection:
            row = connection.execute(
                "SELECT shift_json FROM work_shifts WHERE shift_id = ?", (shift_id,)
            ).fetchone()
        return None if row is None else WorkShift.model_validate_json(row["shift_json"])

    def validate_work(
        self,
        shift_id: str,
        contract_id: str,
        worker_character_id: str,
        started_at: datetime,
        duration_seconds: int,
    ) -> WorkShift:
        shift = self.get_shift(shift_id)
        if shift is None or shift.contract_id != contract_id or shift.worker_character_id != worker_character_id:
            raise LaborError("Work shift does not belong to this worker and contract.")
        if shift.status != WorkShiftStatus.ACTIVE:
            raise LaborError("Work shift is not active.")
        schedule = self._schedule_for_contract(contract_id)
        if shift.continuous_work_seconds + duration_seconds > schedule.max_continuous_work_seconds:
            raise LaborError("A qualifying break is required before more continuous work.")
        completion = started_at + timedelta(seconds=duration_seconds)
        if started_at < shift.clocked_in_at or completion > shift.overtime_ends_at:
            raise LaborError("Work session falls outside the active shift and permitted overtime.")
        if shift.worked_seconds + duration_seconds > schedule.duration_seconds + schedule.overtime_limit_seconds:
            raise LaborError("Work session exceeds the shift's maximum paid duration.")
        if shift.break_seconds > schedule.break_duration_seconds:
            raise LaborError("Shift break allowance has been exceeded.")
        return shift

    def validate_break(
        self, shift_id: str, worker_character_id: str, started_at: datetime, duration_seconds: int
    ) -> WorkShift:
        shift = self.get_shift(shift_id)
        if shift is None or shift.worker_character_id != worker_character_id:
            raise LaborError("Work shift does not belong to this worker.")
        if shift.status != WorkShiftStatus.ACTIVE:
            raise LaborError("A break requires an active work shift.")
        with self.store._connect() as connection:
            worker = self.employment._character(connection, shift.world_id, worker_character_id)
        if worker.body.location_id != shift.location_id:
            raise LaborError("Worker must be physically at the workplace to take a break.")
        schedule = self._schedule_for_contract(shift.contract_id)
        if shift.break_seconds + duration_seconds > schedule.break_duration_seconds:
            raise LaborError("Break duration exceeds the remaining scheduled break allowance.")
        if started_at + timedelta(seconds=duration_seconds) > shift.overtime_ends_at:
            raise LaborError("Break would extend beyond the shift's permitted end.")
        return shift

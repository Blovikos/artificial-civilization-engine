"""Evidence-based attendance accountability, not automatic punishment for illness.

Only pre-committed, employer-authorized local shifts have consequences.
There are no fines, clawbacks or wage creation. Decision and contract status
are committed in one SQLite transaction and auditable world events.
"""
from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime, timedelta

from app.domain.labor import EmploymentContract, EmploymentStatus, WorkShift, WorkShiftStatus
from app.domain.models import CharacterState, WorldEvent, EventType
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.employment import EmploymentEngine, LaborError


@dataclass(frozen=True)
class AttendanceResult:
    status: str
    unexcused_count: int
    terminated: bool


class LaborDiscipline:
    def __init__(self,store: SQLiteStore):
        self.store=store
        with store._connect() as c:
            c.execute("""CREATE TABLE IF NOT EXISTS labor_attendance_obligations(
                world_id TEXT NOT NULL,contract_id TEXT NOT NULL,
                local_day INTEGER NOT NULL,employer_id TEXT NOT NULL,
                issued_at TEXT NOT NULL, due_date TEXT,
                PRIMARY KEY(world_id,contract_id,local_day))""")
            columns={r['name'] for r in c.execute('PRAGMA table_info(labor_attendance_obligations)')}
            if 'due_date' not in columns:
                c.execute('ALTER TABLE labor_attendance_obligations ADD COLUMN due_date TEXT')
            c.execute("""CREATE TABLE IF NOT EXISTS labor_attendance_decisions(
                world_id TEXT NOT NULL,contract_id TEXT NOT NULL,
                local_day INTEGER NOT NULL,status TEXT NOT NULL,
                actor_id TEXT NOT NULL,decision_time TEXT NOT NULL,
                PRIMARY KEY(world_id,contract_id,local_day))""")

    @staticmethod
    def _contract(c,contract_id):
        row=c.execute("SELECT contract_json FROM employment_contracts WHERE contract_id=?",
                      (contract_id,)).fetchone()
        if row is None:
            raise LaborError("Employment contract does not exist.")
        return EmploymentContract.model_validate_json(row["contract_json"])

    def schedule(self,contract_id,employer_id,days,issued_at: datetime,*,day_origin: int=0):
        """Employer commits shift obligations in advance, never after a refusal."""
        if type(day_origin) is not int or day_origin<0:
            raise LaborError('Invalid calendar origin.')
        if not days or any(type(d) is not int or d<day_origin for d in days) or len(days)!=len(set(days)):
            raise LaborError("Shift calendar requires distinct nonnegative days.")
        with self.store._connect() as c:
            c.execute("BEGIN IMMEDIATE")
            contract=self._contract(c,contract_id)
            if contract.status!=EmploymentStatus.ACTIVE:
                raise LaborError("Cannot schedule an inactive employment contract.")
            if contract.employer_organization_id:
                EmploymentEngine._authorize_organization_employer(
                    c,contract.employer_organization_id,employer_id,contract.world_id)
            elif contract.employer_character_id!=employer_id:
                raise LaborError("Only employer can commit a shift calendar.")
            world_row=c.execute("SELECT state_json FROM world_snapshots WHERE world_id=?",
                                (contract.world_id,)).fetchone()
            if world_row is None:
                raise LaborError("Work calendar requires a saved world.")
            from app.domain.models import WorldState
            clock=WorldState.model_validate_json(world_row["state_json"]).simulation_time
            if issued_at!=clock:
                raise LaborError("Work calendar must be issued at the authoritative world time.")
            for day in days:
                due=(issued_at+timedelta(days=day-day_origin)).date().isoformat()
                c.execute("""INSERT OR IGNORE INTO labor_attendance_obligations
                    (world_id,contract_id,local_day,employer_id,issued_at,due_date)
                    VALUES(?,?,?,?,?,?)""",(contract.world_id,contract_id,day,employer_id,
                                             issued_at.isoformat(),due))
            return len(days)

    def record_absence(self,contract_id,worker_id,day,at: datetime,*, employer_available: bool=True):
        """Determine evidence-backed excuse; sanction only an unjustified refusal.

        One unexcused day -> warning; second -> final warning; third -> dismissal.
        Unsafe health, energy, hunger or involuntary displacement are excused.
        A cancelled/unavailable employer cannot accuse an absent worker.
        """
        if type(day) is not int or day<0:
            raise LaborError("Invalid attendance day.")
        with self.store._connect() as c:
            c.execute("BEGIN IMMEDIATE")
            contract=self._contract(c,contract_id)
            if contract.worker_character_id!=worker_id:
                raise LaborError("Only the contracted worker can be assessed.")
            old=c.execute("""SELECT status FROM labor_attendance_decisions
                WHERE world_id=? AND contract_id=? AND local_day=?""",
                (contract.world_id,contract_id,day)).fetchone()
            if old:
                count=c.execute("""SELECT COUNT(*) n FROM labor_attendance_decisions
                    WHERE world_id=? AND contract_id=? AND status IN ('warning','final_warning','dismissed')""",
                    (contract.world_id,contract_id)).fetchone()["n"]
                return AttendanceResult(old["status"],count,contract.status==EmploymentStatus.TERMINATED)
            if contract.status!=EmploymentStatus.ACTIVE:
                raise LaborError("Cannot penalize an inactive contract.")
            obligation=c.execute("""SELECT issued_at,due_date FROM labor_attendance_obligations
                WHERE world_id=? AND contract_id=? AND local_day=?""",
                (contract.world_id,contract_id,day)).fetchone()
            if obligation is None:
                raise LaborError("No pre-committed duty exists on this day.")
            worker=EmploymentEngine._character(c,contract.world_id,worker_id)
            opening=datetime.fromisoformat(obligation["issued_at"])
            scheduled_date=(datetime.fromisoformat(obligation['due_date']).date()
                if obligation['due_date'] else (opening+timedelta(days=day)).date())
            # Actual paid work supersedes any attempted accusation of a
            # no-show. It is illegal to discipline an already present worker.
            attended=False
            if c.execute("""SELECT 1 FROM sqlite_master WHERE type='table'
                AND name='work_records'""").fetchone():
                from app.domain.labor import WorkRecord
                rows=c.execute("""SELECT record_json FROM work_records
                    WHERE world_id=? AND contract_id=?""",
                    (contract.world_id,contract_id)).fetchall()
                attended=any(
                    record.worker_character_id==worker_id and
                    record.occurred_at.date()==scheduled_date and
                    record.duration_seconds>0
                    for row in rows
                    for record in [WorkRecord.model_validate_json(row["record_json"])]
                )
            if at.date()<scheduled_date:
                # Premature checks must never permanently immunize a future
                # absence: no persisted decision exists before the due day.
                return AttendanceResult("not_due",0,False)
            if attended:
                status="attended"
            elif at.isoformat()<=obligation["issued_at"]:
                status="insufficient_notice"
            elif not employer_available:
                status="employer_unavailable"
            elif (worker.body.health<0.35 or worker.body.energy<0.2 or
                  worker.body.hunger>0.9 or worker.body.location_id!=contract.location_id):
                status="excused"
            else:
                prior=c.execute("""SELECT COUNT(*) n FROM labor_attendance_decisions
                    WHERE world_id=? AND contract_id=? AND status IN ('warning','final_warning','dismissed')""",
                    (contract.world_id,contract_id)).fetchone()["n"]
                status=("warning" if prior==0 else "final_warning" if prior==1 else "dismissed")
            c.execute("""INSERT INTO labor_attendance_decisions
                VALUES(?,?,?,?,?,?)""",
                (contract.world_id,contract_id,day,status,worker_id,at.isoformat()))
            terminated=False
            if status=="dismissed":
                terminated=True
                changed=contract.model_copy(update={
                    "status":EmploymentStatus.TERMINATED,"terminated_at":at})
                c.execute("""UPDATE employment_contracts SET status=?,contract_json=?
                    WHERE contract_id=?""",
                    (EmploymentStatus.TERMINATED.value,changed.model_dump_json(),contract_id))
                EmploymentEngine._release_occupied_position(c,contract,at,self.store)
                if c.execute("""SELECT 1 FROM sqlite_master
                    WHERE type='table' AND name='work_shifts'""").fetchone():
                    rows=c.execute("""SELECT shift_json FROM work_shifts
                        WHERE contract_id=? AND status IN ('scheduled','active')""",
                        (contract_id,)).fetchall()
                    for row in rows:
                        shift=WorkShift.model_validate_json(row["shift_json"])
                        cancelled=shift.model_copy(update={
                            "status":WorkShiftStatus.CANCELLED,"clocked_out_at":at})
                        c.execute("""UPDATE work_shifts SET status=?,shift_json=?
                            WHERE shift_id=?""",
                            (WorkShiftStatus.CANCELLED.value,cancelled.model_dump_json(),shift.shift_id))
                self.store._insert_event(c,WorldEvent(
                    world_id=contract.world_id,event_type=EventType.EMPLOYMENT_TERMINATED,
                    occurred_at=at,actor_character_id=contract.employer_character_id,
                    location_id=contract.location_id,
                    payload={"contract_id":contract_id,"reason":"three_unexcused_absences"}))
            self.store._insert_event(c,WorldEvent(
                world_id=contract.world_id,event_type=EventType.LABOR_ATTENDANCE_RECORDED,
                occurred_at=at,actor_character_id=worker_id,location_id=worker.body.location_id,
                payload={"contract_id":contract_id,"local_day":day,"status":status,
                         "disciplinary":status in ("warning","final_warning","dismissed")}))
            count=c.execute("""SELECT COUNT(*) n FROM labor_attendance_decisions
                WHERE world_id=? AND contract_id=? AND status IN ('warning','final_warning','dismissed')""",
                (contract.world_id,contract_id)).fetchone()["n"]
            return AttendanceResult(status,count,terminated)

    def history(self,contract_id):
        with self.store._connect() as c:
            return [(r["local_day"],r["status"]) for r in c.execute(
                """SELECT local_day,status FROM labor_attendance_decisions
                   WHERE contract_id=? ORDER BY local_day""",(contract_id,)).fetchall()]

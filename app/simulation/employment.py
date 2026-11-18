"""Persistent employment, hiring, work accounting, and atomic payroll."""
from datetime import datetime, timedelta

from app.domain.economy import (
    EconomicAccount, EconomicAccountType, EconomicLedgerEntry, EconomicTransaction,
)
from app.domain.labor import (
    ApplicationStatus, EmploymentContract, EmploymentStatus,
    JobApplication, JobPosting, JobStatus, WorkRecord, WorkSchedule, WorkShift,
    WorkShiftStatus,
)
from app.domain.models import EventType, WorldEvent, WorldState, CharacterState
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.economy import EconomicEngine, EconomicError


class LaborError(ValueError):
    """A hiring, contract, or work request violates labor rules."""


class EmploymentEngine:
    """Scenario-created vacancies with voluntary applications and funded payroll."""

    def __init__(self, store: SQLiteStore, economy: EconomicEngine):
        self.store = store
        self.economy = economy
        self._initialize_schema()

    def _initialize_schema(self) -> None:
        with self.store._connect() as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS job_postings (
                    job_id TEXT PRIMARY KEY,
                    world_id TEXT NOT NULL,
                    location_id TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    job_json TEXT NOT NULL
                )
            """)
            connection.execute("""
                CREATE INDEX IF NOT EXISTS idx_jobs_local_status
                ON job_postings(world_id, location_id, status, created_at)
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS job_applications (
                    application_id TEXT PRIMARY KEY,
                    world_id TEXT NOT NULL,
                    job_id TEXT NOT NULL,
                    applicant_character_id TEXT NOT NULL,
                    status TEXT NOT NULL,
                    application_json TEXT NOT NULL,
                    UNIQUE(job_id, applicant_character_id)
                )
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS employment_contracts (
                    contract_id TEXT PRIMARY KEY,
                    world_id TEXT NOT NULL,
                    job_id TEXT NOT NULL,
                    employer_character_id TEXT NOT NULL,
                    worker_character_id TEXT NOT NULL,
                    status TEXT NOT NULL,
                    contract_json TEXT NOT NULL
                )
            """)
            connection.execute("""
                CREATE INDEX IF NOT EXISTS idx_contracts_worker_status
                ON employment_contracts(world_id, worker_character_id, status)
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS work_records (
                    work_record_id TEXT PRIMARY KEY,
                    world_id TEXT NOT NULL,
                    contract_id TEXT NOT NULL,
                    idempotency_key TEXT NOT NULL,
                    record_json TEXT NOT NULL,
                    UNIQUE(world_id, idempotency_key)
                )
            """)

    @staticmethod
    def _character(connection, world_id: str, character_id: str) -> CharacterState:
        row = connection.execute(
            "SELECT state_json FROM character_snapshots WHERE world_id = ? AND character_id = ?",
            (world_id, character_id),
        ).fetchone()
        if row is None:
            raise LaborError("Character must be persisted in this world.")
        return CharacterState.model_validate_json(row["state_json"])

    @staticmethod
    def _account(connection, account_id: str) -> EconomicAccount:
        row = connection.execute(
            "SELECT account_json FROM economic_accounts WHERE account_id = ?", (account_id,)
        ).fetchone()
        if row is None:
            raise LaborError("Required economic account does not exist.")
        return EconomicAccount.model_validate_json(row["account_json"])

    @staticmethod
    def _authorize_organization_employer(connection, organization_id: str, actor_id: str, world_id: str) -> None:
        from app.domain.organization import Organization, OrganizationMembership, OrganizationRole, OrganizationStatus
        row = connection.execute(
            "SELECT organization_json FROM organizations WHERE organization_id=? AND world_id=?",
            (organization_id, world_id),
        ).fetchone()
        if row is None or Organization.model_validate_json(row["organization_json"]).status != OrganizationStatus.ACTIVE:
            raise LaborError("Organization employer must be active in this world.")
        member = connection.execute(
            "SELECT membership_json FROM organization_memberships WHERE organization_id=? AND character_id=? AND left_at IS NULL",
            (organization_id, actor_id),
        ).fetchone()
        if member is None or OrganizationMembership.model_validate_json(member["membership_json"]).role not in {
            OrganizationRole.FOUNDER, OrganizationRole.MANAGER
        }:
            raise LaborError("Only an active organization manager can authorize employment.")

    def post_job(
        self, world: WorldState, employer_character_id: str, employer_account_id: str,
        title: str, hourly_wage_minor: int, currency: str, positions: int = 1,
        required_skills: dict[str, float] | None = None, description: str = "",
        work_schedule: WorkSchedule | None = None,
        employer_organization_id: str | None = None,
        workplace_location_id: str | None = None,
    ) -> JobPosting:
        if isinstance(hourly_wage_minor, bool) or not isinstance(hourly_wage_minor, int) or hourly_wage_minor <= 0:
            raise LaborError("Hourly wage must be a positive integer in minor currency units.")
        with self.store._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            employer = self._character(connection, world.world_id, employer_character_id)
            account = self._account(connection, employer_account_id)
            location_id = workplace_location_id if employer_organization_id else employer.body.location_id
            if location_id not in world.locations:
                raise LaborError("Employer must be at a valid world location.")
            if employer_organization_id is not None:
                self._authorize_organization_employer(connection, employer_organization_id, employer_character_id, world.world_id)
                if not connection.execute(
                    "SELECT 1 FROM organization_facilities WHERE organization_id=? AND location_id=? AND active=1",
                    (employer_organization_id, location_id),
                ).fetchone():
                    raise LaborError("Organization job must use an active facility.")
                expected_type, expected_owner = EconomicAccountType.ORGANIZATION, employer_organization_id
            else:
                expected_type, expected_owner = EconomicAccountType.CHARACTER, employer_character_id
                if workplace_location_id is not None:
                    raise LaborError("Personal postings cannot override the employer location.")
            if (account.world_id != world.world_id or account.account_type != expected_type
                    or account.owner_id != expected_owner or account.currency != currency):
                raise LaborError("Employer account does not match the authorized employer and currency.")
            job = JobPosting(
                world_id=world.world_id, employer_character_id=employer_character_id,
                employer_account_id=employer_account_id, employer_organization_id=employer_organization_id,
                location_id=location_id,
                title=title, description=description, currency=currency,
                hourly_wage_minor=hourly_wage_minor, positions=positions,
                required_skills=required_skills or {}, work_schedule=work_schedule,
            )
            connection.execute(
                "INSERT INTO job_postings VALUES (?, ?, ?, ?, ?, ?)",
                (job.job_id, job.world_id, job.location_id, job.status.value,
                 job.created_at.isoformat(), job.model_dump_json()),
            )
            self.store._insert_event(connection, WorldEvent(
                world_id=world.world_id, event_type=EventType.JOB_POSTED,
                occurred_at=job.created_at, actor_character_id=employer_character_id,
                location_id=location_id,
                payload={"job_id": job.job_id, "title": job.title,
                         "hourly_wage_minor": hourly_wage_minor, "currency": currency,
                         "positions": positions, "required_skills": job.required_skills,
                         "work_schedule": job.work_schedule.model_dump(mode="json") if job.work_schedule else None},
            ))
            return job

    def list_open_jobs(self, world_id: str, location_id: str | None = None) -> list[JobPosting]:
        query = "SELECT job_json FROM job_postings WHERE world_id = ? AND status = 'open'"
        params: list = [world_id]
        if location_id is not None:
            query += " AND location_id = ?"
            params.append(location_id)
        query += " ORDER BY created_at, job_id"
        with self.store._connect() as connection:
            rows = connection.execute(query, params).fetchall()
        return [JobPosting.model_validate_json(row["job_json"]) for row in rows]

    def get_job(self, job_id: str) -> JobPosting | None:
        with self.store._connect() as connection:
            row = connection.execute("SELECT job_json FROM job_postings WHERE job_id = ?", (job_id,)).fetchone()
        return None if row is None else JobPosting.model_validate_json(row["job_json"])

    def apply(self, world_id: str, applicant_character_id: str, job_id: str, occurred_at: datetime) -> JobApplication:
        with self.store._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT job_json FROM job_postings WHERE job_id = ? AND world_id = ?",
                (job_id, world_id),
            ).fetchone()
            if row is None:
                raise LaborError("Job posting does not exist in this world.")
            job = JobPosting.model_validate_json(row["job_json"])
            if job.status != JobStatus.OPEN:
                raise LaborError("Job posting is not open.")
            applicant = self._character(connection, world_id, applicant_character_id)
            if applicant_character_id == job.employer_character_id:
                raise LaborError("An employer cannot apply to their own job.")
            if applicant.body.location_id != job.location_id:
                raise LaborError("Applicant must be at the job's location to apply.")
            existing = connection.execute(
                "SELECT application_json FROM job_applications WHERE job_id = ? AND applicant_character_id = ?",
                (job_id, applicant_character_id),
            ).fetchone()
            if existing is not None:
                application = JobApplication.model_validate_json(existing["application_json"])
                if application.status == ApplicationStatus.PENDING:
                    return application
                raise LaborError("This character has already applied to this posting.")
            application = JobApplication(
                world_id=world_id, job_id=job_id,
                applicant_character_id=applicant_character_id, applied_at=occurred_at,
            )
            connection.execute(
                "INSERT INTO job_applications VALUES (?, ?, ?, ?, ?, ?)",
                (application.application_id, world_id, job_id, applicant_character_id,
                 application.status.value, application.model_dump_json()),
            )
            self.store._insert_event(connection, WorldEvent(
                world_id=world_id, event_type=EventType.JOB_APPLICATION_SUBMITTED,
                occurred_at=occurred_at, actor_character_id=applicant_character_id,
                location_id=job.location_id,
                payload={"job_id": job_id, "application_id": application.application_id},
            ))
            return application

    def get_application(self, application_id: str) -> JobApplication | None:
        with self.store._connect() as connection:
            row = connection.execute(
                "SELECT application_json FROM job_applications WHERE application_id = ?",
                (application_id,),
            ).fetchone()
        return None if row is None else JobApplication.model_validate_json(row["application_json"])

    def list_applications(
        self, job_id: str, status: ApplicationStatus | None = None,
    ) -> list[JobApplication]:
        query = "SELECT application_json FROM job_applications WHERE job_id = ?"
        params: list = [job_id]
        if status is not None:
            query += " AND status = ?"
            params.append(status.value)
        query += " ORDER BY rowid, application_id"
        with self.store._connect() as connection:
            rows = connection.execute(query, params).fetchall()
        return [JobApplication.model_validate_json(row["application_json"]) for row in rows]

    def decide_application(
        self, application_id: str, employer_character_id: str,
        accept: bool, occurred_at: datetime, response_note: str = "",
    ) -> EmploymentContract | JobApplication:
        with self.store._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            app_row = connection.execute(
                "SELECT application_json FROM job_applications WHERE application_id = ?",
                (application_id,),
            ).fetchone()
            if app_row is None:
                raise LaborError("Application does not exist.")
            application = JobApplication.model_validate_json(app_row["application_json"])
            if application.status != ApplicationStatus.PENDING:
                raise LaborError("Only pending applications can be decided.")
            job_row = connection.execute(
                "SELECT job_json FROM job_postings WHERE job_id = ?", (application.job_id,)
            ).fetchone()
            job = JobPosting.model_validate_json(job_row["job_json"])
            if job.employer_organization_id:
                self._authorize_organization_employer(connection, job.employer_organization_id, employer_character_id, job.world_id)
            elif job.employer_character_id != employer_character_id:
                raise LaborError("Only the posting employer can decide this application.")
            if not accept:
                declined = JobApplication.model_validate({
                    **application.model_dump(mode="python"),
                    "status": ApplicationStatus.DECLINED,
                    "resolved_at": occurred_at, "response_note": response_note,
                })
                connection.execute(
                    "UPDATE job_applications SET status = ?, application_json = ? WHERE application_id = ?",
                    (declined.status.value, declined.model_dump_json(), application_id),
                )
                self.store._insert_event(connection, WorldEvent(
                    world_id=job.world_id, event_type=EventType.JOB_APPLICATION_DECIDED,
                    occurred_at=occurred_at, actor_character_id=employer_character_id,
                    location_id=job.location_id,
                    payload={"application_id": application_id, "job_id": job.job_id, "decision": "declined"},
                ))
                return declined

            if job.status != JobStatus.OPEN or job.hired_count >= job.positions:
                raise LaborError("No position is available.")
            worker = self._character(connection, job.world_id, application.applicant_character_id)
            employer = self._character(connection, job.world_id, employer_character_id)
            employer_account = self._account(connection, job.employer_account_id)
            worker_wallet_row = connection.execute(
                """SELECT account_json FROM economic_accounts
                   WHERE world_id = ? AND account_type = 'character'
                   AND owner_id = ? AND currency = ?""",
                (job.world_id, worker.character_id, job.currency),
            ).fetchone()
            if worker_wallet_row is None:
                raise LaborError("Worker must have a wallet in the job currency before hiring.")
            worker_account = EconomicAccount.model_validate_json(worker_wallet_row["account_json"])
            if not job.employer_organization_id and employer.body.location_id != job.location_id:
                raise LaborError("Employer must be at the job location to hire.")
            if worker.body.location_id != job.location_id:
                raise LaborError("Worker must be at the job location when hired.")
            for skill, minimum in job.required_skills.items():
                if worker.skills.get(skill, 0.0) < minimum:
                    raise LaborError(f"Worker does not meet required skill: {skill}.")
            active = connection.execute(
                """SELECT 1 FROM employment_contracts
                   WHERE world_id = ? AND worker_character_id = ? AND status = 'active' AND job_id = ?""",
                (job.world_id, worker.character_id, job.job_id),
            ).fetchone()
            if active:
                raise LaborError("Worker already has an active contract for this job.")
            expected_type = EconomicAccountType.ORGANIZATION if job.employer_organization_id else EconomicAccountType.CHARACTER
            expected_owner = job.employer_organization_id or job.employer_character_id
            if employer_account.account_type != expected_type or employer_account.owner_id != expected_owner:
                raise LaborError("Employer account does not belong to the employer.")
            contract = EmploymentContract(
                world_id=job.world_id, job_id=job.job_id,
                employer_character_id=employer_character_id,
                employer_organization_id=job.employer_organization_id,
                worker_character_id=worker.character_id,
                employer_account_id=job.employer_account_id,
                worker_account_id=worker_account.account_id,
                location_id=job.location_id, currency=job.currency,
                hourly_wage_minor=job.hourly_wage_minor, started_at=occurred_at,
                work_schedule=job.work_schedule,
            )
            accepted = JobApplication.model_validate({
                **application.model_dump(mode="python"),
                "status": ApplicationStatus.ACCEPTED,
                "resolved_at": occurred_at, "response_note": response_note,
            })
            hired_count = job.hired_count + 1
            changed_job = JobPosting.model_validate({
                **job.model_dump(mode="python"),
                "hired_count": hired_count,
                "status": JobStatus.CLOSED if hired_count >= job.positions else JobStatus.OPEN,
            })
            connection.execute(
                "UPDATE job_applications SET status = ?, application_json = ? WHERE application_id = ?",
                (accepted.status.value, accepted.model_dump_json(), application_id),
            )
            connection.execute(
                "UPDATE job_postings SET status = ?, job_json = ? WHERE job_id = ?",
                (changed_job.status.value, changed_job.model_dump_json(), job.job_id),
            )
            connection.execute(
                "INSERT INTO employment_contracts VALUES (?, ?, ?, ?, ?, ?, ?)",
                (contract.contract_id, contract.world_id, contract.job_id,
                 contract.employer_character_id, contract.worker_character_id,
                 contract.status.value, contract.model_dump_json()),
            )
            if job.employer_organization_id:
                # A real accepted company contract is also the source of its
                # worker's production authorization. Without this, replacements
                # can be paid but cannot produce. Join atomically with hiring.
                from app.domain.organization import OrganizationMembership, OrganizationRole
                joined=connection.execute("""SELECT 1 FROM organization_memberships
                    WHERE organization_id=? AND character_id=? AND left_at IS NULL""",
                    (job.employer_organization_id,worker.character_id)).fetchone()
                if joined is None:
                    membership=OrganizationMembership(world_id=job.world_id,
                        organization_id=job.employer_organization_id,
                        character_id=worker.character_id,
                        role=OrganizationRole.WORKER,joined_at=occurred_at)
                    connection.execute("INSERT INTO organization_memberships VALUES(?,?,?,?,?,?)",
                        (membership.membership_id,job.world_id,job.employer_organization_id,
                         worker.character_id,None,membership.model_dump_json()))
                    self.store._insert_event(connection,WorldEvent(
                        world_id=job.world_id,event_type=EventType.ORGANIZATION_MEMBER_ADDED,
                        occurred_at=occurred_at,actor_character_id=employer_character_id,
                        location_id=job.location_id,
                        payload={"organization_id":job.employer_organization_id,
                                 "character_id":worker.character_id,"role":"worker"}))
            self.store._insert_event(connection, WorldEvent(
                world_id=job.world_id, event_type=EventType.EMPLOYMENT_STARTED,
                occurred_at=occurred_at, actor_character_id=employer_character_id,
                location_id=job.location_id,
                payload={"contract_id": contract.contract_id, "job_id": job.job_id,
                         "worker_character_id": worker.character_id,
                         "hourly_wage_minor": job.hourly_wage_minor, "currency": job.currency},
            ))
            return contract

    def get_contract(self, contract_id: str) -> EmploymentContract | None:
        with self.store._connect() as connection:
            row = connection.execute(
                "SELECT contract_json FROM employment_contracts WHERE contract_id = ?",
                (contract_id,),
            ).fetchone()
        return None if row is None else EmploymentContract.model_validate_json(row["contract_json"])

    def list_contracts(
        self, world_id: str, character_id: str | None = None,
        status: EmploymentStatus | None = None,
    ) -> list[EmploymentContract]:
        query = "SELECT contract_json FROM employment_contracts WHERE world_id = ?"
        params: list = [world_id]
        if character_id is not None:
            query += " AND (worker_character_id = ? OR employer_character_id = ?)"
            params.extend([character_id, character_id])
        if status is not None:
            query += " AND status = ?"
            params.append(status.value)
        query += " ORDER BY rowid"
        with self.store._connect() as connection:
            rows = connection.execute(query, params).fetchall()
        return [EmploymentContract.model_validate_json(row["contract_json"]) for row in rows]

    @staticmethod
    def _release_occupied_position(connection, contract: EmploymentContract, occurred_at: datetime, store: SQLiteStore) -> None:
        """Return exactly one active contract slot to its original public posting.

        Called only in the transaction changing ACTIVE -> TERMINATED. A manually
        retired position stays closed; a filled posting reopens to local applicants.
        """
        row=connection.execute("SELECT job_json FROM job_postings WHERE job_id=? AND world_id=?",
                               (contract.job_id,contract.world_id)).fetchone()
        if row is None:
            raise LaborError("Contract refers to a missing job posting.")
        job=JobPosting.model_validate_json(row["job_json"])
        if job.hired_count<=0:
            raise LaborError("Cannot release an already vacant job slot.")
        full_before=job.hired_count==job.positions
        reopened=job.status==JobStatus.CLOSED and full_before
        changed=job.model_copy(update={
            "hired_count":job.hired_count-1,
            "status":JobStatus.OPEN if reopened else job.status})
        connection.execute("UPDATE job_postings SET status=?,job_json=? WHERE job_id=?",
                           (changed.status.value,changed.model_dump_json(),changed.job_id))
        if reopened:
            # The vacancy is public, but why the previous contract ended is private.
            store._insert_event(connection,WorldEvent(
                world_id=job.world_id,event_type=EventType.JOB_VACANCY_REOPENED,
                occurred_at=occurred_at,actor_character_id=contract.employer_character_id,
                location_id=job.location_id,
                payload={"job_id":job.job_id,
                         "available_positions":job.positions-changed.hired_count}))

    def terminate(
        self, contract_id: str, actor_character_id: str, occurred_at: datetime,
    ) -> EmploymentContract:
        with self.store._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT contract_json FROM employment_contracts WHERE contract_id = ?",
                (contract_id,),
            ).fetchone()
            if row is None:
                raise LaborError("Employment contract does not exist.")
            contract = EmploymentContract.model_validate_json(row["contract_json"])
            if actor_character_id != contract.worker_character_id:
                if contract.employer_organization_id:
                    self._authorize_organization_employer(connection, contract.employer_organization_id, actor_character_id, contract.world_id)
                elif actor_character_id != contract.employer_character_id:
                    raise LaborError("Only the employer or worker can terminate this contract.")
            if contract.status != EmploymentStatus.ACTIVE:
                raise LaborError("Employment contract is not active.")
            terminated = EmploymentContract.model_validate({
                **contract.model_dump(mode="python"),
                "status": EmploymentStatus.TERMINATED, "terminated_at": occurred_at,
            })
            connection.execute(
                "UPDATE employment_contracts SET status = ?, contract_json = ? WHERE contract_id = ?",
                (terminated.status.value, terminated.model_dump_json(), contract_id),
            )
            self._release_occupied_position(connection,contract,occurred_at,self.store)
            shift_table = connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'work_shifts'"
            ).fetchone()
            if shift_table is not None:
                shift_rows = connection.execute(
                    "SELECT shift_json FROM work_shifts WHERE contract_id = ? AND status IN ('scheduled', 'active')",
                    (contract_id,),
                ).fetchall()
                for shift_row in shift_rows:
                    shift = WorkShift.model_validate_json(shift_row["shift_json"])
                    cancelled_shift = shift.model_copy(update={
                        "status": WorkShiftStatus.CANCELLED,
                        "clocked_out_at": occurred_at,
                    })
                    connection.execute(
                        "UPDATE work_shifts SET status = ?, shift_json = ? WHERE shift_id = ?",
                        (cancelled_shift.status.value, cancelled_shift.model_dump_json(), shift.shift_id),
                    )
                    self.store._insert_event(connection, WorldEvent(
                        world_id=contract.world_id, event_type=EventType.WORK_SHIFT_CANCELLED,
                        occurred_at=occurred_at, actor_character_id=actor_character_id,
                        location_id=contract.location_id,
                        payload={"shift_id": shift.shift_id, "contract_id": contract_id,
                                 "reason": "employment_terminated"},
                    ))
            self.store._insert_event(connection, WorldEvent(
                world_id=contract.world_id, event_type=EventType.EMPLOYMENT_TERMINATED,
                occurred_at=occurred_at, actor_character_id=actor_character_id,
                location_id=contract.location_id,
                payload={"contract_id": contract_id, "worker_character_id": contract.worker_character_id},
            ))
            return terminated

    def validate_work(
        self, contract_id: str, worker_character_id: str, duration_seconds: int,
        occurred_at: datetime, shift_id: str | None = None,
    ) -> None:
        """Preflight a work session; the commit path repeats every check under write lock."""
        if isinstance(duration_seconds, bool) or not isinstance(duration_seconds, int) or not 0 < duration_seconds <= 24 * 60 * 60:
            raise LaborError("Work duration must be an integer between 1 second and 24 hours.")
        with self.store._connect() as connection:
            row = connection.execute(
                "SELECT contract_json FROM employment_contracts WHERE contract_id = ?",
                (contract_id,),
            ).fetchone()
            if row is None:
                raise LaborError("Employment contract does not exist.")
            contract = EmploymentContract.model_validate_json(row["contract_json"])
            if contract.status != EmploymentStatus.ACTIVE or contract.worker_character_id != worker_character_id:
                raise LaborError("Worker does not hold an active contract.")
            if occurred_at < contract.started_at:
                raise LaborError("Work cannot be recorded before the contract started.")
            worker = self._character(connection, contract.world_id, worker_character_id)
            if worker.body.location_id != contract.location_id:
                raise LaborError("Worker must be physically at the contracted workplace.")
            employer_account = self._account(connection, contract.employer_account_id)
            worker_account = self._account(connection, contract.worker_account_id)
            if (
                employer_account.world_id != contract.world_id
                or employer_account.account_type != (EconomicAccountType.ORGANIZATION if contract.employer_organization_id else EconomicAccountType.CHARACTER)
                or employer_account.owner_id != (contract.employer_organization_id or contract.employer_character_id)
                or worker_account.world_id != contract.world_id
                or worker_account.account_type != EconomicAccountType.CHARACTER
                or worker_account.owner_id != contract.worker_character_id
                or employer_account.currency != contract.currency
                or worker_account.currency != contract.currency
            ):
                raise LaborError("Payroll accounts must belong to the contract participants and match its currency.")
            if employer_account.balance_minor < 0:
                raise LaborError("Employer account has an invalid negative balance.")
            if contract.work_schedule is not None:
                if shift_id is None:
                    raise LaborError("This contract requires an active scheduled shift.")
                from app.simulation.shifts import ShiftEngine
                from datetime import timedelta
                ShiftEngine(self.store, self).validate_work(
                    shift_id, contract_id, worker_character_id,
                    occurred_at - timedelta(seconds=duration_seconds), duration_seconds,
                )
            elif shift_id is not None:
                raise LaborError("An unscheduled contract cannot use a shift ID.")
            total_due = (
                contract.hourly_wage_minor * (contract.accrued_work_seconds + duration_seconds)
            ) // 3600
            wage_due = total_due - contract.paid_amount_minor
            if wage_due > 0 and employer_account.balance_minor < wage_due and not employer_account.allow_overdraft:
                raise EconomicError("Employer has insufficient funds for payroll.")

    def record_work(
        self, contract_id: str, worker_character_id: str, duration_seconds: int,
        occurred_at: datetime, idempotency_key: str, shift_id: str | None = None,
    ) -> WorkRecord:
        if not idempotency_key or len(idempotency_key) > 200:
            raise LaborError("A non-empty work idempotency key is required.")
        with self.store._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            return record_work_in_transaction(
                self.store, connection, contract_id, worker_character_id,
                duration_seconds, occurred_at, idempotency_key, shift_id,
            )

    def list_work_records(self, contract_id: str) -> list[WorkRecord]:
        with self.store._connect() as connection:
            rows = connection.execute(
                "SELECT record_json FROM work_records WHERE contract_id = ? ORDER BY rowid",
                (contract_id,),
            ).fetchall()
        return [WorkRecord.model_validate_json(row["record_json"]) for row in rows]

    @staticmethod
    def _world_for_contract(connection, contract_id: str) -> str:
        row = connection.execute(
            "SELECT world_id FROM employment_contracts WHERE contract_id = ?", (contract_id,)
        ).fetchone()
        if row is None:
            raise LaborError("Employment contract does not exist.")
        return row["world_id"]


def record_work_in_transaction(
    store: SQLiteStore, connection, contract_id: str, worker_character_id: str,
    duration_seconds: int, occurred_at: datetime, idempotency_key: str,
    shift_id: str | None = None,
    reservation_action_id: str | None = None,
    reservation_fingerprint: str | None = None,
) -> WorkRecord:
    """Apply work accounting and payroll inside a caller-owned transaction."""
    if isinstance(duration_seconds, bool) or not isinstance(duration_seconds, int) or not 0 < duration_seconds <= 24 * 60 * 60:
        raise LaborError("Work duration must be an integer between 1 second and 24 hours.")
    if not idempotency_key or len(idempotency_key) > 200:
        raise LaborError("A non-empty work idempotency key is required.")
    if reservation_action_id is not None and (
        reservation_action_id != idempotency_key or not reservation_fingerprint):
        raise LaborError("Reserved payroll must use the exact Core action identity and fingerprint.")
    engine = object.__new__(EmploymentEngine)
    engine.store = store
    if reservation_action_id is not None:
        # Settlement must recheck the SQL registry even if a valid claim was
        # created earlier. An intervening status/worker/world forgery cannot
        # turn the reserved money into payable wages.
        from app.simulation.economic_reservations import _signed_employment_contract
        _signed_employment_contract(
            connection, contract_id, engine._world_for_contract(connection, contract_id))
    existing = connection.execute(
        "SELECT record_json FROM work_records WHERE world_id = ? AND idempotency_key = ?",
        (engine._world_for_contract(connection, contract_id), idempotency_key),
    ).fetchone()
    if existing is not None:
        record = WorkRecord.model_validate_json(existing["record_json"])
        if record.contract_id != contract_id or record.worker_character_id != worker_character_id or record.duration_seconds != duration_seconds:
            raise LaborError("Work idempotency key was already used for a different session.")
        if reservation_action_id is not None:
            from app.simulation.economic_reservations import _receipt
            row=connection.execute("""SELECT * FROM economic_action_claims_v1
                WHERE world_id=? AND action_id=?""",
                (record.world_id,reservation_action_id)).fetchone()
            if (row is None or _receipt(row).fingerprint != reservation_fingerprint
                or _receipt(row).state != "consumed"
                or _receipt(row).amount_minor != record.wage_paid_minor):
                raise LaborError("Existing paid work has no matching consumed Core claim.")
        return record
    row = connection.execute(
        "SELECT contract_json FROM employment_contracts WHERE contract_id = ?", (contract_id,)
    ).fetchone()
    if row is None:
        raise LaborError("Employment contract does not exist.")
    contract = EmploymentContract.model_validate_json(row["contract_json"])
    if contract.status != EmploymentStatus.ACTIVE or contract.worker_character_id != worker_character_id:
        raise LaborError("Worker does not hold an active contract.")
    if occurred_at < contract.started_at:
        raise LaborError("Work cannot be recorded before the contract started.")
    shift = None
    if contract.work_schedule is not None:
        if shift_id is None:
            raise LaborError("This contract requires an active scheduled shift.")
        shift_row = connection.execute(
            "SELECT shift_json FROM work_shifts WHERE shift_id = ?", (shift_id,)
        ).fetchone()
        if shift_row is None:
            raise LaborError("Work shift does not exist.")
        shift = WorkShift.model_validate_json(shift_row["shift_json"])
        session_started_at = occurred_at - timedelta(seconds=duration_seconds)
        if (
            shift.contract_id != contract_id
            or shift.worker_character_id != worker_character_id
            or shift.status != WorkShiftStatus.ACTIVE
            or shift.clocked_in_at is None
            or session_started_at < shift.clocked_in_at
            or occurred_at > shift.overtime_ends_at
        ):
            raise LaborError("Work session does not fit the worker's active shift.")
        if shift.continuous_work_seconds + duration_seconds > contract.work_schedule.max_continuous_work_seconds:
            raise LaborError("A qualifying break is required before more continuous work.")
        if shift.break_seconds > contract.work_schedule.break_duration_seconds:
            raise LaborError("Shift break allowance has been exceeded.")
        if shift.worked_seconds + duration_seconds > (
            contract.work_schedule.duration_seconds + contract.work_schedule.overtime_limit_seconds
        ):
            raise LaborError("Work session exceeds the shift's maximum paid duration.")
    elif shift_id is not None:
        raise LaborError("An unscheduled contract cannot use a shift ID.")
    previous_records = connection.execute(
        "SELECT record_json FROM work_records WHERE contract_id = ?", (contract_id,)
    ).fetchall()
    if any(WorkRecord.model_validate_json(item["record_json"]).occurred_at > occurred_at for item in previous_records):
        raise LaborError("Work records must be recorded in chronological order.")
    worker = engine._character(connection, contract.world_id, worker_character_id)
    if worker.body.location_id != contract.location_id:
        raise LaborError("Worker must be physically at the contracted workplace.")
    employer_account = engine._account(connection, contract.employer_account_id)
    worker_account = engine._account(connection, contract.worker_account_id)
    if (
        employer_account.world_id != contract.world_id
        or employer_account.account_type != (EconomicAccountType.ORGANIZATION if contract.employer_organization_id else EconomicAccountType.CHARACTER)
        or employer_account.owner_id != (contract.employer_organization_id or contract.employer_character_id)
        or worker_account.world_id != contract.world_id
        or worker_account.account_type != EconomicAccountType.CHARACTER
        or worker_account.owner_id != contract.worker_character_id
        or employer_account.currency != contract.currency
        or worker_account.currency != contract.currency
    ):
        raise LaborError("Payroll accounts must belong to the contract participants and match its currency.")
    if employer_account.balance_minor < 0:
        raise LaborError("Employer account has an invalid negative balance.")
    total_seconds = contract.accrued_work_seconds + duration_seconds
    wage_due = (contract.hourly_wage_minor * total_seconds) // 3600 - contract.paid_amount_minor
    transaction = None
    if reservation_action_id is not None and wage_due <= 0:
        raise LaborError("Paid action reservation cannot settle zero-wage work.")
    if wage_due > 0:
        from app.simulation.economic_reservations import (
            available_cash_in_transaction, consume_cash_claim_in_transaction)
        if reservation_action_id is not None:
            consume_cash_claim_in_transaction(
                connection,world_id=contract.world_id,action_id=reservation_action_id,
                fingerprint=reservation_fingerprint,contract_id=contract_id,
                worker_id=worker_character_id,amount_minor=wage_due,occurred_at=occurred_at)
        elif (not employer_account.allow_overdraft and
              employer_account.balance_minor < wage_due):
            raise EconomicError("Employer has insufficient funds for payroll.")
        elif (not employer_account.allow_overdraft and
              available_cash_in_transaction(connection,contract.world_id,
                                            employer_account.account_id)<wage_due):
            raise EconomicError("Employer has insufficient unreserved funds for payroll.")
        transaction_key = f"payroll:{idempotency_key}"
        prior_tx = connection.execute(
            "SELECT 1 FROM economic_transactions WHERE world_id = ? AND idempotency_key = ?",
            (contract.world_id, transaction_key),
        ).fetchone()
        if prior_tx is not None:
            raise LaborError("Payroll transaction key already exists without its work record.")
        transaction = EconomicTransaction(
            world_id=contract.world_id, kind="wage_payment", currency=contract.currency,
            amount_minor=wage_due, debit_account_id=employer_account.account_id,
            credit_account_id=worker_account.account_id, reference_id=contract_id,
            idempotency_key=transaction_key, created_at=occurred_at,
        )
        employer_account.balance_minor -= wage_due
        worker_account.balance_minor += wage_due
        for account in (employer_account, worker_account):
            connection.execute(
                "UPDATE economic_accounts SET balance_minor = ?, account_json = ? WHERE account_id = ?",
                (account.balance_minor, account.model_dump_json(), account.account_id),
            )
        entries = [
            EconomicLedgerEntry(transaction_id=transaction.transaction_id, world_id=contract.world_id,
                account_id=employer_account.account_id, amount_minor=-wage_due,
                currency=contract.currency, occurred_at=occurred_at),
            EconomicLedgerEntry(transaction_id=transaction.transaction_id, world_id=contract.world_id,
                account_id=worker_account.account_id, amount_minor=wage_due,
                currency=contract.currency, occurred_at=occurred_at),
        ]
        connection.execute(
            "INSERT INTO economic_transactions VALUES (?, ?, ?, ?, ?)",
            (transaction.transaction_id, contract.world_id, transaction_key,
             occurred_at.isoformat(), transaction.model_dump_json()),
        )
        for entry in entries:
            connection.execute(
                """INSERT INTO economic_ledger_entries(
                    entry_id, transaction_id, world_id, account_id,
                    amount_minor, currency, entry_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (entry.entry_id, entry.transaction_id, entry.world_id, entry.account_id,
                 entry.amount_minor, entry.currency, entry.model_dump_json()),
            )
        store._insert_event(connection, WorldEvent(
            world_id=contract.world_id, event_type=EventType.WAGE_PAID,
            occurred_at=occurred_at, actor_character_id=contract.employer_character_id,
            location_id=contract.location_id,
            payload={"contract_id": contract_id, "worker_character_id": worker_character_id,
                     "transaction_id": transaction.transaction_id, "amount_minor": wage_due,
                     "currency": contract.currency},
        ))
    overtime_seconds = 0
    session_started_at = occurred_at - timedelta(seconds=duration_seconds)
    if shift is not None:
        overtime_start = max(session_started_at, shift.ends_at)
        overtime_seconds = max(0, int((occurred_at - overtime_start).total_seconds()))
    changed_contract = EmploymentContract.model_validate({
        **contract.model_dump(mode="python"),
        "accrued_work_seconds": total_seconds,
        "paid_amount_minor": contract.paid_amount_minor + wage_due,
    })
    record = WorkRecord(
        world_id=contract.world_id, contract_id=contract_id,
        worker_character_id=worker_character_id, location_id=contract.location_id,
        duration_seconds=duration_seconds, occurred_at=occurred_at,
        wage_paid_minor=wage_due,
        transaction_id=transaction.transaction_id if transaction else None,
        shift_id=shift_id, overtime_seconds=overtime_seconds,
        idempotency_key=idempotency_key,
    )
    connection.execute(
        "UPDATE employment_contracts SET contract_json = ? WHERE contract_id = ?",
        (changed_contract.model_dump_json(), contract_id),
    )
    connection.execute(
        "INSERT INTO work_records VALUES (?, ?, ?, ?, ?)",
        (record.work_record_id, record.world_id, record.contract_id,
         idempotency_key, record.model_dump_json()),
    )
    if shift is not None:
        changed_shift = shift.model_copy(update={
            "worked_seconds": shift.worked_seconds + duration_seconds,
            "continuous_work_seconds": shift.continuous_work_seconds + duration_seconds,
            "overtime_seconds": shift.overtime_seconds + overtime_seconds,
        })
        connection.execute(
            "UPDATE work_shifts SET shift_json = ? WHERE shift_id = ?",
            (changed_shift.model_dump_json(), shift.shift_id),
        )
    store._insert_event(connection, WorldEvent(
        world_id=contract.world_id, event_type=EventType.WORK_RECORDED,
        occurred_at=occurred_at, actor_character_id=worker_character_id,
        location_id=contract.location_id,
        payload={"contract_id": contract_id, "duration_seconds": duration_seconds,
                 "wage_paid_minor": wage_due, "currency": contract.currency,
                 "shift_id": shift_id, "overtime_seconds": overtime_seconds},
    ))
    return record


def record_break_in_transaction(
    store: SQLiteStore, connection, shift_id: str, worker_character_id: str,
    duration_seconds: int, started_at: datetime,
) -> None:
    """Record an unpaid break inside the enclosing simulation-step transaction."""
    if isinstance(duration_seconds, bool) or not isinstance(duration_seconds, int) or duration_seconds < 1:
        raise LaborError("Break duration must be a positive integer.")
    row = connection.execute(
        "SELECT shift_json FROM work_shifts WHERE shift_id = ?", (shift_id,)
    ).fetchone()
    if row is None:
        raise LaborError("Work shift does not exist.")
    shift = WorkShift.model_validate_json(row["shift_json"])
    contract_row = connection.execute(
        "SELECT contract_json FROM employment_contracts WHERE contract_id = ?",
        (shift.contract_id,),
    ).fetchone()
    if contract_row is None:
        raise LaborError("Employment contract does not exist.")
    contract = EmploymentContract.model_validate_json(contract_row["contract_json"])
    schedule = contract.work_schedule
    if schedule is None or shift.worker_character_id != worker_character_id:
        raise LaborError("Shift break does not belong to a scheduled worker.")
    if shift.status != WorkShiftStatus.ACTIVE or shift.clocked_in_at is None:
        raise LaborError("A break requires an active shift.")
    worker_row = connection.execute(
        "SELECT state_json FROM character_snapshots WHERE world_id = ? AND character_id = ?",
        (shift.world_id, worker_character_id),
    ).fetchone()
    if worker_row is None or CharacterState.model_validate_json(worker_row["state_json"]).body.location_id != shift.location_id:
        raise LaborError("Worker must be physically at the workplace to take a break.")
    if started_at < shift.clocked_in_at or started_at + timedelta(seconds=duration_seconds) > shift.overtime_ends_at:
        raise LaborError("Break falls outside the active shift.")
    if shift.break_seconds + duration_seconds > schedule.break_duration_seconds:
        raise LaborError("Break duration exceeds the remaining scheduled allowance.")
    reset_continuous = duration_seconds >= schedule.minimum_break_seconds
    changed = shift.model_copy(update={
        "break_seconds": shift.break_seconds + duration_seconds,
        "continuous_work_seconds": 0 if reset_continuous else shift.continuous_work_seconds,
    })
    connection.execute(
        "UPDATE work_shifts SET shift_json = ? WHERE shift_id = ?",
        (changed.model_dump_json(), shift_id),
    )
    store._insert_event(connection, WorldEvent(
        world_id=shift.world_id, event_type=EventType.WORK_BREAK_RECORDED,
        occurred_at=started_at + timedelta(seconds=duration_seconds),
        actor_character_id=worker_character_id, location_id=shift.location_id,
        payload={"shift_id": shift_id, "duration_seconds": duration_seconds,
                 "break_seconds_total": changed.break_seconds,
                 "continuous_work_reset": reset_continuous},
    ))

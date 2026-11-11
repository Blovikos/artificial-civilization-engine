from datetime import datetime, timezone

import pytest

from app.domain.labor import ApplicationStatus, EmploymentStatus, JobStatus
from app.domain.models import BodyState, CharacterState, Location, WorldState
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.economy import EconomicEngine, EconomicError
from app.simulation.employment import EmploymentEngine, LaborError


def setup_labor(tmp_path):
    store = SQLiteStore(tmp_path / "labor.sqlite3")
    store.initialize()
    now = datetime(2031, 5, 1, tzinfo=timezone.utc)
    world = WorldState(
        world_id="labor-world", name="Labor test", simulation_time=now,
        locations={"workshop": Location(location_id="workshop", name="Workshop")},
    )
    employer = CharacterState(
        character_id="employer", world_id=world.world_id, name="Employer",
        body=BodyState(location_id="workshop"),
    )
    worker = CharacterState(
        character_id="worker", world_id=world.world_id, name="Worker",
        body=BodyState(location_id="workshop"), skills={"craft": 0.8},
    )
    unskilled = CharacterState(
        character_id="unskilled", world_id=world.world_id, name="Unskilled",
        body=BodyState(location_id="workshop"),
    )
    for character in (employer, worker, unskilled):
        store.save_character(character)
    store.save_world(world)
    economy = EconomicEngine(store)
    employer_wallet = economy.create_wallet(world.world_id, employer.character_id, "RUB")
    worker_wallet = economy.create_wallet(world.world_id, worker.character_id, "RUB")
    unskilled_wallet = economy.create_wallet(world.world_id, unskilled.character_id, "RUB")
    system = economy.create_system_account(world.world_id, "scenario-funding", "RUB")
    economy.fund_wallet(system.account_id, employer_wallet.account_id, 100_000, "employer-fund", now)
    employment = EmploymentEngine(store, economy)
    return store, world, employer, worker, unskilled, economy, employment, employer_wallet, worker_wallet, unskilled_wallet, now


def create_job(employment, world, employer, employer_wallet, now, **kwargs):
    return employment.post_job(
        world, employer.character_id, employer_wallet.account_id,
        title="Workshop assistant", hourly_wage_minor=1200, currency="RUB",
        positions=kwargs.get("positions", 1),
        required_skills=kwargs.get("required_skills", {}),
        description="Help with workshop production",
    )


def hire_worker(employment, world, employer, worker, employer_wallet, now):
    job = create_job(employment, world, employer, employer_wallet, now, required_skills={"craft": 0.5})
    application = employment.apply(world.world_id, worker.character_id, job.job_id, now)
    contract = employment.decide_application(
        application.application_id, employer.character_id, True, now,
    )
    return job, application, contract


def test_job_posting_is_local_and_persisted(tmp_path):
    store, world, employer, worker, unskilled, economy, employment, employer_wallet, worker_wallet, unskilled_wallet, now = setup_labor(tmp_path)
    job = create_job(employment, world, employer, employer_wallet, now)

    assert job.location_id == "workshop"
    assert job.status == JobStatus.OPEN
    assert employment.get_job(job.job_id).hourly_wage_minor == 1200
    assert employment.list_open_jobs(world.world_id, "workshop")[0].job_id == job.job_id


def test_applicant_must_be_at_job_location(tmp_path):
    store, world, employer, worker, unskilled, economy, employment, employer_wallet, worker_wallet, unskilled_wallet, now = setup_labor(tmp_path)
    job = create_job(employment, world, employer, employer_wallet, now)
    worker.body.location_id = "somewhere"
    store.save_character(worker)

    with pytest.raises(LaborError, match="location"):
        employment.apply(world.world_id, worker.character_id, job.job_id, now)


def test_application_and_hiring_create_contract_atomically(tmp_path):
    store, world, employer, worker, unskilled, economy, employment, employer_wallet, worker_wallet, unskilled_wallet, now = setup_labor(tmp_path)
    job = create_job(employment, world, employer, employer_wallet, now, required_skills={"craft": 0.5})
    application = employment.apply(world.world_id, worker.character_id, job.job_id, now)
    assert employment.list_applications(job.job_id, ApplicationStatus.PENDING)[0].application_id == application.application_id
    contract = employment.decide_application(application.application_id, employer.character_id, True, now)

    assert employment.get_application(application.application_id).status == ApplicationStatus.ACCEPTED
    assert contract.worker_character_id == worker.character_id
    assert contract.status == EmploymentStatus.ACTIVE
    assert employment.get_job(job.job_id).status == JobStatus.CLOSED
    assert employment.list_contracts(world.world_id, worker.character_id)[0].contract_id == contract.contract_id


def test_employer_cannot_hire_applicant_without_required_skill(tmp_path):
    store, world, employer, worker, unskilled, economy, employment, employer_wallet, worker_wallet, unskilled_wallet, now = setup_labor(tmp_path)
    job = create_job(employment, world, employer, employer_wallet, now, required_skills={"craft": 0.5})
    application = employment.apply(world.world_id, unskilled.character_id, job.job_id, now)

    with pytest.raises(LaborError, match="skill"):
        employment.decide_application(application.application_id, employer.character_id, True, now)

    assert employment.get_job(job.job_id).hired_count == 0


def test_only_employer_can_decide_application(tmp_path):
    store, world, employer, worker, unskilled, economy, employment, employer_wallet, worker_wallet, unskilled_wallet, now = setup_labor(tmp_path)
    job = create_job(employment, world, employer, employer_wallet, now)
    application = employment.apply(world.world_id, worker.character_id, job.job_id, now)

    with pytest.raises(LaborError, match="employer"):
        employment.decide_application(application.application_id, worker.character_id, True, now)


def test_application_can_be_declined_without_creating_contract(tmp_path):
    store, world, employer, worker, unskilled, economy, employment, employer_wallet, worker_wallet, unskilled_wallet, now = setup_labor(tmp_path)
    job = create_job(employment, world, employer, employer_wallet, now)
    application = employment.apply(world.world_id, worker.character_id, job.job_id, now)
    declined = employment.decide_application(
        application.application_id, employer.character_id, False, now, "Position filled",
    )

    assert declined.status == ApplicationStatus.DECLINED
    assert employment.list_contracts(world.world_id) == []


def test_work_session_pays_wage_and_balances_ledger(tmp_path):
    store, world, employer, worker, unskilled, economy, employment, employer_wallet, worker_wallet, unskilled_wallet, now = setup_labor(tmp_path)
    job, application, contract = hire_worker(employment, world, employer, worker, employer_wallet, now)

    record = employment.record_work(contract.contract_id, worker.character_id, 3600, now, "shift-1")

    assert record.wage_paid_minor == 1200
    assert economy.get_account(employer_wallet.account_id).balance_minor == 98_800
    assert economy.get_account(worker_wallet.account_id).balance_minor == 1200
    ledger = economy.list_ledger(employer_wallet.account_id)
    assert sum(item.amount_minor for item in ledger) == 98_800
    assert employment.get_contract(contract.contract_id).accrued_work_seconds == 3600
    assert employment.list_work_records(contract.contract_id)[0].work_record_id == record.work_record_id


def test_fractional_hour_wages_accumulate_without_rounding_loss(tmp_path):
    store, world, employer, worker, unskilled, economy, employment, employer_wallet, worker_wallet, unskilled_wallet, now = setup_labor(tmp_path)
    job, application, contract = hire_worker(employment, world, employer, worker, employer_wallet, now)

    first = employment.record_work(contract.contract_id, worker.character_id, 1800, now, "half-1")
    second = employment.record_work(contract.contract_id, worker.character_id, 1800, now, "half-2")

    assert first.wage_paid_minor == 600
    assert second.wage_paid_minor == 600
    assert economy.get_account(worker_wallet.account_id).balance_minor == 1200


def test_insufficient_employer_funds_roll_back_work_and_payroll(tmp_path):
    store, world, employer, worker, unskilled, economy, employment, employer_wallet, worker_wallet, unskilled_wallet, now = setup_labor(tmp_path)
    job, application, contract = hire_worker(employment, world, employer, worker, employer_wallet, now)
    with store._connect() as connection:
        connection.execute(
            "UPDATE economic_accounts SET balance_minor = 100, account_json = ? WHERE account_id = ?",
            (economy.get_account(employer_wallet.account_id).model_copy(update={"balance_minor": 100}).model_dump_json(), employer_wallet.account_id),
        )

    with pytest.raises(EconomicError, match="insufficient"):
        employment.record_work(contract.contract_id, worker.character_id, 3600, now, "unfunded-shift")

    assert employment.get_contract(contract.contract_id).accrued_work_seconds == 0
    assert economy.get_account(worker_wallet.account_id).balance_minor == 0


def test_terminated_contract_cannot_record_work(tmp_path):
    store, world, employer, worker, unskilled, economy, employment, employer_wallet, worker_wallet, unskilled_wallet, now = setup_labor(tmp_path)
    job, application, contract = hire_worker(employment, world, employer, worker, employer_wallet, now)
    employment.terminate(contract.contract_id, worker.character_id, now)

    with pytest.raises(LaborError, match="active"):
        employment.record_work(contract.contract_id, worker.character_id, 3600, now, "after-end")


def test_worker_must_be_at_workplace_to_record_work(tmp_path):
    store, world, employer, worker, unskilled, economy, employment, employer_wallet, worker_wallet, unskilled_wallet, now = setup_labor(tmp_path)
    job, application, contract = hire_worker(employment, world, employer, worker, employer_wallet, now)
    worker.body.location_id = "elsewhere"
    store.save_character(worker)

    with pytest.raises(LaborError, match="physically"):
        employment.record_work(contract.contract_id, worker.character_id, 3600, now, "remote-shift")


def test_work_record_and_payroll_are_idempotent(tmp_path):
    store, world, employer, worker, unskilled, economy, employment, employer_wallet, worker_wallet, unskilled_wallet, now = setup_labor(tmp_path)
    job, application, contract = hire_worker(employment, world, employer, worker, employer_wallet, now)

    first = employment.record_work(contract.contract_id, worker.character_id, 3600, now, "replay-shift")
    replay = employment.record_work(contract.contract_id, worker.character_id, 3600, now, "replay-shift")

    assert replay.work_record_id == first.work_record_id
    assert economy.get_account(worker_wallet.account_id).balance_minor == 1200
    assert employment.get_contract(contract.contract_id).accrued_work_seconds == 3600


def test_job_positions_cannot_be_overfilled(tmp_path):
    store, world, employer, worker, unskilled, economy, employment, employer_wallet, worker_wallet, unskilled_wallet, now = setup_labor(tmp_path)
    job = create_job(employment, world, employer, employer_wallet, now, positions=1)
    first = employment.apply(world.world_id, worker.character_id, job.job_id, now)
    second = employment.apply(world.world_id, unskilled.character_id, job.job_id, now)
    employment.decide_application(first.application_id, employer.character_id, True, now)

    with pytest.raises(LaborError, match="available"):
        employment.decide_application(second.application_id, employer.character_id, True, now)

    assert employment.get_job(job.job_id).hired_count == 1

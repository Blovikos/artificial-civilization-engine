from datetime import datetime, timedelta, timezone

from app.domain.labor import EmploymentStatus
from app.domain.models import BodyState, CharacterState, Location, WorldState
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.economy import EconomicEngine
from app.simulation.employment import EmploymentEngine
from app.simulation.autonomous_labor import (
    AutonomousLaborScheduler, EmployerLaborDecision, WorkerLaborDecision,
)
from app.simulation.engine import SimulationEngine
from app.domain.models import ActionProposal
from app.simulation.world_scheduler import WorldSimulationScheduler


class ScriptedLaborProvider:
    def __init__(self, worker_decisions=None, employer_decisions=None):
        self.worker_decisions = list(worker_decisions or [])
        self.employer_decisions = list(employer_decisions or [])
        self.worker_requests = []
        self.employer_requests = []

    def decide_worker(self, request):
        self.worker_requests.append(request)
        if request.actor_id != "worker":
            return WorkerLaborDecision(action="no_action")
        return self.worker_decisions.pop(0) if self.worker_decisions else WorkerLaborDecision(action="no_action")

    def decide_employer(self, request):
        self.employer_requests.append(request)
        return self.employer_decisions.pop(0) if self.employer_decisions else EmployerLaborDecision(action="no_action")


def setup(tmp_path):
    store = SQLiteStore(tmp_path / "autonomous-labor.sqlite3")
    store.initialize()
    now = datetime(2032, 1, 1, tzinfo=timezone.utc)
    world = WorldState(
        world_id="labor-world", name="Labor world", simulation_time=now,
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
    for character in (employer, worker):
        store.save_character(character)
    store.save_world(world)
    economy = EconomicEngine(store)
    employer_wallet = economy.create_wallet(world.world_id, employer.character_id, "RUB")
    economy.create_wallet(world.world_id, worker.character_id, "RUB")
    system = economy.create_system_account(world.world_id, "scenario-funding", "RUB")
    economy.fund_wallet(system.account_id, employer_wallet.account_id, 100_000, "employer-funding", now)
    employment = EmploymentEngine(store, economy)
    job = employment.post_job(
        world, employer.character_id, employer_wallet.account_id,
        "Workshop assistant", 1200, "RUB", required_skills={"craft": 0.5},
    )
    return store, world, employer, worker, employment, job, now


def test_worker_autonomously_discovers_and_applies_to_local_job(tmp_path):
    store, world, employer, worker, employment, job, now = setup(tmp_path)
    provider = ScriptedLaborProvider(
        worker_decisions=[WorkerLaborDecision(action="apply", job_id=job.job_id)]
    )
    scheduler = AutonomousLaborScheduler(store, employment, provider)

    results = scheduler.run_cycle(world, [employer, worker])

    worker_result = next(item for item in results if item.character_id == "worker")
    assert worker_result.status == "applied"
    assert provider.worker_requests[-1].local_open_jobs[0].job_id == job.job_id
    assert employment.get_application(worker_result.result_id).applicant_character_id == "worker"


def test_employer_independently_accepts_a_present_qualified_applicant(tmp_path):
    store, world, employer, worker, employment, job, now = setup(tmp_path)
    application = employment.apply(world.world_id, worker.character_id, job.job_id, now)
    provider = ScriptedLaborProvider(
        employer_decisions=[EmployerLaborDecision(action="accept", application_id=application.application_id)]
    )
    scheduler = AutonomousLaborScheduler(store, employment, provider)

    results = scheduler.run_cycle(world, [employer, worker])

    hired = next(item for item in results if item.role == "employer" and item.character_id == "employer")
    assert hired.status == "hired"
    contract = employment.get_contract(hired.result_id)
    assert contract.worker_character_id == worker.character_id
    assert provider.employer_requests[0].candidates[0].skills == {"craft": 0.8}
    assert not hasattr(provider.employer_requests[0].candidates[0], "traits")


def test_worker_autonomously_records_work_and_receives_payroll(tmp_path):
    store, world, employer, worker, employment, job, now = setup(tmp_path)
    application = employment.apply(world.world_id, worker.character_id, job.job_id, now)
    contract = employment.decide_application(application.application_id, employer.character_id, True, now)
    provider = ScriptedLaborProvider(
        worker_decisions=[WorkerLaborDecision(
            action="work", contract_id=contract.contract_id, duration_seconds=1800,
        )]
    )
    engine = SimulationEngine(store, employment_engine=employment)
    scheduler = AutonomousLaborScheduler(store, employment, provider, simulation_engine=engine)

    results = scheduler.run_cycle(world, [employer, worker])

    result = next(item for item in results if item.character_id == "worker" and item.role == "worker")
    assert result.status == "worked"
    assert employment.get_contract(contract.contract_id).accrued_work_seconds == 1800
    assert economy_wallet(store, worker.character_id) == 600
    assert world.simulation_time == now + timedelta(seconds=1800)
    assert worker.body.energy < 1.0
    assert len(employment.list_work_records(contract.contract_id)) == 1


def economy_wallet(store, character_id):
    from app.domain.economy import EconomicAccount
    with store._connect() as connection:
        row = connection.execute(
            "SELECT account_json FROM economic_accounts WHERE owner_id = ? AND account_type = 'character'",
            (character_id,),
        ).fetchone()
    return EconomicAccount.model_validate_json(row["account_json"]).balance_minor


def test_worker_can_autonomously_quit_an_active_contract(tmp_path):
    store, world, employer, worker, employment, job, now = setup(tmp_path)
    application = employment.apply(world.world_id, worker.character_id, job.job_id, now)
    contract = employment.decide_application(application.application_id, employer.character_id, True, now)
    provider = ScriptedLaborProvider(
        worker_decisions=[WorkerLaborDecision(action="quit", contract_id=contract.contract_id)]
    )
    scheduler = AutonomousLaborScheduler(store, employment, provider)

    results = scheduler.run_cycle(world, [employer, worker])

    result = next(item for item in results if item.character_id == "worker" and item.role == "worker")
    assert result.status == "quit"
    assert employment.get_contract(contract.contract_id).status == EmploymentStatus.TERMINATED


def test_labor_scheduler_cooldown_persists_across_restart(tmp_path):
    store, world, employer, worker, employment, job, now = setup(tmp_path)
    provider = ScriptedLaborProvider()
    first = AutonomousLaborScheduler(store, employment, provider)
    assert first.run_cycle(world, [employer, worker])
    restarted = AutonomousLaborScheduler(store, employment, provider)
    assert all(item.status == "cooldown" for item in restarted.run_cycle(world, [employer, worker]))


def test_world_scheduler_can_run_autonomous_labor(tmp_path):
    store, world, employer, worker, employment, job, now = setup(tmp_path)
    provider = ScriptedLaborProvider(
        worker_decisions=[WorkerLaborDecision(action="apply", job_id=job.job_id)]
    )
    labor = AutonomousLaborScheduler(store, employment, provider)
    scheduler = WorldSimulationScheduler(SimulationEngine(store), labor_scheduler=labor)

    result = scheduler.run_tick(world, [employer, worker])

    assert result.labor_results
    assert any(item.status == "applied" for item in result.labor_results)


def test_work_action_advances_all_inhabitants_and_commits_payroll_atomically(tmp_path):
    store, world, employer, worker, employment, job, now = setup(tmp_path)
    application = employment.apply(world.world_id, worker.character_id, job.job_id, now)
    contract = employment.decide_application(application.application_id, employer.character_id, True, now)
    engine = SimulationEngine(store, employment_engine=employment)
    other_energy = employer.body.energy
    proposal = ActionProposal(
        world_id=world.world_id, actor_character_id=worker.character_id,
        action_type="work",
        parameters={"contract_id": contract.contract_id, "duration_seconds": 3600, "intensity": 0.8},
        proposed_at=now,
    )

    result = engine.step(world, worker, proposal=proposal, world_characters=[employer, worker])

    assert result.result.accepted
    assert world.simulation_time == now + timedelta(hours=1)
    assert world.simulation_tick == 1
    assert employment.get_contract(contract.contract_id).accrued_work_seconds == 3600
    assert economy_wallet(store, worker.character_id) == 1200
    assert employer.body.age_days > 18 * 365
    assert employer.body.energy < other_energy


def test_unfunded_work_is_rejected_without_advancing_world_time_or_payroll(tmp_path):
    store, world, employer, worker, employment, job, now = setup(tmp_path)
    application = employment.apply(world.world_id, worker.character_id, job.job_id, now)
    contract = employment.decide_application(application.application_id, employer.character_id, True, now)
    with store._connect() as connection:
        from app.domain.economy import EconomicAccount
        row = connection.execute(
            "SELECT account_json FROM economic_accounts WHERE owner_id = ? AND account_type = 'character'",
            (employer.character_id,),
        ).fetchone()
        account = EconomicAccount.model_validate_json(row["account_json"])
        account.balance_minor = 0
        connection.execute(
            "UPDATE economic_accounts SET balance_minor = 0, account_json = ? WHERE account_id = ?",
            (account.model_dump_json(), account.account_id),
        )
    engine = SimulationEngine(store, employment_engine=employment)
    proposal = ActionProposal(
        world_id=world.world_id, actor_character_id=worker.character_id,
        action_type="work",
        parameters={"contract_id": contract.contract_id, "duration_seconds": 3600},
        proposed_at=now,
    )

    result = engine.step(world, worker, proposal=proposal, world_characters=[employer, worker])

    assert not result.result.accepted
    assert result.result.failure_code == "work_not_permitted"
    assert world.simulation_time == now + timedelta(seconds=world.tick_duration_seconds)
    assert employment.get_contract(contract.contract_id).accrued_work_seconds == 0
    assert economy_wallet(store, worker.character_id) == 0
    assert employment.list_work_records(contract.contract_id) == []


def test_work_action_replay_does_not_duplicate_payroll_or_elapsed_time(tmp_path):
    store, world, employer, worker, employment, job, now = setup(tmp_path)
    application = employment.apply(world.world_id, worker.character_id, job.job_id, now)
    contract = employment.decide_application(application.application_id, employer.character_id, True, now)
    engine = SimulationEngine(store, employment_engine=employment)
    proposal = ActionProposal(
        world_id=world.world_id, actor_character_id=worker.character_id,
        action_type="work",
        parameters={"contract_id": contract.contract_id, "duration_seconds": 1800},
        proposed_at=now,
    )

    first = engine.step(world, worker, proposal=proposal, world_characters=[employer, worker])
    replay = engine.step(world, worker, proposal=proposal, world_characters=[employer, worker])

    assert first.result.accepted and replay.result.accepted
    assert world.simulation_time == now + timedelta(minutes=30)
    assert employment.get_contract(contract.contract_id).accrued_work_seconds == 1800
    assert economy_wallet(store, worker.character_id) == 600
    assert len(employment.list_work_records(contract.contract_id)) == 1


def test_employer_review_is_not_suppressed_by_worker_cooldown(tmp_path):
    store, world, employer, worker, employment, job, now = setup(tmp_path)
    provider = ScriptedLaborProvider(
        worker_decisions=[WorkerLaborDecision(action="no_action")],
        employer_decisions=[EmployerLaborDecision(action="accept")],
    )
    scheduler = AutonomousLaborScheduler(store, employment, provider)
    scheduler.run_cycle(world, [employer, worker])
    application = employment.apply(world.world_id, worker.character_id, job.job_id, now + timedelta(minutes=1))
    provider.employer_decisions = [EmployerLaborDecision(action="accept", application_id=application.application_id)]
    world.simulation_time = now + timedelta(minutes=1)

    results = scheduler.run_cycle(world, [employer, worker])

    assert any(item.role == "worker" and item.status == "cooldown" for item in results)
    assert any(item.role == "employer" and item.status == "hired" for item in results)

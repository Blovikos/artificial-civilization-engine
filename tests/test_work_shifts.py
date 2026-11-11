from datetime import datetime, timedelta, timezone

from app.domain.labor import EmploymentStatus, WorkSchedule, WorkShiftStatus
from app.domain.models import ActionProposal, BodyState, CharacterState, Location, WorldState
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.economy import EconomicEngine
from app.simulation.employment import EmploymentEngine
from app.simulation.engine import SimulationEngine
from app.simulation.shifts import ShiftEngine


def setup_scheduled(tmp_path, *, employer_funds=100_000, worker_location="workshop"):
    store = SQLiteStore(tmp_path / "work-shifts.sqlite3")
    store.initialize()
    # 2032-01-01 is Thursday; the schedule below runs on weekdays[3].
    now = datetime(2032, 1, 1, 9, 0, tzinfo=timezone.utc)
    world = WorldState(
        world_id="shift-world", name="Shift world", simulation_time=now,
        locations={
            "workshop": Location(location_id="workshop", name="Workshop"),
            "home": Location(location_id="home", name="Home"),
        },
    )
    employer = CharacterState(
        character_id="employer", world_id=world.world_id, name="Employer",
        body=BodyState(location_id="workshop"),
    )
    worker = CharacterState(
        character_id="worker", world_id=world.world_id, name="Worker",
        body=BodyState(location_id="workshop"), skills={"craft": 0.8},
    )
    for person in (employer, worker):
        store.save_character(person)
    store.save_world(world)
    economy = EconomicEngine(store)
    employer_wallet = economy.create_wallet(world.world_id, employer.character_id, "RUB")
    economy.create_wallet(world.world_id, worker.character_id, "RUB")
    system = economy.create_system_account(world.world_id, "shift-funding", "RUB")
    economy.fund_wallet(system.account_id, employer_wallet.account_id, employer_funds, "seed-employer", now)
    employment = EmploymentEngine(store, economy)
    schedule = WorkSchedule(
        weekdays=[3], start_seconds_of_day=9 * 3600,
        duration_seconds=8 * 3600, break_duration_seconds=3600,
        minimum_break_seconds=900, max_continuous_work_seconds=4 * 3600,
        overtime_limit_seconds=2 * 3600, grace_period_seconds=900,
    )
    job = employment.post_job(
        world, employer.character_id, employer_wallet.account_id,
        "Workshop operator", 1200, "RUB",
        required_skills={"craft": 0.5}, work_schedule=schedule,
    )
    application = employment.apply(world.world_id, worker.character_id, job.job_id, now)
    contract = employment.decide_application(application.application_id, employer.character_id, True, now)
    if worker_location != "workshop":
        worker.body.location_id = worker_location
        store.save_character(worker)
    shifts = ShiftEngine(store, employment)
    return store, world, employer, worker, economy, employment, contract, shifts, now


def run_action(engine, world, worker, characters, action, parameters):
    proposal = ActionProposal(
        world_id=world.world_id, actor_character_id=worker.character_id,
        action_type=action, parameters=parameters, proposed_at=world.simulation_time,
    )
    return engine.step(world, worker, proposal=proposal, world_characters=characters)


def test_recurring_schedule_materializes_and_clocks_in_present_worker(tmp_path):
    store, world, employer, worker, economy, employment, contract, shifts, now = setup_scheduled(tmp_path)

    result = shifts.advance_world(world, [employer, worker])

    active = [item for item in result if item.status == WorkShiftStatus.ACTIVE]
    assert len(active) == 1
    assert active[0].worker_character_id == worker.character_id
    assert active[0].clocked_in_at == now
    assert active[0].ends_at == now + timedelta(hours=9)
    assert active[0].overtime_ends_at == now + timedelta(hours=11)


def test_worker_completes_shift_with_required_break_and_atomic_payroll(tmp_path):
    store, world, employer, worker, economy, employment, contract, shifts, now = setup_scheduled(tmp_path)
    shift = next(item for item in shifts.advance_world(world, [employer, worker]) if item.status == WorkShiftStatus.ACTIVE)
    engine = SimulationEngine(store, employment_engine=employment, shift_engine=shifts)

    first = run_action(engine, world, worker, [employer, worker], "work", {
        "contract_id": contract.contract_id, "shift_id": shift.shift_id,
        "duration_seconds": 4 * 3600, "intensity": 0.6,
    })
    assert first.result.accepted
    after_first = shifts.get_shift(shift.shift_id)
    assert after_first.worked_seconds == 4 * 3600
    assert after_first.continuous_work_seconds == 4 * 3600

    rest = run_action(engine, world, worker, [employer, worker], "work_break", {
        "shift_id": shift.shift_id, "duration_seconds": 900,
    })
    assert rest.result.accepted
    after_break = shifts.get_shift(shift.shift_id)
    assert after_break.break_seconds == 900
    assert after_break.continuous_work_seconds == 0

    second = run_action(engine, world, worker, [employer, worker], "work", {
        "contract_id": contract.contract_id, "shift_id": shift.shift_id,
        "duration_seconds": 4 * 3600, "intensity": 0.6,
    })
    assert second.result.accepted
    final_shift = shifts.get_shift(shift.shift_id)
    assert final_shift.worked_seconds == 8 * 3600
    assert final_shift.break_seconds == 900
    assert final_shift.overtime_seconds == 0
    assert employment.get_contract(contract.contract_id).accrued_work_seconds == 8 * 3600
    assert economy.get_account(contract.worker_account_id).balance_minor == 9600
    assert world.simulation_time == now + timedelta(hours=8, minutes=15)
    assert worker.body.energy < 1.0


def test_continuous_work_limit_requires_a_qualifying_break(tmp_path):
    store, world, employer, worker, economy, employment, contract, shifts, now = setup_scheduled(tmp_path)
    shift = next(item for item in shifts.advance_world(world, [employer, worker]) if item.status == WorkShiftStatus.ACTIVE)
    engine = SimulationEngine(store, employment_engine=employment, shift_engine=shifts)
    result = run_action(engine, world, worker, [employer, worker], "work", {
        "contract_id": contract.contract_id, "shift_id": shift.shift_id,
        "duration_seconds": 4 * 3600 + 1,
    })
    assert not result.result.accepted
    assert result.result.failure_code == "work_not_permitted"
    assert shifts.get_shift(shift.shift_id).worked_seconds == 0
    assert employment.get_contract(contract.contract_id).accrued_work_seconds == 0


def test_shift_missed_when_worker_is_not_present_during_grace_period(tmp_path):
    store, world, employer, worker, economy, employment, contract, shifts, now = setup_scheduled(
        tmp_path, worker_location="home"
    )
    world.simulation_time = now + timedelta(minutes=16)

    result = shifts.advance_world(world, [employer, worker])

    missed = [item for item in result if item.status == WorkShiftStatus.MISSED]
    assert len(missed) == 1
    assert missed[0].clocked_in_at is None


def test_break_allowance_is_enforced_and_break_is_unpaid(tmp_path):
    store, world, employer, worker, economy, employment, contract, shifts, now = setup_scheduled(tmp_path)
    shift = next(item for item in shifts.advance_world(world, [employer, worker]) if item.status == WorkShiftStatus.ACTIVE)
    engine = SimulationEngine(store, employment_engine=employment, shift_engine=shifts)
    first = run_action(engine, world, worker, [employer, worker], "work_break", {
        "shift_id": shift.shift_id, "duration_seconds": 3600,
    })
    assert first.result.accepted
    second = run_action(engine, world, worker, [employer, worker], "work_break", {
        "shift_id": shift.shift_id, "duration_seconds": 1,
    })
    assert not second.result.accepted
    assert shifts.get_shift(shift.shift_id).break_seconds == 3600
    assert economy.get_account(contract.worker_account_id).balance_minor == 0


def test_shift_overtime_is_bounded_and_recorded(tmp_path):
    store, world, employer, worker, economy, employment, contract, shifts, now = setup_scheduled(tmp_path)
    shift = next(item for item in shifts.advance_world(world, [employer, worker]) if item.status == WorkShiftStatus.ACTIVE)
    engine = SimulationEngine(store, employment_engine=employment, shift_engine=shifts)
    first = run_action(engine, world, worker, [employer, worker], "work", {
        "contract_id": contract.contract_id, "shift_id": shift.shift_id,
        "duration_seconds": 4 * 3600,
    })
    assert first.result.accepted
    short_break = run_action(engine, world, worker, [employer, worker], "work_break", {
        "shift_id": shift.shift_id, "duration_seconds": 900,
    })
    assert short_break.result.accepted
    second = run_action(engine, world, worker, [employer, worker], "work", {
        "contract_id": contract.contract_id, "shift_id": shift.shift_id,
        "duration_seconds": 4 * 3600,
    })
    assert second.result.accepted
    rest = run_action(engine, world, worker, [employer, worker], "work_break", {
        "shift_id": shift.shift_id, "duration_seconds": 2700,
    })
    assert rest.result.accepted
    overtime = run_action(engine, world, worker, [employer, worker], "work", {
        "contract_id": contract.contract_id, "shift_id": shift.shift_id,
        "duration_seconds": 3600,
    })
    assert overtime.result.accepted
    assert shifts.get_shift(shift.shift_id).overtime_seconds == 3600
    assert shifts.get_shift(shift.shift_id).worked_seconds == 9 * 3600
    records = employment.list_work_records(contract.contract_id)
    assert records[-1].shift_id == shift.shift_id
    assert records[-1].overtime_seconds == 3600


def test_scheduled_contract_cannot_record_work_without_shift(tmp_path):
    store, world, employer, worker, economy, employment, contract, shifts, now = setup_scheduled(tmp_path)
    try:
        employment.record_work(contract.contract_id, worker.character_id, 3600, now, "missing-shift")
    except ValueError as exc:
        assert "requires an active scheduled shift" in str(exc)
    else:
        raise AssertionError("Scheduled contract accepted unscheduled work")


class ScheduledLaborProvider:
    def __init__(self, contract_id):
        self.contract_id = contract_id
        self.worker_requests = []

    def decide_worker(self, request):
        self.worker_requests.append(request)
        if request.actor_id == "worker" and request.active_shifts:
            return {
                "action": "work", "contract_id": self.contract_id,
                "shift_id": request.active_shifts[0].shift_id,
                "duration_seconds": 3600, "intensity": 0.4,
            }
        return {"action": "no_action"}

    def decide_employer(self, request):
        return {"action": "no_action"}


def test_autonomous_worker_uses_active_shift_through_world_scheduler(tmp_path):
    from app.simulation.autonomous_labor import AutonomousLaborScheduler
    from app.simulation.world_scheduler import WorldSimulationScheduler

    store, world, employer, worker, economy, employment, contract, shifts, now = setup_scheduled(tmp_path)
    provider = ScheduledLaborProvider(contract.contract_id)
    labor = AutonomousLaborScheduler(store, employment, provider)
    scheduler = WorldSimulationScheduler(SimulationEngine(store), labor_scheduler=labor)

    result = scheduler.run_tick(world, [employer, worker])

    assert any(item.status == "worked" for item in result.labor_results)
    assert provider.worker_requests[-1].active_shifts
    assert employment.get_contract(contract.contract_id).accrued_work_seconds == 3600
    assert world.simulation_time == now + timedelta(hours=1, minutes=1)


def test_terminating_contract_cancels_all_pending_and_active_shifts(tmp_path):
    store, world, employer, worker, economy, employment, contract, shifts, now = setup_scheduled(tmp_path)
    generated = shifts.advance_world(world, [employer, worker])
    assert any(item.status == WorkShiftStatus.ACTIVE for item in generated)
    assert any(item.status == WorkShiftStatus.SCHEDULED for item in generated)

    employment.terminate(contract.contract_id, worker.character_id, now + timedelta(minutes=1))

    current = shifts.list_shifts(world.world_id, worker.character_id)
    assert current
    assert all(item.status == WorkShiftStatus.CANCELLED for item in current)
    assert all(item.clocked_out_at == now + timedelta(minutes=1) for item in current)

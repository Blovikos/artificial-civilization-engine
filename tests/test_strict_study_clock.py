"""#129: fail-closed persisted UTC horizon; no phantom time/body debits."""
import json
from datetime import timedelta

import pytest

from app.domain.models import WorldState
from app.experiments.strict_study_clock import (
    DAY_SECONDS, STUDY_START_UTC, StrictStudyClock, StudyClockBlocked,
)
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.engine import SimulationEngine
from test_timed_harvest_gateway import _proposal, _setup


def _case(tmp_path):
    names = tuple(f"resident-{i:03d}" for i in range(12))
    store, world, people, authority = _setup(tmp_path, people=names)
    world.simulation_time = STUDY_START_UTC
    store.save_world(world)
    return store, world, people, authority


def _code(exc, expected):
    assert exc.value.code == expected


def test_strict_gate_rejects_unearned_day_and_never_modifies_world_or_bodies(tmp_path):
    store, world, people, _ = _case(tmp_path)
    evidence = tmp_path / "strict.json"
    gate = StrictStudyClock(store, world.world_id, evidence_path=evidence)
    opening = gate.checkpoint(0, "start", world)
    prior = [store.load_character(p.character_id).body.model_dump_json() for p in people]
    with pytest.raises(StudyClockBlocked) as failed:
        gate.require_fully_charged_day(0, 0, world)
    _code(failed, "unearned_physiology")
    assert store.load_world(world.world_id).simulation_time == STUDY_START_UTC
    assert [store.load_character(p.character_id).body.model_dump_json() for p in people] == prior
    receipt = json.loads(evidence.read_text())
    assert receipt["blocked"]["code"] == "unearned_physiology"
    assert receipt["certified"] is False
    assert receipt["checkpoints"][0]["frame"]["elapsed_seconds"] == 0
    assert opening.population_ids == [p.character_id for p in people]


def test_cross_day_and_exclusive_final_horizon_refuse_without_writes(tmp_path):
    store, world, _, _ = _case(tmp_path)
    gate = StrictStudyClock(store, world.world_id)
    world.simulation_time += timedelta(seconds=DAY_SECONDS - 30)
    store.save_world(world)
    before = gate.read(world)
    with pytest.raises(StudyClockBlocked) as failed:
        gate.preflight_seconds(0, 60, world)
    _code(failed, "cross_day_action")
    assert gate.read(world) == before
    # The next proposed action would extend past 2035-01-31T00:00Z.
    world.simulation_time = STUDY_START_UTC + timedelta(days=30, seconds=-30)
    store.save_world(world)
    before = gate.read(world)
    gate = StrictStudyClock(store, world.world_id)
    with pytest.raises(StudyClockBlocked) as failed:
        gate.preflight_seconds(29, 60, world)
    _code(failed, "horizon_overflow")
    assert gate.read(world) == before


@pytest.mark.parametrize("delta,day,phase,code", [
    (0, 0, "end", "missing_authoritative_time"),
    (DAY_SECONDS * 2, 1, "start", "late_or_overflow"),
    (DAY_SECONDS * 30 + 1, 29, "end", "late_or_overflow"),
])
def test_day_boundaries_reject_missing_late_and_overflow(tmp_path, delta, day, phase, code):
    store, world, _, _ = _case(tmp_path)
    world.simulation_time += timedelta(seconds=delta)
    store.save_world(world)
    gate = StrictStudyClock(store, world.world_id)
    with pytest.raises(StudyClockBlocked) as failed:
        gate.checkpoint(day, phase, world)
    _code(failed, code)
    assert store.load_world(world.world_id) == world


@pytest.mark.parametrize("corruption", ["missing", "foreign", "stale"])
def test_stale_or_partial_population_never_claims_day(tmp_path, corruption):
    store, world, people, _ = _case(tmp_path)
    gate = StrictStudyClock(store, world.world_id)
    if corruption == "stale":
        world.simulation_time += timedelta(seconds=60)
        code = "stale_world"
    elif corruption == "missing":
        with store._connect() as c:
            c.execute("DELETE FROM character_snapshots WHERE character_id=?",
                      (people[-1].character_id,))
        code = "population_mismatch"
    else:
        foreign = people[-1].model_copy(deep=True)
        foreign.world_id = "other-world"
        with store._connect() as c:
            c.execute(
                "UPDATE character_snapshots SET world_id=?,state_json=? WHERE character_id=?",
                ("other-world", foreign.model_dump_json(), foreign.character_id),
            )
        code = "population_mismatch"
    with pytest.raises(StudyClockBlocked) as failed:
        gate.checkpoint(0, "start", world)
    _code(failed, code)


def test_restart_receipt_reentry_and_missing_observer_receipt_fail_closed(tmp_path):
    store, world, _, _ = _case(tmp_path)
    path = tmp_path / "evidence.json"
    first = StrictStudyClock(store, world.world_id, evidence_path=path)
    opening = first.checkpoint(0, "start", world)
    restarted = StrictStudyClock(SQLiteStore(store.database_path), world.world_id,
                                 evidence_path=path)
    assert restarted.checkpoint(0, "start", world) == opening
    assert len(restarted.checkpoints) == 1  # observer replay cannot double day credit
    # Crash after an authoritative commit but before observer acknowledgment.
    world.simulation_time += timedelta(seconds=60)
    store.save_world(world)
    with pytest.raises(StudyClockBlocked) as failed:
        StrictStudyClock(store, world.world_id, evidence_path=path)
    _code(failed, "receipt_gap")


def test_restarted_observer_rejects_forged_day_receipt(tmp_path):
    store, world, _, _ = _case(tmp_path)
    path = tmp_path / "evidence.json"
    StrictStudyClock(store, world.world_id, evidence_path=path).checkpoint(
        0, "start", world,
    )
    receipt = json.loads(path.read_text())
    receipt["checkpoints"][0]["day"] = 29
    path.write_text(json.dumps(receipt))
    with pytest.raises(StudyClockBlocked) as failed:
        StrictStudyClock(store, world.world_id, evidence_path=path)
    _code(failed, "untrusted_receipt")


def test_engine_commit_and_exact_duplicate_leave_12_persisted_bodies_and_clock_consistent(tmp_path):
    store, world, people, authority = _case(tmp_path)
    gate = StrictStudyClock(store, world.world_id)
    before = gate.read(world)
    original_bodies = [p.body.model_dump_json() for p in people]
    original_ages = {p.character_id: p.body.age_days for p in people}
    action = _proposal(action_id="strict-harvest", actor=people[0].character_id)
    step = SimulationEngine(store, timed_harvest_authority=authority).step(
        world, people[0], action, world_characters=people,
    )
    assert step.result.accepted
    committed = gate.read(world)
    assert committed.elapsed_seconds - before.elapsed_seconds == 7200
    assert world.simulation_tick == 1
    assert len(committed.population_ids) == 12
    assert all(
        committed.body_age_days[cid] - old == pytest.approx(7200 / 86400)
        for cid, old in original_ages.items()
    )
    assert all(store.load_character(p.character_id).body.model_dump_json() != initial
               for p, initial in zip(people, original_bodies))
    old_events = len(store.list_events(world.world_id))
    reloaded_world = store.load_world(world.world_id)
    reloaded_people = [store.load_character(p.character_id) for p in people]
    replay = SimulationEngine(SQLiteStore(store.database_path),
                              timed_harvest_authority=authority).step(
        reloaded_world, reloaded_people[0], action, world_characters=reloaded_people,
    )
    assert replay.result == step.result
    assert gate.read(reloaded_world) == committed
    assert len(store.list_events(world.world_id)) == old_events
    with pytest.raises(StudyClockBlocked) as failed:
        gate.checkpoint(0, "end", reloaded_world)
    _code(failed, "missing_authoritative_time")


def test_sqlite_rollback_and_core_commit_fault_do_not_create_clock_or_body_time(tmp_path):
    store, world, people, authority = _case(tmp_path)
    gate = StrictStudyClock(store, world.world_id)
    before = gate.read(world)
    with store._connect() as c:
        c.execute("BEGIN IMMEDIATE")
        forged = world.model_copy(deep=True)
        forged.simulation_time += timedelta(days=30)
        c.execute("UPDATE world_snapshots SET state_json=? WHERE world_id=?",
                  (forged.model_dump_json(), world.world_id))
        c.rollback()
    assert gate.read(world) == before
    authority.fail_after_debit = True
    with pytest.raises(RuntimeError, match="Injected failure"):
        SimulationEngine(store, timed_harvest_authority=authority).step(
            world, people[0],
            _proposal(action_id="strict-fault", actor=people[0].character_id),
            world_characters=people,
        )
    assert gate.read(world) == before


def test_strict_runner_cannot_claim_thirty_days_with_legacy_daily_labels(tmp_path):
    from app.experiments.renewable_economy import renewable_trial
    from test_twelve_resident_food_market import study_options

    opts = study_options(12) | {
        "days": 30, "timed_harvest_fee_minor": 20,
        "harvest_reserve_batches": 4, "strict_persisted_clock": True,
    }
    output = tmp_path / "blocked"
    with pytest.raises(StudyClockBlocked) as failed:
        renewable_trial(output=output, **opts)
    assert failed.value.code in (
        "unearned_physiology", "cross_day_action", "horizon_overflow",
        "missing_authoritative_time", "late_or_overflow",
    )
    proof = json.loads((output / "strict-clock-audit.json").read_text())
    assert proof["certified"] is False
    assert proof["blocked"]["code"] == failed.value.code
    assert proof["checkpoints"][0]["frame"]["elapsed_seconds"] == 0
    assert (output / "renewable-report.json").exists() is False


def test_strict_opt_in_rejects_legacy_fixture_before_any_file(tmp_path):
    from app.experiments.renewable_economy import renewable_trial
    output = tmp_path / "wrong"
    with pytest.raises(ValueError, match="Strict persisted-clock"):
        renewable_trial(output=output, days=30, strict_persisted_clock=True)
    assert not output.exists()

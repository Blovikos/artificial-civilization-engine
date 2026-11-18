"""#129: fail-closed persisted UTC horizon; no phantom time/body debits."""
import json
from datetime import timedelta, timezone, datetime

import pytest

from app.domain.models import EventType, WorldEvent, WorldState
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


def test_rejects_wrong_epoch_without_receipt_or_clock_mutation(tmp_path):
    store, world, people, _ = _case(tmp_path)
    before = store.load_world(world.world_id)
    for wrong in (STUDY_START_UTC + timedelta(days=1),
                  datetime(2034, 12, 31, 23, 59, tzinfo=timezone.utc), None):
        with pytest.raises(ValueError, match="start|epoch"):
            StrictStudyClock(store, world.world_id,
                             evidence_path=tmp_path / "not-created.json", start=wrong)
    assert not (tmp_path / "not-created.json").exists()
    assert store.load_world(world.world_id) == before
    assert all(store.load_character(p.character_id) == p for p in people)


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


def test_v2_receipt_seals_early_checkpoint_frames_and_event_history(tmp_path):
    store, world, _, _ = _case(tmp_path)
    # An initial persisted event provides a non-empty authoritative prefix.
    event = WorldEvent(
        world_id=world.world_id, event_type=EventType.WORLD_CREATED,
        occurred_at=world.simulation_time, payload={"kind": "fixture"},
    )
    store.append_event(event)
    path = tmp_path / "history.json"
    clock = StrictStudyClock(store, world.world_id, evidence_path=path)
    clock.checkpoint(0, "start", world)
    # Test-only persisted boundary construction, not an experiment advancement.
    world.simulation_time += timedelta(days=1)
    store.save_world(world)
    clock.checkpoint(0, "end", world)
    first = json.loads(path.read_text())
    assert first["protocol"] == "ace-strict-persisted-clock-v2"
    assert first["checkpoints"][0]["frame"]["events_count"] == 1
    assert first["checkpoints"][1]["chain_sha256"] != first["checkpoints"][0]["chain_sha256"]

    forged = json.loads(path.read_text())
    forged["checkpoints"][0]["frame"]["body_sha256"] = "0" * 64
    path.write_text(json.dumps(forged))
    with pytest.raises(StudyClockBlocked) as exc:
        StrictStudyClock(store, world.world_id, evidence_path=path)
    _code(exc, "untrusted_receipt")

    path.write_text(json.dumps(first))
    with store._connect() as conn:
        conn.execute("UPDATE world_events SET event_json=? WHERE event_id=?",
                     ('{"tampered":true}', event.event_id))
    with pytest.raises(StudyClockBlocked) as exc:
        StrictStudyClock(store, world.world_id, evidence_path=path)
    _code(exc, "untrusted_receipt")


def test_restarted_observer_does_not_upgrade_v1_receipt(tmp_path):
    store, world, _, _ = _case(tmp_path)
    path = tmp_path / "legacy.json"
    StrictStudyClock(store, world.world_id, evidence_path=path).checkpoint(0, "start", world)
    legacy = json.loads(path.read_text())
    legacy["protocol"] = "ace-strict-persisted-clock-v1"
    path.write_text(json.dumps(legacy))
    with pytest.raises(StudyClockBlocked) as exc:
        StrictStudyClock(store, world.world_id, evidence_path=path)
    _code(exc, "untrusted_receipt")
    assert json.loads(path.read_text()) == legacy


def test_v3_rejects_incompatible_rejection_tick_without_charging_anyone(tmp_path):
    store, world, people, _ = _case(tmp_path)
    # This negative fixture explicitly models the legacy 12-ticks/day trial;
    # the common Core harvest fixture correctly has a 60-second tick.
    world.tick_duration_seconds = 7200
    store.save_world(world)
    before = StrictStudyClock(store, world.world_id).read(world)
    path = tmp_path / "tick.json"
    clock = StrictStudyClock(store, world.world_id, evidence_path=path)
    clock.checkpoint(0, "start", world)
    with pytest.raises(StudyClockBlocked) as exc:
        clock.require_rejection_tick_contract(world)
    _code(exc, "rejection_tick_mismatch")
    assert StrictStudyClock(store, world.world_id).read(world) == before
    assert json.loads(path.read_text())["certified"] is False
    assert all(store.load_character(p.character_id) == p for p in people)


def test_v3_compatible_rejection_tick_is_read_only(tmp_path):
    store, world, people, _ = _case(tmp_path)
    before = StrictStudyClock(store, world.world_id).read(world)
    assert world.tick_duration_seconds == 60
    StrictStudyClock(store, world.world_id).require_rejection_tick_contract(world)
    assert StrictStudyClock(store, world.world_id).read(world) == before
    assert all(store.load_character(p.character_id) == p for p in people)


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
        "rejection_tick_mismatch",
    )
    proof = json.loads((output / "strict-clock-audit.json").read_text())
    assert proof["certified"] is False
    assert proof["blocked"]["code"] == failed.value.code
    assert proof["checkpoints"][0]["frame"]["elapsed_seconds"] == 0
    if failed.value.code == "rejection_tick_mismatch":
        # Legacy 7200s tick must stop before any synthetic 60s denial.
        assert SQLiteStore(output / "renewable.sqlite3").load_world(
            proof["world_id"]
        ).simulation_time == STUDY_START_UTC
    assert (output / "renewable-report.json").exists() is False


def test_strict_opt_in_rejects_legacy_fixture_before_any_file(tmp_path):
    from app.experiments.renewable_economy import renewable_trial
    output = tmp_path / "wrong"
    with pytest.raises(ValueError, match="Strict persisted-clock"):
        renewable_trial(output=output, days=30, strict_persisted_clock=True)
    assert not output.exists()

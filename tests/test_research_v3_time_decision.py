"""Issue #137: pre-approval Core invariants, not an implementation of idle time.

The accepted-duration stub verifies Core's single shared duration contract;
Biology PR #133 owns production q=1..6 physics and its coefficients.
"""
from datetime import timedelta
from types import SimpleNamespace

import pytest

from app.domain.models import BodyState, CharacterState, EventType
from app.experiments.paid_timed_harvest import VoluntaryPaidHarvestScheduler
from app.experiments.strict_study_clock import (
    DAY_SECONDS, STUDY_START_UTC, StrictStudyClock, StudyClockBlocked,
)
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.engine import SimulationEngine
from app.simulation.individual_economic_agency import HarvestChoice
from test_strict_study_clock import _case
from test_timed_harvest_gateway import _amounts, _proposal, _setup
from test_timed_renewable_harvest import _case as _renewable_case


def _bodies(store, people):
    return {p.character_id: store.load_character(p.character_id).body.model_dump_json()
            for p in people}


def test_no_committed_action_means_no_earned_day_or_implicit_rejection(tmp_path):
    store, world, people, _ = _case(tmp_path)
    before = StrictStudyClock(store, world.world_id).read(world)
    previous_bodies = _bodies(store, people)
    previous_actions = _amounts(store)
    # A scheduler label or absent proposal is not a Core.step call or 60s denial.
    for _ in range(30):
        assert StrictStudyClock(store, world.world_id).read(world) == before
    with pytest.raises(StudyClockBlocked) as exc:
        StrictStudyClock(store, world.world_id).checkpoint(0, "end", world)
    assert exc.value.code == "missing_authoritative_time"
    assert store.load_world(world.world_id) == world
    assert _bodies(store, people) == previous_bodies
    assert _amounts(store) == previous_actions
    assert not store.list_events(world.world_id)


def test_voluntary_manager_decline_has_no_fake_harvest_denial_or_time(tmp_path):
    store, world, people, _, seller, _, facility, _, nature, source = (
        _renewable_case(tmp_path)
    )
    # Ensure the negative is on a whole twelve-body world, not a one-person proxy.
    for index in range(12 - len(people)):
        person = CharacterState(
            character_id=f"extra-quiet-{index:02d}",
            world_id=world.world_id,
            name=f"Quiet resident {index}",
            body=BodyState(location_id="town"),
        )
        people.append(person)
        store.save_character(person)
    assert len(people) == 12
    before_world = store.load_world(world.world_id)
    before_bodies = _bodies(store, people)
    before_events = store.list_events(world.world_id)
    before_stock = nature.get_source(source.source_id).available_quantity

    class Decline:
        calls = 0

        def decide(self, opportunity):
            self.calls += 1
            return HarvestChoice(quantity=0, reason="No voluntary offer.")

    policy = Decline()
    scheduler = VoluntaryPaidHarvestScheduler(store, fee_minor=20, provider=policy)
    job = SimpleNamespace(
        manager_id="seller", worker_id="buyer",
        organization_id=seller.organization_id,
        facility_id=facility.facility_id,
        contract_id="unused-because-manager-declines",
    )
    outcome = scheduler.run(world, job, source.source_id, 0,
                            desired_local_quantity=12)
    assert outcome.manager_declined is True
    assert not outcome.accepted and not outcome.domain_rejected
    assert outcome.harvested == outcome.wage_minor == 0
    assert policy.calls == 1
    assert store.load_world(world.world_id) == before_world
    assert _bodies(store, people) == before_bodies
    assert store.list_events(world.world_id) == before_events
    assert nature.get_source(source.source_id).available_quantity == before_stock
    assert not any(e.event_type == EventType.ACTION_REJECTED
                   for e in store.list_events(world.world_id))


def test_fresh_valid_denial_commits_exactly_60_seconds_for_twelve(tmp_path):
    store, world, people, authority = _case(tmp_path)
    authority.denied = True
    original = {p.character_id: p.body.model_copy(deep=True) for p in people}
    before = StrictStudyClock(store, world.world_id).read(world)
    action = _proposal(action_id="v3-valid-denial", actor=people[0].character_id)
    engine = SimulationEngine(store, timed_harvest_authority=authority)
    result = engine.step(world, people[0], action, world_characters=people)
    after = StrictStudyClock(store, world.world_id).read(world)
    assert not result.result.accepted
    assert result.result.failure_code == "harvest_preflight_rejected"
    assert result.result.completed_at == STUDY_START_UTC + timedelta(seconds=60)
    assert after.elapsed_seconds - before.elapsed_seconds == 60
    assert world.simulation_tick == 1
    assert _amounts(store) == (4, 0, 0, 1)
    for person in people:
        prior = original[person.character_id]
        body = person.body
        hours = 60 / 3600
        assert body.age_days == pytest.approx(prior.age_days + 60 / DAY_SECONDS)
        assert body.hunger == pytest.approx(prior.hunger + 0.03 * hours)
        assert body.thirst == pytest.approx(prior.thirst + 0.05 * hours)
        assert body.energy == pytest.approx(prior.energy - 0.02 * hours)
        assert store.load_character(person.character_id).body == body
    old_bodies = _bodies(store, people)
    old_events = store.list_events(world.world_id)
    restarted = SQLiteStore(store.database_path)
    snapshot_world = restarted.load_world(world.world_id)
    snapshot_people = [restarted.load_character(p.character_id) for p in people]
    replay = SimulationEngine(restarted, timed_harvest_authority=authority).step(
        snapshot_world, snapshot_people[0], action,
        world_characters=snapshot_people,
    )
    assert replay.result == result.result and replay.events == []
    assert snapshot_world.simulation_time == world.simulation_time
    assert _bodies(restarted, snapshot_people) == old_bodies
    assert store.list_events(world.world_id) == old_events
    with pytest.raises(ValueError, match="changed"):
        SimulationEngine(restarted, timed_harvest_authority=authority).step(
            snapshot_world, snapshot_people[0],
            _proposal(action_id="v3-valid-denial",
                      actor=people[0].character_id, quantity=1),
            world_characters=snapshot_people,
        )


@pytest.mark.parametrize("quantity", [1, 6])
def test_authorized_duration_is_600q_once_for_twelve_with_restart(tmp_path, quantity):
    names = tuple(f"resident-{i:03d}" for i in range(12))
    store, world, people, authority = _setup(
        tmp_path, people=names, quantity=quantity,
    )
    world.simulation_time = STUDY_START_UTC
    store.save_world(world)
    # The stub models a trusted domain-provided duration; it is NOT the
    # production Biology 600s/unit rule, which is frozen by Biology #133.
    authority.duration = 600 * quantity
    before = StrictStudyClock(store, world.world_id).read(world)
    StrictStudyClock(store, world.world_id).preflight_seconds(
        0, 600 * quantity, world,
    )
    prior = {p.character_id: p.body.model_copy(deep=True) for p in people}
    action = _proposal(action_id=f"v3-accepted-q{quantity}",
                       actor=people[0].character_id, quantity=quantity)
    step = SimulationEngine(store, timed_harvest_authority=authority).step(
        world, people[0], action, world_characters=people,
    )
    assert step.result.accepted
    after = StrictStudyClock(store, world.world_id).read(world)
    assert after.elapsed_seconds - before.elapsed_seconds == 600 * quantity
    assert world.simulation_tick == 1
    assert _amounts(store) == (0, quantity, 1, 1)
    for person in people:
        old = prior[person.character_id]
        hours = quantity / 6
        assert person.body.age_days == pytest.approx(
            old.age_days + (600 * quantity) / DAY_SECONDS,
        )
        assert person.body.hunger == pytest.approx(old.hunger + 0.03 * hours)
        assert person.body.thirst == pytest.approx(old.thirst + 0.05 * hours)
        assert person.body.energy == pytest.approx(old.energy - 0.02 * hours)
        assert store.load_character(person.character_id).body == person.body
    reopened = SQLiteStore(store.database_path)
    saved_world = reopened.load_world(world.world_id)
    saved_people = [reopened.load_character(p.character_id) for p in people]
    before_replay = StrictStudyClock(reopened, world.world_id).read(saved_world)
    replay = SimulationEngine(reopened, timed_harvest_authority=authority).step(
        saved_world, saved_people[0], action, world_characters=saved_people,
    )
    assert replay.result == step.result and replay.events == []
    assert StrictStudyClock(reopened, world.world_id).read(saved_world) == before_replay
    assert _amounts(reopened) == (0, quantity, 1, 1)


def test_incomplete_rejected_population_fails_without_60_second_credit(tmp_path):
    store, world, people, authority = _case(tmp_path)
    authority.denied = True
    before = StrictStudyClock(store, world.world_id).read(world)
    prior_bodies = _bodies(store, people)
    with pytest.raises(ValueError, match="Population changed"):
        SimulationEngine(store, timed_harvest_authority=authority).step(
            world, people[0], _proposal(action_id="v3-partial-denial",
                                         actor=people[0].character_id),
            world_characters=people[:-1],
        )
    assert StrictStudyClock(store, world.world_id).read(world) == before
    assert _bodies(store, people) == prior_bodies
    assert _amounts(store) == (4, 0, 0, 0)
    assert store.get_action_result("v3-partial-denial") is None

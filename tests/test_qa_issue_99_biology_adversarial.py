"""Independent adversarial acceptance gates for #99 against stacked Core/Biology.

Intentionally includes red acceptance tests for specific unresolved contracts.
Do not xfail/skip, weaken assertions, or alter domain mechanics to satisfy them.
Requires the Biology #106 branch because timed renewable authority is not on main.
"""
import sqlite3
from datetime import timedelta

import pytest

from app.domain.models import BodyState, CharacterState
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.engine import SimulationEngine
from test_timed_renewable_harvest import _case, _journal_counts, _proposal, _run


def test_a5_missing_authority_rejection_has_no_harvest_clock_or_body_charge(tmp_path):
    """Research #101 A5: a denied request is not an accepted physical action.

    Independently assert the 3600s/0.10 intervention is not silently replaced
    by a normal paid or physiological tick when the authority is missing.
    If generic rejected actions intentionally cost 60s, the owners must resolve
    the conflicting preregistered A5 contract before treating it as an arm.
    """
    store, world, people, _, seller, _, facility, _, natural, source = _case(tmp_path)
    start = world.simulation_time
    before = [p.body.model_dump_json() for p in people]
    response = SimulationEngine(store).step(
        world, people[0],
        _proposal(world, source, seller, facility, action_id="qa-a5-rejected"),
        world_characters=people,
    )
    assert response.result.accepted is False
    assert response.result.failure_code == "harvest_authority_missing"
    assert natural.get_source(source.source_id).available_quantity == 5
    assert _journal_counts(store, source) == (0, 0)
    assert world.simulation_time == start, "A5 rejection advanced the shared clock"
    assert [p.body.model_dump_json() for p in people] == before, (
        "A5 rejection modified the inhabitants' physiology"
    )


def test_corrupted_regeneration_day_index_is_rejected_before_material_credit(tmp_path):
    """A same-count and same-sum forgery must not validate a missing day-0 event.

    This models silent persistence/journal corruption, not an actor with SQL
    permissions. A genuine day-0 checkpoint is removed and replaced by a
    future-day checkpoint with exactly the same generated quantity.
    """
    store, world, people, _, seller, _, facility, _, natural, source = _case(tmp_path)
    with store._connect() as connection:
        connection.execute(
            "UPDATE renewable_regeneration SET day=999 "
            "WHERE source_id=? AND day=0",
            (source.source_id,),
        )
        replacement = connection.execute(
            "SELECT day, generated_quantity FROM renewable_regeneration "
            "WHERE source_id=?", (source.source_id,),
        ).fetchall()
    assert [(r["day"], r["generated_quantity"]) for r in replacement] == [(999, 0)]
    before = natural.get_source(source.source_id).available_quantity
    result = _run(
        store, world, people,
        _proposal(world, source, seller, facility, action_id="qa-forged-checkpoint"),
    )
    assert result.result.accepted is False, (
        "Non-contiguous future regeneration checkpoint falsely authorized harvest"
    )
    assert natural.get_source(source.source_id).available_quantity == before
    assert _journal_counts(store, source) == (0, 0)


def test_db_abort_after_source_debit_and_inventory_insert_rolls_back_all(tmp_path):
    """Fault exactly between physical material writes and a durable harvest receipt."""
    store, world, people, orgs, seller, _, facility, _, natural, source = _case(tmp_path)
    start_world = store.load_world(world.world_id)
    before_bodies = {
        p.character_id: store.load_character(p.character_id).body.model_dump_json()
        for p in people
    }
    before_owned = [(s.stack_id, s.quantity) for s in orgs.list_resources(seller.organization_id)]
    before_events = len(store.list_events(world.world_id))
    with store._connect() as connection:
        connection.execute(
            "CREATE TRIGGER qa_abort_harvest_receipt "
            "BEFORE INSERT ON renewable_harvests "
            "BEGIN SELECT RAISE(ABORT, 'qa_abort_after_source_and_stack'); END"
        )
    with pytest.raises(sqlite3.IntegrityError, match="qa_abort_after_source_and_stack"):
        _run(
            store, world, people,
            _proposal(world, source, seller, facility, action_id="qa-rollback"),
        )
    assert store.load_world(world.world_id) == start_world
    assert world == start_world
    assert {
        p.character_id: store.load_character(p.character_id).body.model_dump_json()
        for p in people
    } == before_bodies
    assert [(s.stack_id, s.quantity) for s in orgs.list_resources(seller.organization_id)] == before_owned
    assert len(store.list_events(world.world_id)) == before_events
    assert natural.get_source(source.source_id).available_quantity == 5
    assert _journal_counts(store, source) == (0, 0)
    assert store.get_action_result("qa-rollback") is None


def test_harvest_shared_elapsed_interval_reaches_all_twelve_persisted_residents(tmp_path):
    """Nonacting residents cannot avoid needs/age charges by being outside the cohort."""
    store, world, people, _, seller, _, facility, _, natural, source = _case(tmp_path)
    for i in range(8):
        extra = CharacterState(
            character_id=f"qa-nonactor-{i}", world_id=world.world_id,
            name=f"QA Nonactor {i}", body=BodyState(location_id="town"),
        )
        store.save_character(extra)
        people.append(extra)
    assert len(people) == 12
    old_time = world.simulation_time
    age_before = {p.character_id: p.body.age_days for p in people}
    energy_before = {p.character_id: p.body.energy for p in people}
    step = _run(
        store, world, people,
        _proposal(world, source, seller, facility, action_id="qa-full-population"),
    )
    assert step.result.accepted
    assert world.simulation_time == old_time + timedelta(seconds=1800)
    for person in people:
        persisted = store.load_character(person.character_id)
        assert persisted.body == person.body
        assert person.body.age_days == pytest.approx(
            age_before[person.character_id] + 1800 / 86400,
        )
        assert person.body.energy < energy_before[person.character_id]
    assert natural.get_source(source.source_id).available_quantity == 3

"""Independent QA #99 post-fix gates against Economist #109 plus Core/Biology.

The former QA P2 regeneration checkpoint test is copied verbatim from PR #107.
PR #107's unresolved v1 A5 red test remains untouched and explicitly not xfailed.
Other tests probe a different persisted journal and wage rollback.
No domain rules are changed by these tests.
"""
import sqlite3
from datetime import timedelta

import pytest

from app.domain.models import BodyState, CharacterState
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.harvest_compensation import HarvestCompensationEngine
from test_timed_renewable_harvest import _case, _journal_counts, _proposal, _run
from test_paid_timed_harvest_integration import (
    paid_case, _counts, _proposal as paid_proposal, _run as paid_run,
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


def test_corrupted_harvest_day_column_cannot_reopen_same_firm_day_paid_claim(tmp_path):
    """Fault injection: a forged index day must not bypass once-a-day source rights.

    The original signed harvest_json keeps day=0. Only the indexed SQL day
    changes to 999, with stock and aggregate harvest amount unchanged.
    No actor SQL ability is assumed.
    """
    (store, world, people, _, seller, fac, natural, source,
     econ, compensation, _, _) = paid_case(tmp_path)
    first = paid_run(store, world, people,
                     paid_proposal(world, source, seller, fac), compensation)
    assert first.result.accepted
    with store._connect() as c:
        c.execute(
            "UPDATE renewable_harvests SET day=999 "
            "WHERE source_id=? AND organization_id=? AND day=0",
            (source.source_id, seller.organization_id),
        )
        rows = c.execute(
            "SELECT day,harvest_json FROM renewable_harvests WHERE source_id=?",
            (source.source_id,),
        ).fetchall()
    assert len(rows) == 1 and rows[0]["day"] == 999
    assert '"day":0' in rows[0]["harvest_json"]
    before = _counts(store)
    before_stock = natural.get_source(source.source_id).available_quantity
    before_treasury = econ.get_account(seller.treasury_account_id).balance_minor
    before_wallet = econ.get_character_wallet(world.world_id, "buyer", "RUB").balance_minor

    second = paid_run(
        store, world, people,
        paid_proposal(world, source, seller, fac,
                      action_id="qa-forged-harvest-day-duplicate"),
        compensation,
    )
    assert not second.result.accepted, (
        "Forged persisted harvest index day permitted second same-firm/day paid claim"
    )
    assert _counts(store) == before
    assert natural.get_source(source.source_id).available_quantity == before_stock
    assert econ.get_account(seller.treasury_account_id).balance_minor == before_treasury
    assert econ.get_character_wallet(world.world_id, "buyer", "RUB").balance_minor == before_wallet


def test_sqlite_abort_at_wage_receipt_rolls_back_source_ledger_and_twelve_bodies(tmp_path):
    """Abort after the material and wage entries but before payment receipt."""
    (store, world, people, _, seller, fac, natural, source,
     econ, compensation, _, _) = paid_case(tmp_path)
    for i in range(8):
        p = CharacterState(character_id=f"qa-extra-{i}", world_id=world.world_id,
                           name=f"Extra {i}", body=BodyState(location_id="town"))
        store.save_character(p)
        people.append(p)
    assert len(people) == 12
    before_counts = _counts(store)
    before_world = store.load_world(world.world_id)
    before_bodies = {p.character_id: store.load_character(p.character_id).body
                     for p in people}
    treasury = econ.get_account(seller.treasury_account_id).balance_minor
    wallet = econ.get_character_wallet(world.world_id, "buyer", "RUB").balance_minor
    with store._connect() as c:
        c.execute(
            "CREATE TRIGGER qa_abort_wage_receipt "
            "BEFORE INSERT ON harvest_service_payments_v1 "
            "BEGIN SELECT RAISE(ABORT, 'qa_abort_wage_receipt'); END"
        )
    with pytest.raises(sqlite3.IntegrityError, match="qa_abort_wage_receipt"):
        paid_run(
            store, world, people,
            paid_proposal(world, source, seller, fac, action_id="qa-paid-rollback"),
            compensation,
        )
    assert store.load_world(world.world_id) == before_world
    assert world == before_world
    assert {p.character_id: store.load_character(p.character_id).body for p in people} == before_bodies
    assert _counts(store) == before_counts
    assert natural.get_source(source.source_id).available_quantity == 5
    assert econ.get_account(seller.treasury_account_id).balance_minor == treasury
    assert econ.get_character_wallet(world.world_id, "buyer", "RUB").balance_minor == wallet
    assert store.get_action_result("qa-paid-rollback") is None


def test_paid_harvest_replay_after_restart_preserves_all_twelve_body_clocks_and_cash(tmp_path):
    """One globally elapsed interval, one wage/stock transfer, zero replay effects."""
    (store, world, people, _, seller, fac, natural, source,
     econ, compensation, _, _) = paid_case(tmp_path)
    for i in range(8):
        p = CharacterState(character_id=f"qa-extra-{i}", world_id=world.world_id,
                           name=f"Extra {i}", body=BodyState(location_id="town"))
        store.save_character(p)
        people.append(p)
    before_time = world.simulation_time
    before_age = {p.character_id: p.body.age_days for p in people}
    proposal = paid_proposal(world, source, seller, fac,
                             action_id="qa-twelve-paid-replay")
    first = paid_run(store, world, people, proposal, compensation)
    assert first.result.accepted
    assert world.simulation_time == before_time + timedelta(seconds=1800)
    assert len(people) == 12
    for p in people:
        assert store.load_character(p.character_id).body == p.body
        assert p.body.age_days == pytest.approx(before_age[p.character_id] + 1800 / 86400)
    counts = _counts(store)
    stock = natural.get_source(source.source_id).available_quantity
    treasury = econ.get_account(seller.treasury_account_id).balance_minor
    wallet = econ.get_character_wallet(world.world_id, "buyer", "RUB").balance_minor

    fresh = SQLiteStore(store.database_path)
    fresh.initialize()
    fresh_compensation = HarvestCompensationEngine(fresh)
    resumed_world = fresh.load_world(world.world_id)
    resumed_people = [fresh.load_character(p.character_id) for p in people]
    again = paid_run(fresh, resumed_world, resumed_people, proposal, fresh_compensation)
    assert again.result == first.result
    assert again.events == []
    assert _counts(fresh) == counts
    assert resumed_world.simulation_time == world.simulation_time
    assert natural.get_source(source.source_id).available_quantity == stock
    assert econ.get_account(seller.treasury_account_id).balance_minor == treasury
    assert econ.get_character_wallet(world.world_id, "buyer", "RUB").balance_minor == wallet
    assert {p.character_id: fresh.load_character(p.character_id).body for p in people} == {
        p.character_id: p.body for p in people
    }

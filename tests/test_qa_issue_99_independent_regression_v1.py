"""Independent QA #99 supplemental negative controls on the exact Economist head.

The original #107 v1 A5 test is intentionally NOT redefined here.
Original unchanged #111 regeneration/harvest P2 proofs are in their own file.
All SQL edits below are injected persistence corruption, never actor privileges.
"""
from datetime import timedelta
import json

import pytest

from app.domain.models import BodyState, CharacterState
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.engine import SimulationEngine
from app.simulation.harvest_compensation import HarvestCompensationEngine
from test_timed_harvest_gateway import _setup, _proposal, _amounts
from test_paid_timed_harvest_integration import (
    paid_case, _proposal as paid_proposal, _run as paid_run, _counts,
)


@pytest.mark.parametrize("denial", ["missing_authority", "malformed", "preflight"])
@pytest.mark.parametrize("population", ["omitted", "partial"])
def test_qa_rejected_harvest_never_commits_incomplete_population(
        tmp_path, denial, population):
    """No early refusal may tick a subset of a persisted world."""
    store, world, people, authority = _setup(
        tmp_path, people=("alice", "bob", "clara"),
    )
    if denial == "missing_authority":
        authority = None
    elif denial == "preflight":
        authority.denied = True
    proposal = _proposal(quantity=False) if denial == "malformed" else _proposal()
    supplied = None if population == "omitted" else people[:2]
    before_world = store.load_world(world.world_id).model_dump_json()
    before_people = {p.character_id: store.load_character(p.character_id).model_dump_json()
                     for p in people}
    with pytest.raises(ValueError, match="complete persisted|Population changed"):
        SimulationEngine(store, timed_harvest_authority=authority).step(
            world, people[0], proposal, world_characters=supplied,
        )
    assert store.load_world(world.world_id).model_dump_json() == before_world
    assert {p.character_id: store.load_character(p.character_id).model_dump_json()
            for p in people} == before_people
    assert world.simulation_tick == 0
    assert _amounts(store) == (4, 0, 0, 0)
    assert store.get_action_result(proposal.action_id) is None


@pytest.mark.parametrize("stale", ["world", "other_resident"])
@pytest.mark.parametrize("denial", ["missing_authority", "preflight"])
def test_qa_rejected_harvest_cas_cannot_overwrite_stale_snapshot(
        tmp_path, stale, denial):
    """An otherwise legitimate 60-second refusal must CAS the full prestate."""
    store, world, people, authority = _setup(
        tmp_path, people=("alice", "bob", "clara"),
    )
    if denial == "missing_authority":
        authority = None
    else:
        authority.denied = True
    if stale == "world":
        newer = store.load_world(world.world_id)
        newer.properties["external_revision"] = "must survive"
        store.save_world(newer)
    else:
        newer = store.load_character("clara")
        newer.body.hunger = 0.67
        store.save_character(newer)
    before_world = store.load_world(world.world_id).model_dump_json()
    before_people = {p.character_id: store.load_character(p.character_id).model_dump_json()
                     for p in people}
    with pytest.raises(ValueError, match="World changed|Population changed"):
        SimulationEngine(store, timed_harvest_authority=authority).step(
            world, people[0], _proposal(), world_characters=people,
        )
    assert store.load_world(world.world_id).model_dump_json() == before_world
    assert {p.character_id: store.load_character(p.character_id).model_dump_json()
            for p in people} == before_people
    assert store.get_action_result("harvest-1") is None
    assert _amounts(store) == (4, 0, 0, 0)


def _twelve_people(store, world, people):
    for index in range(8):
        other = CharacterState(
            character_id=f"qa-repeat-12-{index}", world_id=world.world_id,
            name=f"QA other {index}", body=BodyState(location_id="town"),
        )
        store.save_character(other)
        people.append(other)
    assert len(people) == 12


@pytest.mark.parametrize("funds", [0, 19])
def test_qa_insufficient_employer_funds_cannot_mint_pay_or_material(
        tmp_path, funds):
    """Paid service at fee=20 is unaffordable at both zero and 19 minor."""
    (store, world, people, _, seller, facility, natural, source,
     econ, compensation, _, _) = paid_case(tmp_path, fee=20, funding=funds)
    _twelve_people(store, world, people)
    before = _counts(store)
    before_stock = natural.get_source(source.source_id).available_quantity
    before_treasury = econ.get_account(seller.treasury_account_id).balance_minor
    before_wallet = econ.get_character_wallet(world.world_id, "buyer", "RUB").balance_minor
    result = paid_run(store, world, people,
                      paid_proposal(world, source, seller, facility),
                      compensation)
    assert not result.result.accepted
    after = _counts(store)
    assert after["renewable_harvests"] == before["renewable_harvests"]
    assert after["harvest_service_payments_v1"] == before["harvest_service_payments_v1"]
    assert after["economic_transactions"] == before["economic_transactions"]
    assert after["economic_ledger_entries"] == before["economic_ledger_entries"]
    assert natural.get_source(source.source_id).available_quantity == before_stock
    assert econ.get_account(seller.treasury_account_id).balance_minor == before_treasury
    assert econ.get_character_wallet(world.world_id, "buyer", "RUB").balance_minor == before_wallet
    assert all(store.load_character(p.character_id).body == p.body for p in people)


def test_qa_new_action_id_same_paid_claim_cannot_duplicate_wage_or_grain(tmp_path):
    (store, world, people, _, seller, facility, natural, source,
     econ, compensation, _, _) = paid_case(tmp_path)
    _twelve_people(store, world, people)
    first = paid_run(store, world, people,
                     paid_proposal(world, source, seller, facility),
                     compensation)
    assert first.result.accepted
    initial = _counts(store)
    before_time = world.simulation_time
    bodies_before = {p.character_id: p.body.age_days for p in people}
    stock = natural.get_source(source.source_id).available_quantity
    treasury = econ.get_account(seller.treasury_account_id).balance_minor
    wallet = econ.get_character_wallet(world.world_id, "buyer", "RUB").balance_minor
    other = paid_run(store, world, people,
                     paid_proposal(world, source, seller, facility,
                                   action_id="qa-new-id-same-day"), compensation)
    assert not other.result.accepted
    now = _counts(store)
    for table in ("renewable_harvests", "harvest_service_payments_v1",
                  "economic_transactions", "economic_ledger_entries",
                  "organization_resources"):
        assert now[table] == initial[table], table
    assert natural.get_source(source.source_id).available_quantity == stock
    assert econ.get_account(seller.treasury_account_id).balance_minor == treasury
    assert econ.get_character_wallet(world.world_id, "buyer", "RUB").balance_minor == wallet
    assert world.simulation_time == before_time + timedelta(seconds=world.tick_duration_seconds)
    for p in people:
        assert p.body.age_days == pytest.approx(
            bodies_before[p.character_id] + world.tick_duration_seconds / 86400
        )


def test_qa_sql_source_column_forgery_cannot_hide_prior_paid_receipt(tmp_path):
    """Independent metadata-corruption axis: move the index source, keep receipt."""
    (store, world, people, _, seller, facility, natural, source,
     econ, compensation, _, _) = paid_case(tmp_path)
    first = paid_run(store, world, people,
                     paid_proposal(world, source, seller, facility), compensation)
    assert first.result.accepted
    with store._connect() as c:
        c.execute("UPDATE renewable_harvests SET source_id=? WHERE source_id=?",
                  ("qa-forged-source-index", source.source_id))
        row = c.execute("SELECT source_id, harvest_json FROM renewable_harvests").fetchone()
        assert row["source_id"] == "qa-forged-source-index"
        assert json.loads(row["harvest_json"])["source_id"] == source.source_id
    before = _counts(store)
    stock = natural.get_source(source.source_id).available_quantity
    treasury = econ.get_account(seller.treasury_account_id).balance_minor
    wallet = econ.get_character_wallet(world.world_id, "buyer", "RUB").balance_minor
    second = paid_run(store, world, people,
                      paid_proposal(world, source, seller, facility,
                                    action_id="qa-forged-source-new-action"),
                      compensation)
    assert not second.result.accepted
    after = _counts(store)
    for table in ("renewable_harvests", "harvest_service_payments_v1",
                  "economic_transactions", "economic_ledger_entries"):
        assert after[table] == before[table], table
    assert natural.get_source(source.source_id).available_quantity == stock
    assert econ.get_account(seller.treasury_account_id).balance_minor == treasury
    assert econ.get_character_wallet(world.world_id, "buyer", "RUB").balance_minor == wallet


def test_qa_paid_receipt_has_exact_balanced_two_sided_cash_ledger(tmp_path):
    (store, world, people, _, seller, facility, natural, source,
     econ, compensation, _, _) = paid_case(tmp_path)
    step = paid_run(store, world, people,
                    paid_proposal(world, source, seller, facility), compensation)
    assert step.result.accepted
    worker_wallet = econ.get_character_wallet(world.world_id, "buyer", "RUB")
    with store._connect() as c:
        row = c.execute("SELECT receipt_json FROM harvest_service_payments_v1").fetchone()
        receipt = json.loads(row["receipt_json"])
        lines = c.execute(
            "SELECT entry_id, account_id, amount_minor FROM economic_ledger_entries "
            "WHERE transaction_id=?", (receipt["transaction_id"],)
        ).fetchall()
        assert len(lines) == 2
        assert sorted(r["amount_minor"] for r in lines) == [-20, 20]
        assert sum(r["amount_minor"] for r in lines) == 0
        assert {(r["account_id"], r["amount_minor"]) for r in lines} == {
            (seller.treasury_account_id, -20), (worker_wallet.account_id, 20),
        }
        assert {r["entry_id"] for r in lines} == {
            receipt["debit_entry_id"], receipt["credit_entry_id"],
        }
    assert natural.audit_source(source.source_id)["closing_quantity"] == 3


def test_qa_rejected_action_id_replay_does_not_tick_or_pay_again(tmp_path):
    (store, world, people, _, seller, facility, natural, source,
     econ, compensation, _, _) = paid_case(tmp_path, consent=False)
    _twelve_people(store, world, people)
    proposal = paid_proposal(world, source, seller, facility,
                             action_id="qa-denied-exact-replay")
    first = paid_run(store, world, people, proposal, compensation)
    assert not first.result.accepted
    after = _counts(store)
    recorded_time = world.simulation_time
    recorded_bodies = {p.character_id: p.body.model_dump_json() for p in people}
    reopened = SQLiteStore(store.database_path)
    reopened.initialize()
    reopened_compensation = HarvestCompensationEngine(reopened)
    new_world = reopened.load_world(world.world_id)
    new_people = [reopened.load_character(p.character_id) for p in people]
    replay = paid_run(reopened, new_world, new_people, proposal, reopened_compensation)
    assert replay.result == first.result
    assert replay.events == []
    assert new_world.simulation_time == recorded_time
    assert _counts(reopened) == after
    assert {p.character_id: p.body.model_dump_json() for p in new_people} == recorded_bodies
    assert natural.get_source(source.source_id).available_quantity == 5

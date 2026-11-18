"""#132: races through the real v3 dispatcher, with persisted SQLite evidence.

These are offline engineering negatives. No virtual-day cohort or paid provider.
The fixture is the existing six-firm, twelve-body domain world on PR #146.
"""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import timedelta
from threading import Barrier
import sqlite3

import pytest

from app.domain.models import CharacterState, EventType
from app.domain.organization import OrganizationResourceStack
from app.experiments.v3_dispatch import next_slot
from app.persistence.sqlite_store import DuplicateActionError, SQLiteStore
from app.simulation.causal_time import WorldIntervalBlocked
from app.simulation.individual_economic_agency import HarvestChoice
from app.simulation.renewable_resources import RenewableHarvest, RenewableResourceEngine
from test_six_firm_transactional_time import _six_firms
from test_v3_economic_slots import _reach


class OneUnitConsent:
    def decide(self, opportunity):
        return HarvestChoice(quantity=1, reason="Independent, voluntary one-unit consent")


def _sqlite_state(store, world_id):
    """Authoritative world, 12 bodies, cash, stock, actions, intervals and events."""
    with store._connect() as c:
        def rows(sql, args=(world_id,)):
            return tuple(tuple(row) for row in c.execute(sql, args).fetchall())
        return {
            "world": rows("SELECT state_json FROM world_snapshots WHERE world_id=?"),
            "bodies": rows(
                "SELECT character_id,state_json FROM character_snapshots "
                "WHERE world_id=? ORDER BY character_id"
            ),
            "money": rows(
                "SELECT account_id,balance_minor FROM economic_accounts "
                "WHERE world_id=? ORDER BY account_id"
            ),
            "ledger": rows(
                "SELECT entry_id,transaction_id,account_id,amount_minor "
                "FROM economic_ledger_entries WHERE world_id=? ORDER BY entry_id"
            ),
            "stock": rows(
                "SELECT stack_id,stack_json FROM organization_resources "
                "WHERE world_id=? ORDER BY stack_id"
            ),
            "actions": rows(
                "SELECT action_id FROM action_results WHERE world_id=? ORDER BY action_id"
            ),
            "intervals": rows(
                "SELECT interval_id,receipt_json FROM core_world_intervals_v1 "
                "WHERE world_id=? ORDER BY interval_id"
            ),
            "events": rows(
                "SELECT event_id,event_type,event_json FROM world_events "
                "WHERE world_id=? ORDER BY rowid"
            ),
        }


def _ages(snapshot):
    return {
        character_id: CharacterState.model_validate_json(encoded).body.age_days
        for character_id, encoded in snapshot["bodies"]
    }


def test_concurrent_dispatchers_same_harvest_slot_commit_at_most_once(tmp_path, monkeypatch):
    f = _six_firms(tmp_path / "concurrent-harvest", h=6, fee=20)
    first = f.dispatcher()
    world, appointment, slot = _reach(first, "harvest")
    assert appointment.day == 0 and slot == "econ:0"
    before = _sqlite_state(f.store, f.world.world_id)
    before_world = f.store.load_world(f.world.world_id)
    before_ages = _ages(before)

    second_store = SQLiteStore(f.store.database_path)
    second_fixture = replace(
        f, store=second_store, world=second_store.load_world(f.world.world_id)
    )
    second = second_fixture.dispatcher()
    for runner in (first, second):
        runner.economic.harvest_policy.provider = OneUnitConsent()

    # Both real StudyDispatcher.step() calls have selected the SAME due slot,
    # before either is allowed to start its durable economic decision.
    gate = Barrier(2)
    for runner in (first, second):
        real_run = runner.economic.run

        def rendezvous(current_world, current_ap, current_slot, *, run=real_run):
            assert current_ap == appointment and current_slot == slot
            gate.wait(timeout=15)
            return run(current_world, current_ap, current_slot)

        monkeypatch.setattr(runner.economic, "run", rendezvous)

    def attempt(runner):
        try:
            return runner.step()
        except Exception as exc:
            return exc

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(attempt, runner) for runner in (first, second)]
        attempts = [future.result(timeout=50) for future in futures]

    # A losing same-head caller may report stale CAS or duplicate-action.
    # It must never create another wage, harvest, body debit, tick or material.
    successes = [outcome for outcome in attempts if not isinstance(outcome, Exception)]
    failures = [outcome for outcome in attempts if isinstance(outcome, Exception)]
    assert successes, attempts
    assert all(x.status == "committed" and x.action_id for x in successes), attempts
    assert len({x.action_id for x in successes}) == 1
    assert all(isinstance(x, (ValueError, DuplicateActionError)) for x in failures), attempts

    after = _sqlite_state(f.store, f.world.world_id)
    final_world = f.store.load_world(f.world.world_id)
    assert final_world.simulation_time == before_world.simulation_time + timedelta(seconds=600)
    assert final_world.simulation_tick == before_world.simulation_tick + 1
    assert len(after["bodies"]) == 12
    for person_id, age in _ages(after).items():
        assert age - before_ages[person_id] == pytest.approx(600 / 86400, abs=1e-8)
    assert sum(balance for _, balance in after["money"]) == sum(
        balance for _, balance in before["money"]
    )
    old_balances = dict(before["money"])
    changes = sorted(
        balance - old_balances[account_id] for account_id, balance in after["money"]
        if balance != old_balances[account_id]
    )
    assert changes == [-20, 20]
    assert len(after["ledger"]) - len(before["ledger"]) == 2
    assert len(after["actions"]) - len(before["actions"]) == 1
    assert after["intervals"] == before["intervals"]  # Harvest, not a quiet interval.

    job = sorted(f.jobs, key=lambda x: x.manager_id)[0]
    source_id = next(s for j, s in f.sources if j.organization_id == job.organization_id)
    with f.store._connect() as c:
        harvest_rows = c.execute(
            "SELECT harvest_json FROM renewable_harvests "
            "WHERE source_id=? AND organization_id=? AND day=0",
            (source_id, job.organization_id),
        ).fetchall()
        payments = c.execute(
            "SELECT action_id,amount_minor,transaction_id FROM harvest_service_payments_v1 "
            "WHERE world_id=?", (f.world.world_id,),
        ).fetchall()
        slot_rows = c.execute(
            "SELECT status,action_id FROM v3_economic_slot_results WHERE "
            "world_id=? AND local_day=0 AND phase='harvest' AND ordinal=0",
            (f.world.world_id,),
        ).fetchall()
    assert len(harvest_rows) == len(payments) == len(slot_rows) == 1
    harvest = RenewableHarvest.model_validate_json(harvest_rows[0]["harvest_json"])
    assert harvest.quantity == 1
    assert harvest.resulting_stack_id in {stack_id for stack_id, _ in after["stock"]}
    with f.store._connect() as c:
        stock = c.execute(
            "SELECT stack_json FROM organization_resources WHERE stack_id=?",
            (harvest.resulting_stack_id,),
        ).fetchone()
    assert OrganizationResourceStack.model_validate_json(stock["stack_json"]).quantity == 1
    assert payments[0]["amount_minor"] == 20
    assert payments[0]["action_id"] == slot_rows[0]["action_id"]
    assert payments[0]["transaction_id"] is not None
    assert slot_rows[0]["status"] == "committed"

    # A restarted replay of the *same* appointment must be read-only.
    reopened = SQLiteStore(f.store.database_path)
    again = replace(f, store=reopened, world=reopened.load_world(f.world.world_id)).dispatcher()
    assert again.economic.run(reopened.load_world(f.world.world_id), appointment, slot).action_id == payments[0]["action_id"]
    assert _sqlite_state(reopened, f.world.world_id) == after


def test_dispatcher_rechecks_new_due_at_head_and_rolls_back_failed_drain(tmp_path, monkeypatch):
    f = _six_firms(tmp_path / "late-due", h=6, fee=0, regeneration=0)
    dispatcher = f.dispatcher()
    world_id = f.world.world_id
    before = _sqlite_state(f.store, world_id)
    start = f.store.load_world(world_id)
    assert start.simulation_tick == 0

    actual_commit = dispatcher.core.commit
    created = []

    def due_inserted_after_dispatcher_head_check(request, world, people):
        # Legitimate trusted finite-source setup, not provider-minted inventory.
        # A fresh source has a compulsory day-zero checkpoint DUE NOW.
        source = RenewableResourceEngine(f.store).create_source(
            world_id, sorted(world.locations)[0], "qa-due-marker",
            "units", 1, 1, 0,
        )
        created.append(source.source_id)
        return actual_commit(request, world, people)

    monkeypatch.setattr(dispatcher.core, "commit", due_inserted_after_dispatcher_head_check)
    with pytest.raises(WorldIntervalBlocked, match="event must be settled before quiet"):
        dispatcher.step()
    assert len(created) == 1
    source_id = created[0]
    # Authorization was stale: absolutely no quiet clock/body/monetary/material
    # transition was published, even though setup created the new due source.
    stale = _sqlite_state(f.store, world_id)
    for field in ("world", "bodies", "money", "ledger", "stock",
                  "actions", "intervals"):
        assert stale[field] == before[field], field
    assert f.store.load_world(world_id).simulation_time == start.simulation_time
    source = RenewableResourceEngine(f.store).get_source(source_id)
    assert (source.last_advanced_day, source.available_quantity) == (-1, 1)

    monkeypatch.setattr(dispatcher.core, "commit", actual_commit)
    nature = dispatcher.core.domain_time.nature
    advance = nature.advance_day

    def fault_after_due_sql(*args, **kwargs):
        result = advance(*args, **kwargs)
        if args[0] == source_id:
            raise sqlite3.OperationalError("QA fault after mandatory event SQL")
        return result

    monkeypatch.setattr(nature, "advance_day", fault_after_due_sql)
    with pytest.raises(sqlite3.OperationalError, match="QA fault after mandatory event SQL"):
        dispatcher.step()
    rolled_back = _sqlite_state(f.store, world_id)
    assert rolled_back == stale  # Includes event JSON, stock, full population and cash.
    assert RenewableResourceEngine(f.store).get_source(source_id).last_advanced_day == -1
    with f.store._connect() as c:
        assert c.execute(
            "SELECT COUNT(*) FROM renewable_regeneration WHERE source_id=?", (source_id,)
        ).fetchone()[0] == 0
        assert c.execute(
            "SELECT COUNT(*) FROM core_world_due_drains_v1 WHERE world_id=?", (world_id,)
        ).fetchone()[0] == 0

    monkeypatch.setattr(nature, "advance_day", advance)
    receipt = dispatcher.step()  # Due drain at head first; then a lawful quiet hour.
    assert receipt.duration_seconds == 3600
    now = f.store.load_world(world_id)
    assert now.simulation_time == start.simulation_time + timedelta(hours=1)
    assert now.simulation_tick == 1
    complete = _sqlite_state(f.store, world_id)
    assert len(complete["bodies"]) == 12
    for person_id, age in _ages(complete).items():
        assert age - _ages(stale)[person_id] == pytest.approx(3600 / 86400, abs=1e-8)
    assert complete["money"] == stale["money"]
    assert complete["ledger"] == stale["ledger"]
    assert complete["stock"] == stale["stock"]
    assert RenewableResourceEngine(f.store).get_source(source_id).available_quantity == 1
    with f.store._connect() as c:
        rows = c.execute(
            "SELECT day,generated_quantity FROM renewable_regeneration WHERE source_id=?",
            (source_id,),
        ).fetchall()
        drains = c.execute(
            "SELECT receipt_json FROM core_world_due_drains_v1 WHERE world_id=?",
            (world_id,),
        ).fetchall()
        events = c.execute(
            "SELECT event_json FROM world_events WHERE world_id=? AND "
            "event_type=?",
            (world_id, EventType.NATURAL_RESOURCE_REGENERATED.value),
        ).fetchall()
    from app.domain.models import WorldEvent
    relevant = [
        WorldEvent.model_validate_json(row["event_json"]) for row in events
        if WorldEvent.model_validate_json(row["event_json"]).payload.get("source_id") == source_id
    ]
    assert [tuple(row) for row in rows] == [(0, 0)]
    assert len(drains) == 1
    assert len(relevant) == 1
    assert relevant[0].occurred_at == start.simulation_time
    assert len(complete["intervals"]) == len(stale["intervals"]) + 1
    assert len(complete["events"]) >= len(stale["events"]) + 2

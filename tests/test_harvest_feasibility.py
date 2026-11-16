"""Audit causal opportunities without changing authority, and compare real care order."""
import json
from datetime import timedelta

import pytest

from app.experiments.harvest_recovery_order_study import compare_harvest_recovery_order
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.daily_personal_recovery import DailyPersonalRecovery
from app.simulation.harvest_feasibility import HarvestFeasibilityAudit, harvest_gates
from app.simulation.individual_economic_agency import (
    HarvestOpportunity, IndividualHarvestScheduler, NeedsAwareHarvestProvider,
)
from app.simulation.renewable_resources import RenewableResourceEngine
from test_enterprise_operations import scenario
from test_organization_employment import enterprise


def _view(**changes):
    request = HarvestOpportunity(
        actor_id="manager", source_id="s", location_id="town",
        facility_id="f", organization_id="org", resource_type="grain",
        available_quantity=2, own_local_quantity=0, hunger=0.1,
        energy=0.9, initiative=0.5,
    )
    return request.model_copy(update=changes)


def test_harvest_gate_audit_keeps_cooccurring_observed_causes():
    assert harvest_gates(_view(), 2) == ("positive_proposal", [])
    assert harvest_gates(_view(available_quantity=0), 0) == (
        "no_local_source_stock", ["no_local_source_stock"])
    assert harvest_gates(_view(energy=0.1, hunger=1, initiative=0.05), 0) == (
        "low_energy", ["low_energy", "severe_hunger", "low_initiative"])
    assert harvest_gates(_view(own_local_quantity=2), 0) == (
        "own_stock_at_target", ["own_stock_at_target"])
    buffered = _view(own_local_quantity=2, desired_local_quantity=4)
    assert NeedsAwareHarvestProvider().decide(buffered).quantity == 2
    assert harvest_gates(buffered, 2) == ("positive_proposal", [])


def test_actor_harvest_audit_commits_once_and_does_not_mutate_real_quantity(tmp_path):
    store, world, now, people, econ, system, wallet, orgs, seller, buyer, sfac, bfac, goods, market = scenario(tmp_path)
    nature = RenewableResourceEngine(store)
    source = nature.create_source(world.world_id, "town", "ore", "kg", 5, 3, 1)
    nature.advance_day(source.source_id, 0, now)
    scheduler = IndividualHarvestScheduler(store, audit=True)
    quantity = scheduler.run(
        source.source_id, seller.organization_id, "seller", sfac.facility_id, 0, now)
    assert quantity == 2
    summary = scheduler.audit.summarize_day(world.world_id, 0)
    assert summary["observed_opportunities"] == 1
    assert summary["positive_proposals"] == 1
    assert summary["proposed_units"] == 2
    assert summary["primary_reasons"] == {"positive_proposal": 1}
    assert nature.audit_source(source.source_id)["harvested_quantity"] == 2

    restarted = IndividualHarvestScheduler(
        SQLiteStore(tmp_path / "enterprise-operations.sqlite3"), audit=True)
    assert restarted.run(
        source.source_id, seller.organization_id, "seller", sfac.facility_id, 0, now) == 0
    assert restarted.audit.summarize_day(world.world_id, 0) == summary


def test_two_recipe_batches_can_harvest_real_finite_extra_stock(tmp_path):
    store, world, now, people, econ, system, wallet, orgs, seller, buyer, sfac, bfac, goods, market = scenario(tmp_path)
    nature = RenewableResourceEngine(store)
    source = nature.create_source(world.world_id, "town", "ore", "kg", 5, 3, 0)
    nature.advance_day(source.source_id, 0, now)
    scheduler = IndividualHarvestScheduler(store, audit=True)
    assert scheduler.run(
        source.source_id, seller.organization_id, "seller", sfac.facility_id,
        0, now, desired_local_quantity=4,
    ) == 3
    assert nature.audit_source(source.source_id)["closing_quantity"] == 0
    assert scheduler.audit.summarize_day(world.world_id, 0)["proposed_units"] == 3
    with store._connect() as c:
        row = c.execute(
            "SELECT observation_json FROM individual_harvest_opportunity_audit"
        ).fetchone()
    assert json.loads(row["observation_json"])["desired_local_quantity"] == 4


def test_prior_committed_harvest_is_audited_as_unknown_not_reinvented(tmp_path):
    store, world, now, people, econ, system, wallet, orgs, seller, buyer, sfac, bfac, goods, market = scenario(tmp_path)
    nature = RenewableResourceEngine(store)
    source = nature.create_source(world.world_id, "town", "ore", "kg", 5, 3, 1)
    nature.advance_day(source.source_id, 0, now)
    nature.harvest(source.source_id, seller.organization_id, "seller",
                   sfac.facility_id, 0, 2, now)
    scheduler = IndividualHarvestScheduler(store, audit=True)
    assert scheduler.run(
        source.source_id, seller.organization_id, "seller", sfac.facility_id, 0, now) == 0
    assert scheduler.audit.summarize_day(world.world_id, 0)["primary_reasons"] == {
        "recovered_prior_receipt": 1}
    with store._connect() as c:
        row = c.execute(
            "SELECT observation_json FROM individual_harvest_opportunity_audit"
        ).fetchone()
        assert row["observation_json"] is None


def test_ordered_voluntary_rest_advances_real_time_and_is_idempotent(tmp_path):
    store, world, manager, worker, outsider, econ, orgs, org, employment, contract, order, wallet = enterprise(tmp_path)
    for person in (manager, worker):
        person.body.energy = 0.1
        store.save_character(person)
    world.properties["sleep_duration_seconds"] = 2 * 3600
    world.properties["sleep_energy_recovery"] = 0.25
    store.save_world(world)
    recovery = DailyPersonalRecovery(store)
    start = world.simulation_time
    day = recovery.run_day(
        world, 0, [worker.character_id, manager.character_id],
        actor_order="provided",
    )
    assert day.slept == 2
    assert world.simulation_time == start + timedelta(hours=4)
    with store._connect() as c:
        rows = c.execute(
            "SELECT event_json, occurred_at FROM world_events "
            "WHERE event_type='action.executed' AND event_json LIKE '%sleep%' "
            "ORDER BY occurred_at"
        ).fetchall()
    assert json.loads(rows[0]["event_json"])["actor_character_id"] == worker.character_id
    assert json.loads(rows[-1]["event_json"])["actor_character_id"] == manager.character_id
    after = world.simulation_time
    recovery.run_day(world, 0, [worker.character_id, manager.character_id],
                     actor_order="provided")
    assert world.simulation_time == after
    with pytest.raises(ValueError, match="ordering"):
        recovery.run_day(world, 1, [], actor_order="invalid")


def test_three_day_matched_harvest_study_preserves_cash_under_both_orders(tmp_path):
    summary = compare_harvest_recovery_order(
        output=tmp_path / "paired", seed=77, days=3, initial_fatigue=True,
    )
    for mode in ("sorted", "workers_first", "buffered_local_supply"):
        row = summary["arms"][mode]
        assert sum(row["primary_harvest_reasons"].values()) == 9
        assert row["closing_firm_cash_minor"] >= 0
    assert summary["workers_first_minus_sorted"]["harvested"] == (
        summary["arms"]["workers_first"]["harvested"]
        - summary["arms"]["sorted"]["harvested"]
    )
    with pytest.raises(FileExistsError):
        compare_harvest_recovery_order(
            output=tmp_path / "paired", seed=77, days=3)


@pytest.mark.parametrize("seed,days,initial_fatigue", [
    (True, 3, True), (77, 1, True), (77, 4, "false")
])
def test_invalid_harvest_study_parameters_fail_before_creating_world(
    tmp_path, seed, days, initial_fatigue
):
    with pytest.raises(ValueError):
        compare_harvest_recovery_order(
            output=tmp_path / "invalid", seed=seed, days=days,
            initial_fatigue=initial_fatigue)
    assert not (tmp_path / "invalid").exists()

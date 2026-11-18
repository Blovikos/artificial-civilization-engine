"""Core #178 + Biology #183: authoritative physical-only integration.

No Economist #186 writer, payroll, worker benefit, or RC3 cohort is simulated.
"""
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from app.domain.models import WorldObject
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.resident_activity_biology_v1 import (
    BiologyActivityCompletionV1, BiologyPhysicalTimeAdapterV1,
    BiologyResourcesV1, BiologyNoDueV1,
)
from app.simulation.resident_activity_lifecycle import (
    ActivityBoundaryV1, ActivityStartV1, ActivityTerminalV1, ActivityBlocked,
    ResidentActivityLifecycleV1, ResourceClaimV1,
    LIFECYCLE_PROPERTY, PHYSICAL_PROPERTY, RESOURCE_PROPERTY, DUE_PROPERTY,
)
from test_resident_activity_lifecycle import FixtureDue
from test_strict_study_clock import _case


def integration(tmp_path, *, due=None, fault=None, water=False, owner=None):
    store, world, people, _ = _case(tmp_path)
    world.simulation_time = world.simulation_time.replace(hour=6)
    physical = BiologyPhysicalTimeAdapterV1()
    completion = BiologyActivityCompletionV1()
    resources = BiologyResourcesV1()
    dues = due or BiologyNoDueV1()
    world.properties.update({
        LIFECYCLE_PROPERTY: 1,
        PHYSICAL_PROPERTY: physical.contract_version,
        RESOURCE_PROPERTY: resources.contract_version,
        DUE_PROPERTY: dues.contract_version,
        "biology_finite_drink_contract": "biology.finite_drink.v1",
        "core_activity_physical_only_no_economy_v1": 1,
    })
    if water:
        loc = people[0].body.location_id
        world.objects["source-01"] = WorldObject(
            object_id="source-01", name="Finite test water", location_id=loc,
            owner_character_id=owner, properties={
                "consumable_type": "water",
                "water_quantity_ml": 250, "water_capacity_ml": 250,
                "water_portion_ml": 250, "water_duration_seconds": 60,
                "water_thirst_relief": 0.2,
                "water_origin_receipt": "opening-source-01-250ml",
                "water_access_policy": "public" if owner is None else "private",
            },
        )
    store.save_world(world)
    core = ResidentActivityLifecycleV1(
        store, resources, physical, dues, completion,
        fixture_mode=False, fault=fault)
    core.install_schema(world)
    return store, world, people, core


def sleep(world, actor, name=None):
    return ActivityStartV1(world.world_id, name or "sleep:" + actor,
                           actor, "sleep", world.simulation_time, 7200)


def drink(world, actor, name):
    return ActivityStartV1(
        world.world_id, name, actor, "drink", world.simulation_time, 60,
        claims=(ResourceClaimV1("water:source-01",250),))


def boundary(world, name):
    return ActivityBoundaryV1(
        world.world_id,name,world.simulation_time,world.simulation_tick,
        world.simulation_time+timedelta(hours=3))


def assert_carries(store, world):
    with store._connect() as c:
        carries = c.execute("""SELECT actor_id,contract_version,carry_json
            FROM core_activity_physical_carry_v1 WHERE world_id=?""",
            (world.world_id,)).fetchall()
        assert len(carries) == 12
        assert all(r["contract_version"] == "biology.physical_time.v1" for r in carries)
        return tuple(r["carry_json"] for r in carries)


def test_twelve_real_completed_sleeps_share_one_7200s_physical_interval(tmp_path):
    store, world, people, core = integration(tmp_path)
    for actor in people:
        core.start(sleep(world,actor.character_id),world,people)
    receipt = core.advance_to_next_boundary(boundary(world,"rest-7200"),world,people)
    assert receipt["elapsed_seconds"] == 7200
    assert len(receipt["physical_receipt_ids"]) == 12
    assert len(receipt["completion_receipt_ids"]) == 12
    assert len(set(receipt["completion_receipt_ids"])) == 12
    assert world.simulation_time.hour == 8
    for resident in people:
        assert resident.body.energy == pytest.approx(1.0)
        assert resident.body.thirst == pytest.approx(0.1)
        assert resident.body.hunger == pytest.approx(0.06)
        assert resident.body.age_days == pytest.approx(18*365+7200/86400)
        assert store.load_character(resident.character_id) == resident
    assert_carries(store,world)
    with store._connect() as c:
        assert c.execute("SELECT COUNT(*) FROM core_activity_actions_v1 WHERE status='completed'").fetchone()[0] == 12
        assert c.execute("SELECT COUNT(*) FROM core_activity_biology_completions_v1").fetchone()[0] == 12
        assert c.execute("SELECT COUNT(*) FROM core_activity_physical_receipts_v1").fetchone()[0] == 12
    assert core.advance_to_next_boundary(boundary(
        world,"next-day"),world,people)["elapsed_seconds"] > 0


def test_real_sleeps_survive_0700_due_partition_and_complete_before_0800_due(tmp_path):
    at_7 = datetime(2035,1,1,7,tzinfo=timezone.utc)
    at_8 = datetime(2035,1,1,8,tzinfo=timezone.utc)
    store, world, people, core = integration(tmp_path,due=FixtureDue(at_7))
    for actor in people:
        core.start(sleep(world,actor.character_id),world,people)
    first = core.advance_to_next_boundary(boundary(world,"to-0700"),world,people)
    assert first["elapsed_seconds"] == 3600
    assert not first["completion_receipt_ids"]
    assert first["due_receipt_ids"] == ["fixture-due"]
    second = core.advance_to_next_boundary(boundary(world,"to-0800"),world,people)
    assert second["elapsed_seconds"] == 3600
    assert len(second["completion_receipt_ids"]) == 12
    assert people[0].body.energy == pytest.approx(1.0)
    assert people[0].body.age_days == pytest.approx(18*365+7200/86400)
    with store._connect() as c:
        assert c.execute("SELECT COUNT(*) FROM fixture_due_settled").fetchone()[0] == 1
        assert c.execute("SELECT COUNT(*) FROM core_activity_physical_receipts_v1").fetchone()[0] == 24
    # Equal-time rest completion precedes a physically neutral due callback.
    equal_path = tmp_path / "equal"
    equal_path.mkdir()
    store2, world2, people2, core2 = integration(equal_path,due=FixtureDue(at_8))
    core2.start(sleep(world2,people2[0].character_id),world2,people2)
    tick = core2.advance_to_next_boundary(boundary(world2,"equal-0800"),world2,people2)
    assert len(tick["completion_receipt_ids"]) == 1
    assert tick["due_receipt_ids"] == ["fixture-due"]


def test_finite_public_water_one_portion_restart_replay_and_no_double_debit(tmp_path):
    store, world, people, core = integration(tmp_path,water=True)
    a,b = people[:2]
    started = core.start(drink(world,a.character_id,"drink-1"),world,people)
    assert started["status"] == "active"
    with pytest.raises(ValueError):
        core.start(drink(world,b.character_id,"drink-2"),world,people)
    assert world.objects["source-01"].properties["water_quantity_ml"] == 250
    # Crash/restart before completion retains full claim and twelve carries.
    store2 = SQLiteStore(store.database_path)
    reloaded = store2.load_world(world.world_id)
    restored = [store2.load_character(p.character_id) for p in people]
    restarted = ResidentActivityLifecycleV1(
        store2,BiologyResourcesV1(),BiologyPhysicalTimeAdapterV1(),
        BiologyNoDueV1(),BiologyActivityCompletionV1())
    restarted.install_schema(reloaded)
    tick = restarted.advance_to_next_boundary(boundary(reloaded,"water-boundary"),reloaded,restored)
    assert tick["elapsed_seconds"] == 60
    assert len(tick["completion_receipt_ids"]) == 1
    assert reloaded.objects["source-01"].properties["water_quantity_ml"] == 0
    assert restored[0].body.thirst == pytest.approx(0.0)
    assert restored[1].body.thirst == pytest.approx(.05*60/3600)
    replay = restarted.advance_to_next_boundary(ActivityBoundaryV1(
        reloaded.world_id,"water-boundary",
        datetime(2035,1,1,6,tzinfo=timezone.utc),0,
        datetime(2035,1,1,9,tzinfo=timezone.utc)),reloaded,restored)
    assert replay == tick
    assert store2.load_world(world.world_id).objects["source-01"].properties["water_quantity_ml"] == 0
    with pytest.raises(ValueError):
        restarted.start(drink(reloaded,b.character_id,"drink-2"),reloaded,restored)


def test_private_water_owner_only_and_cancel_without_phantom_credit(tmp_path):
    # The original owner alone can drink from a private source.
    store, world, people, core = integration(
        tmp_path,water=True,owner="resident-000")
    with pytest.raises(ValueError):
        core.start(drink(world,people[1].character_id,"unauthorized"),world,people)
    core.start(drink(world,people[0].character_id,"allowed"),world,people)
    result = core.complete_or_cancel(ActivityTerminalV1(
        world.world_id,"allowed","cancel-allowed",world.simulation_time,"cancel"),
        world,people)
    assert result["status"] == "cancelled"
    assert world.objects["source-01"].properties["water_quantity_ml"] == 250
    assert people[0].body.thirst == 0
    assert not core.advance_to_next_boundary(boundary(world,"after-cancel"),world,people)["completion_receipt_ids"]


def test_sql_fault_rolls_back_stock_twelve_bodies_and_carries(tmp_path):
    fault = {"on":True}
    def inject(stage):
        if fault["on"] and stage == "after_biology_completion_sql":
            raise RuntimeError("fault-after-drink")
    store, world, people, core = integration(tmp_path,water=True,fault=inject)
    core.start(drink(world,people[0].character_id,"water-fault"),world,people)
    old = [p.model_dump_json() for p in people]
    carries = assert_carries(store,world)
    with pytest.raises(RuntimeError,match="fault-after-drink"):
        core.advance_to_next_boundary(boundary(world,"fault-boundary"),world,people)
    assert world.simulation_time.hour == 6
    assert [p.model_dump_json() for p in people] == old
    assert [store.load_character(p.character_id).model_dump_json() for p in people] == old
    assert store.load_world(world.world_id).objects["source-01"].properties["water_quantity_ml"] == 250
    assert assert_carries(store,world) == carries
    with store._connect() as c:
        assert c.execute("SELECT COUNT(*) FROM core_activity_biology_completions_v1").fetchone()[0] == 0
        assert c.execute("SELECT COUNT(*) FROM core_activity_boundaries_v1").fetchone()[0] == 0
    fault["on"] = False
    assert core.advance_to_next_boundary(boundary(world,"fault-boundary"),world,people)["elapsed_seconds"] == 60
    assert store.load_world(world.world_id).objects["source-01"].properties["water_quantity_ml"] == 0


def test_corrupt_carry_and_work_proposal_fail_closed_without_time(tmp_path):
    store, world, people, core = integration(tmp_path)
    with pytest.raises(ActivityBlocked):
        core.start(replace(sleep(world,people[0].character_id),kind="work"),world,people)
    with store._connect() as c:
        c.execute("""DELETE FROM core_activity_physical_carry_v1
            WHERE world_id=? AND actor_id=?""",(world.world_id,people[-1].character_id))
    with pytest.raises(ValueError,match="carry"):
        core.start(sleep(world,people[0].character_id),world,people)
    assert store.load_world(world.world_id).simulation_tick == 0

"""Core #201: disjoint RC3 and B exclusive SQLite writers."""
from datetime import timedelta
import pytest

from app.simulation.causal_time import V3_OPT_IN_PROPERTY, V3_START_UTC, WorldIntervalBlocked
from app.simulation.v3_day_evidence import CONTRACT, enroll_v3_day_evidence
from app.simulation.resident_activity_lifecycle import (
    ActivityBlocked, DUE_PROPERTY, LIFECYCLE_PROPERTY, PHYSICAL_PROPERTY,
    RESOURCE_PROPERTY, ResidentActivityLifecycleV1,
)
from test_strict_study_clock import _case
from test_resident_activity_lifecycle import (
    FixtureDue, FixturePhysical, FixtureResources, boundary, enabled, start,
)


def _counts(store, world_id):
    with store._connect() as c:
        return tuple(c.execute(
            f"SELECT COUNT(*) FROM {name} WHERE world_id=?", (world_id,)
        ).fetchone()[0] for name in (
            "core_v3_day_evidence_enrollment_v1",
            "core_v3_day_boundaries_v1",
            "core_v3_day_bodies_v1",
        ))


def test_b_marker_blocks_v3_enrollment_without_mutation(tmp_path):
    store, world, people, _ = _case(tmp_path)
    world.properties[V3_OPT_IN_PROPERTY] = True
    store.save_world(world)
    with store._connect() as c:
        c.execute("CREATE TABLE core_activity_schema_v1(world_id TEXT PRIMARY KEY,version INTEGER)")
        c.execute("INSERT INTO core_activity_schema_v1 VALUES(?,1)", (world.world_id,))
    snapshot = store.load_world(world.world_id)
    with pytest.raises(WorldIntervalBlocked, match="B lifecycle"):
        enroll_v3_day_evidence(store, world.world_id)
    assert store.load_world(world.world_id) == snapshot
    assert _counts(store, world.world_id) == (0, 0, 0)
    assert all(store.load_character(person.character_id) == person for person in people)


def test_rc3_enrollment_blocks_b_install_without_new_schema(tmp_path):
    store, world, people, _ = _case(tmp_path)
    resources, physical, due = FixtureResources(), FixturePhysical(), FixtureDue()
    world.properties[LIFECYCLE_PROPERTY] = 1
    world.properties[PHYSICAL_PROPERTY] = physical.contract_version
    world.properties[DUE_PROPERTY] = due.contract_version
    world.properties[RESOURCE_PROPERTY] = resources.contract_version
    store.save_world(world)
    with store._connect() as c:
        c.execute("""INSERT INTO core_v3_day_evidence_enrollment_v1(
            world_id,contract_version,start_utc) VALUES(?,?,?)""",
            (world.world_id, CONTRACT, V3_START_UTC.isoformat()))
    gateway = ResidentActivityLifecycleV1(
        store, resources, physical, due, fixture_mode=True,
    )
    with pytest.raises(ActivityBlocked, match="RC3 enrolled"):
        gateway.install_schema(world)
    assert _counts(store, world.world_id) == (1, 0, 0)
    with store._connect() as c:
        assert c.execute("""SELECT 1 FROM sqlite_master WHERE type='table'
            AND name='core_activity_schema_v1'""").fetchone() is None
    assert store.load_world(world.world_id) == world
    assert all(store.load_character(person.character_id) == person for person in people)


def test_b_midnight_boundary_does_not_forge_rc3_evidence(tmp_path):
    at = V3_START_UTC + timedelta(hours=23, minutes=59)
    store, world, people, gateway = enabled(tmp_path, at=at)
    gateway.start(start(world, people[0].character_id, duration=60), world, people)
    result = gateway.advance_to_next_boundary(
        boundary(world, horizon=at + timedelta(minutes=1)), world, people,
    )
    assert result["elapsed_seconds"] == 60
    assert world.simulation_tick == 1
    assert world.simulation_time == at + timedelta(minutes=1)
    assert _counts(store, world.world_id) == (0, 0, 0)
    assert len([store.load_character(person.character_id) for person in people]) == 12

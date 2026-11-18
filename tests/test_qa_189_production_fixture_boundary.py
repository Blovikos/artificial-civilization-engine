"""Issue #189 independent QA negative: fixture-mode cannot own a persisted production B world.

Expected: reopening a real Biology-installed world with test-only adapters must
be rejected before an unauthorized action can advance all twelve bodies.
This file is deliberately NOT xfail/skip and changes no owner tests or mechanics.
"""
from datetime import timedelta

import pytest

from app.simulation.resident_activity_lifecycle import (
    ActivityBlocked, ActivityStartV1, ActivityBoundaryV1,
    ResidentActivityLifecycleV1,
)
from test_core_biology_integration_v1 import integration


class UntrustedResources:
    contract_version = "core.biology_resources.v1"

    def authorize(self, c, world, actor, kind, claims):
        return None

    def capacity(self, c, world, actor, resource_key):
        return 1


class UntrustedPhysical:
    contract_version = "biology.physical_time.v1"

    def advance_all(self, people, seconds, at_utc):
        for actor in people:
            actor.body.energy = 0.4


class UntrustedDue:
    contract_version = "core.biology_no_due.v1"

    def next_due_at(self, c, world):
        return None

    def next_opportunity_at(self, c, world):
        return None

    def settle_progress(self, c, world, end_utc, seconds, boundary_id):
        return ()

    def settle_due(self, c, world, end_utc, boundary_id):
        return ()


class UntrustedCompletion:
    contract_version = "fixture-unapproved-completion-v1"

    def complete(self, c, world, actor, action):
        return ()


def test_production_b_world_cannot_be_reopened_with_fixture_adapters(tmp_path):
    store, world, people, _trusted = integration(tmp_path)
    before_time = world.simulation_time
    before_bodies = [p.model_dump_json() for p in people]

    fake = ResidentActivityLifecycleV1(
        store, UntrustedResources(), UntrustedPhysical(), UntrustedDue(),
        UntrustedCompletion(), fixture_mode=True,
    )
    # A production-world marker and 12 persisted Biology carries already exist.
    # Re-installation must never make these test adapters authoritative.
    try:
        fake.install_schema(world)
        fake.start(ActivityStartV1(
            world.world_id, "qa-forged-work", people[0].character_id,
            "work", before_time, 60,
        ), world, people)
    except ActivityBlocked:
        assert store.load_world(world.world_id).simulation_time == before_time
        assert [store.load_character(p.character_id).model_dump_json()
                for p in people] == before_bodies
        return

    advance = fake.advance_to_next_boundary(ActivityBoundaryV1(
        world.world_id, "qa-unsigned-interval", before_time, world.simulation_tick,
        before_time + timedelta(seconds=60),
    ), world, people)
    with store._connect() as c:
        actions = c.execute(
            "SELECT COUNT(*) FROM core_activity_actions_v1 WHERE action_id='qa-forged-work'"
        ).fetchone()[0]
        receipts = c.execute(
            "SELECT COUNT(*) FROM core_activity_boundaries_v1 WHERE boundary_id='qa-unsigned-interval'"
        ).fetchone()[0]
    assert actions == 1 and receipts == 1 and advance["elapsed_seconds"] == 60
    assert store.load_world(world.world_id).simulation_time == before_time + timedelta(seconds=60)
    assert all(store.load_character(p.character_id).body.energy == 0.4 for p in people)
    pytest.fail(
        "production B world accepted fixture_mode=True forged work and an "
        "unsigned 60-second, 12-body write despite persisted Biology carries"
    )

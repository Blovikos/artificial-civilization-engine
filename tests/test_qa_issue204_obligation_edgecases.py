"""QA #204 new orphan-obligation / corrupted-identity negative controls.

These complement, and do not modify, the six original QA #205 tests.
Corruption is privileged test-only SQLite fault injection; residents cannot edit SQL.
"""
from hashlib import sha256

import pytest

from app.simulation.causal_time import V3_START_UTC, WorldIntervalBlocked
from app.simulation.resident_activity_lifecycle import ActivityBlocked
from app.simulation.v3_day_evidence import CONTRACT
from test_resident_activity_lifecycle import enabled, start
from test_six_firm_transactional_time import _six_firms


def fingerprint(store):
    with store._connect() as c:
        return sha256("\n".join(c.iterdump()).encode("utf-8")).hexdigest()


def residents(store):
    return tuple(
        store.load_character(f"resident-{i:03d}").model_dump_json()
        for i in range(12)
    )


def test_b_cached_replay_rejects_orphan_rc3_obligation_without_state_change(tmp_path):
    store, world, people, lifecycle = enabled(tmp_path)
    request = start(world, people[0].character_id)
    accepted = lifecycle.start(request, world, people)
    assert accepted["status"] == "active"
    with store._connect() as c:
        c.execute(
            """INSERT INTO core_v3_day_evidence_obligation_v1
               (world_id,contract_version,start_utc) VALUES(?,?,?)""",
            (world.world_id, CONTRACT, V3_START_UTC.isoformat()),
        )
        assert c.execute(
            "SELECT COUNT(*) FROM core_v3_day_evidence_enrollment_v1 WHERE world_id=?",
            (world.world_id,),
        ).fetchone()[0] == 0
    sql_before = fingerprint(store)
    world_before = world.model_dump_json()
    people_before = tuple(p.model_dump_json() for p in people)

    with pytest.raises(ActivityBlocked, match="RC3|enroll|writer"):
        lifecycle.start(request, world, people)

    assert fingerprint(store) == sql_before
    assert world.model_dump_json() == world_before
    assert tuple(p.model_dump_json() for p in people) == people_before


def test_rc3_corrupt_durable_obligation_refuses_dispatch_without_any_sql_delta(tmp_path):
    fixture = _six_firms(tmp_path / "corrupt-obligation", h=6, fee=0)
    dispatcher = fixture.dispatcher()
    wid = fixture.world.world_id
    with fixture.store._connect() as c:
        assert c.execute(
            """UPDATE core_v3_day_evidence_obligation_v1
               SET start_utc=? WHERE world_id=?""",
            ("2035-01-02T00:00:00+00:00", wid),
        ).rowcount == 1
    before_sql = fingerprint(fixture.store)
    before_world = fixture.store.load_world(wid)
    before_people = residents(fixture.store)

    with pytest.raises(WorldIntervalBlocked, match="enrollment|evidence|marker|Invalid"):
        dispatcher.step()

    assert fingerprint(fixture.store) == before_sql
    assert fixture.store.load_world(wid) == before_world
    assert residents(fixture.store) == before_people


def test_rc3_history_prevents_legacy_downgrade_after_both_markers_deleted(tmp_path):
    fixture = _six_firms(tmp_path / "history-obligation", h=6, fee=0)
    dispatcher = fixture.dispatcher()
    dispatcher.step()  # Genuine Core opening evidence, never fabricated by QA.
    wid = fixture.world.world_id
    with fixture.store._connect() as c:
        assert c.execute(
            "SELECT COUNT(*) FROM core_v3_day_boundaries_v1 WHERE world_id=?",
            (wid,),
        ).fetchone()[0] >= 1
        for table in (
            "core_v3_day_evidence_enrollment_v1",
            "core_v3_day_evidence_obligation_v1",
        ):
            assert c.execute(
                f"DELETE FROM {table} WHERE world_id=?", (wid,)
            ).rowcount == 1
    before_sql = fingerprint(fixture.store)
    before_world = fixture.store.load_world(wid)
    before_people = residents(fixture.store)

    with pytest.raises(WorldIntervalBlocked, match="enrollment|evidence|history|marker"):
        dispatcher.step()

    assert fingerprint(fixture.store) == before_sql
    assert fixture.store.load_world(wid) == before_world
    assert residents(fixture.store) == before_people

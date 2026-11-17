"""Biology #97: production finite-source adapter on top of Core #102 gateway.

All tests use actual renewable/organization tables, snapshot persistence and
SimulationEngine, not a fake material authority or a paid LLM.
"""
from datetime import timedelta

import pytest

from app.domain.models import ActionProposal, EventType, PhysicalConditionState
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.engine import SimulationEngine
from app.simulation.renewable_resources import RenewableResourceEngine
from app.simulation.timed_renewable_harvest import TimedRenewableHarvestAuthority
from test_enterprise_operations import scenario


def _case(tmp_path, *, initial=5, renewal=2, configure=True):
    tmp_path.mkdir(parents=True, exist_ok=True)
    (store, world, now, chars, _, _, _, orgs, seller, buyer,
     sfac, bfac, _, _) = scenario(tmp_path)
    person = chars[0]  # seller is founder of seller organization
    person.body.weight_kg = 70.0
    person.body.physical_condition = PhysicalConditionState(
        skeletal_muscle_mass_kg=25.0, fat_mass_kg=15.0,
        strength_capacity=0.5, endurance_capacity=0.5,
    )
    store.save_character(person)
    if configure:
        world.properties["timed_harvest_epoch_utc_v1"] = now.replace(
            hour=0, minute=0, second=0, microsecond=0,
        ).isoformat()
        world.properties["timed_harvest_physics_v1"] = {
            "grain|kg": {
                "seconds_per_unit": 900,
                "max_duration_seconds": 14400,
                "labor_intensity": 0.5,
                "minimum_health": 0.3,
                "minimum_energy": 0.1,
                "maximum_hunger": 0.9,
                "maximum_thirst": 0.9,
                "maximum_acute_fatigue": 0.9,
            },
        }
        store.save_world(world)
    natural = RenewableResourceEngine(store)
    source = natural.create_source(
        world.world_id, "town", "grain", "kg",
        capacity=5, initial_quantity=initial, regeneration_per_day=renewal,
    )
    natural.advance_day(source.source_id, 0, now)
    return store, world, chars, orgs, seller, buyer, sfac, bfac, natural, source


def _proposal(world, source, seller, facility, *,
              action_id="bio-harvest-1", quantity=2, **updates):
    parameters = {
        "source_id": source.source_id,
        "organization_id": seller.organization_id,
        "facility_id": facility.facility_id,
        "local_day": 0,
        "quantity": quantity,
    }
    parameters.update(updates)
    return ActionProposal(
        action_id=action_id, world_id=world.world_id,
        actor_character_id="seller", action_type="harvest_renewable",
        parameters=parameters,
    )


def _run(store, world, people, proposal, *, authority=None):
    return SimulationEngine(
        store, timed_harvest_authority=authority or TimedRenewableHarvestAuthority(),
    ).step(world, people[0], proposal, world_characters=people)


def _journal_counts(store, source):
    with store._connect() as c:
        harvests = c.execute(
            "SELECT COUNT(*) FROM renewable_harvests WHERE source_id=?",
            (source.source_id,),
        ).fetchone()[0]
        timed = c.execute("SELECT COUNT(*) FROM timed_harvest_actions_v1").fetchone()[0]
        return harvests, timed


def test_real_source_extraction_charges_everybody_one_interval_and_actor_load(tmp_path):
    store, world, people, orgs, seller, _, sfac, _, natural, source = _case(tmp_path)
    before = world.simulation_time
    ages = [p.body.age_days for p in people]
    start_stock = natural.audit_source(source.source_id)
    other_energy = people[1].body.energy
    prior_owned = sum(s.quantity for s in orgs.list_resources(seller.organization_id))
    response = _run(store, world, people, _proposal(world, source, seller, sfac))
    assert response.result.accepted
    assert world.simulation_time == before + timedelta(seconds=1800)
    assert world.simulation_tick == 1
    assert [p.body.age_days for p in people] == pytest.approx(
        [age + 1800 / 86400 for age in ages],
    )
    assert people[1].body.energy == pytest.approx(other_energy - 0.01)
    assert people[0].body.energy == pytest.approx(1 - 0.01 - 0.03)
    assert people[0].body.physical_condition.acute_fatigue > 0.0
    assert people[0].body.hunger == pytest.approx(0.015)
    assert store.load_world(world.world_id) == world
    assert all(store.load_character(p.character_id).body == p.body for p in people)
    assert natural.audit_source(source.source_id) == {
        **start_stock, "harvested_quantity": 2, "closing_quantity": 3,
    }
    assert sum(s.quantity for s in orgs.list_resources(seller.organization_id)) == prior_owned + 2
    assert _journal_counts(store, source) == (1, 1)
    record = next(e for e in store.list_events(world.world_id)
                  if e.event_type == EventType.NATURAL_RESOURCE_HARVESTED)
    assert record.correlation_id == "bio-harvest-1"
    assert record.payload["quantity"] == 2
    assert record.payload["unit"] == "kg"
    assert record.event_id in response.result.resulting_event_ids
    assert len(response.result.resulting_event_ids) == 2
    executed = next(e for e in store.list_events(world.world_id)
                    if e.event_type == EventType.ACTION_EXECUTED
                    and e.correlation_id == "bio-harvest-1")
    assert executed.payload["labor_intensity"] == 0.5
    with store._connect() as c:
        assert c.execute(
            "SELECT receipt_json FROM timed_harvest_actions_v1 WHERE action_id=?",
            ("bio-harvest-1",),
        ).fetchone() is not None
        assert c.execute(
            "SELECT stack_json FROM organization_resources WHERE stack_id=?",
            (record.payload["stack_id"],),
        ).fetchone() is not None


@pytest.mark.parametrize("changes", [
    {"quantity": 0}, {"quantity": True}, {"quantity": 6},
    {"local_day": 1}, {"source_id": "not-a-source"},
    {"organization_id": "not-an-organization"},
    {"facility_id": "not-a-facility"},
    {"duration_seconds": 1},
])
def test_missing_stock_wrong_identity_and_untrusted_parameters_rejected(tmp_path, changes):
    store, world, people, _, seller, _, sfac, _, natural, source = _case(tmp_path)
    attempt = _proposal(world, source, seller, sfac, **changes)
    result = _run(store, world, people, attempt)
    assert not result.result.accepted
    assert natural.get_source(source.source_id).available_quantity == 5
    assert _journal_counts(store, source) == (0, 0)


def test_zero_stock_stale_day_rights_and_location_refuse_without_material(tmp_path):
    store, world, people, orgs, seller, buyer, sfac, bfac, natural, source = _case(
        tmp_path, initial=0,
    )
    assert not _run(store, world, people, _proposal(world, source, seller, sfac)).result.accepted
    assert _journal_counts(store, source) == (0, 0)

    # Manager authority cannot be borrowed from another organization.
    attempted = _proposal(
        world, source, seller, sfac, action_id="wrong-manager",
        organization_id=buyer.organization_id, facility_id=bfac.facility_id,
    )
    assert not _run(store, world, people, attempted).result.accepted
    people[0].body.location_id = "elsewhere"
    store.save_character(people[0])
    assert not _run(
        store, world, people,
        _proposal(world, source, seller, sfac, action_id="remote"),
    ).result.accepted
    assert _journal_counts(store, source) == (0, 0)
    assert natural.audit_source(source.source_id)["closing_quantity"] == 0


@pytest.mark.parametrize("change", [
    {"energy": 0.09}, {"health": 0.1}, {"hunger": 0.95},
    {"thirst": 0.95}, {"fatigue": 0.95},
    {"energy": 0.12},  # preflight end-state cannot sustain 2 units
    {"no_profile": True},
])
def test_bodily_inability_and_predicted_exhaustion_reject(tmp_path, change):
    store, world, people, _, seller, _, sfac, _, natural, source = _case(tmp_path)
    body = people[0].body
    for name, value in change.items():
        if name == "fatigue":
            body.physical_condition.acute_fatigue = value
        elif name == "no_profile":
            body.physical_condition = None
        else:
            setattr(body, name, value)
    store.save_character(people[0])
    result = _run(store, world, people, _proposal(world, source, seller, sfac))
    assert not result.result.accepted
    assert natural.get_source(source.source_id).available_quantity == 5
    assert _journal_counts(store, source) == (0, 0)


def test_calendar_boundary_and_unadvanced_day_fail_closed(tmp_path):
    store, world, people, _, seller, _, sfac, _, natural, source = _case(tmp_path)
    world.simulation_time = world.simulation_time.replace(hour=23, minute=45)
    store.save_world(world)
    attempt = _proposal(world, source, seller, sfac)
    assert not _run(store, world, people, attempt).result.accepted
    assert _journal_counts(store, source) == (0, 0)

    store, world, people, _, seller, _, sfac, _, natural, source = _case(
        tmp_path / "other",
    )
    # A checkpoint cannot authorize day 1 extraction while world remains day 0.
    natural.advance_day(source.source_id, 1, world.simulation_time + timedelta(days=1))
    assert not _run(store, world, people, _proposal(world, source, seller, sfac)).result.accepted
    assert _journal_counts(store, source) == (0, 0)


def test_replay_after_restart_is_exact_and_cannot_debit_twice(tmp_path):
    store, world, people, _, seller, _, sfac, _, natural, source = _case(tmp_path)
    proposal = _proposal(world, source, seller, sfac)
    original = _run(store, world, people, proposal)
    assert original.result.accepted
    prior_time = world.simulation_time
    prior_energy = people[0].body.energy
    restarted = SQLiteStore(store.database_path)
    restarted.initialize()
    saved_world = restarted.load_world(world.world_id)
    saved_people = [restarted.load_character(p.character_id) for p in people]
    replayed = _run(restarted, saved_world, saved_people, proposal)
    assert replayed.result == original.result
    assert replayed.events == []
    assert saved_world.simulation_time == prior_time
    assert saved_people[0].body.energy == prior_energy
    assert natural.get_source(source.source_id).available_quantity == 3
    assert _journal_counts(store, source) == (1, 1)
    with pytest.raises(ValueError, match="changed"):
        _run(restarted, saved_world, saved_people,
             _proposal(world, source, seller, sfac, quantity=1))
    assert _journal_counts(store, source) == (1, 1)


def test_after_material_write_fault_rolls_back_body_source_and_receipt(tmp_path):
    store, world, people, orgs, seller, _, sfac, _, natural, source = _case(tmp_path)
    baseline_events = len(store.list_events(world.world_id))
    body_before = people[0].body.model_dump_json()
    owned_before = len(orgs.list_resources(seller.organization_id))

    class FailAfterTransfer(TimedRenewableHarvestAuthority):
        def settle(self, *args):
            super().settle(*args)
            raise RuntimeError("injected after finite transfer")

    with pytest.raises(RuntimeError, match="injected"):
        _run(store, world, people, _proposal(world, source, seller, sfac),
             authority=FailAfterTransfer())
    assert world.simulation_tick == 0
    assert store.load_world(world.world_id).simulation_tick == 0
    assert store.load_character("seller").body.model_dump_json() == body_before
    assert natural.get_source(source.source_id).available_quantity == 5
    assert len(orgs.list_resources(seller.organization_id)) == owned_before
    assert len(store.list_events(world.world_id)) == baseline_events
    assert store.get_action_result("bio-harvest-1") is None
    assert _journal_counts(store, source) == (0, 0)


def test_explicit_opt_in_old_snapshots_and_voluntary_refusal(tmp_path):
    store, world, people, _, seller, _, sfac, _, natural, source = _case(
        tmp_path, configure=False,
    )
    # v1 world snapshot is still readable; it is not silently migrated to
    # guessed physiological coefficients or a guessed calendar.
    assert store.load_world(world.world_id).schema_version == 1
    denied = _run(store, world, people, _proposal(world, source, seller, sfac))
    assert not denied.result.accepted
    assert _journal_counts(store, source) == (0, 0)
    legacy = natural.harvest(
        source.source_id, seller.organization_id, "seller",
        sfac.facility_id, 0, 1, world.simulation_time,
    )
    assert legacy.quantity == 1
    assert _journal_counts(store, source) == (1, 0)

    # A voluntary non-harvest remains a normal Core action, without a hidden
    # harvest scheduler, material transfer or biological bonus.
    store2, world2, people2, _, seller2, _, sfac2, _, natural2, source2 = _case(
        tmp_path / "refusal",
    )
    declined = ActionProposal(
        action_id="no-harvest", world_id=world2.world_id,
        actor_character_id="seller", action_type="wait", parameters={},
    )
    _run(store2, world2, people2, declined)
    assert _journal_counts(store2, source2) == (0, 0)
    assert natural2.get_source(source2.source_id).available_quantity == 5


def test_invalid_physics_and_corrupt_material_provenance_fail_closed(tmp_path):
    store, world, people, _, seller, _, sfac, _, natural, source = _case(tmp_path)
    world.properties["timed_harvest_physics_v1"]["grain|kg"]["labor_intensity"] = float("nan")
    store.save_world(world)
    rejected = _run(store, world, people, _proposal(world, source, seller, sfac))
    assert not rejected.result.accepted
    assert natural.get_source(source.source_id).available_quantity == 5

    # A new test world with a journal mismatch must never mint inventory.
    store2, world2, people2, _, seller2, _, sfac2, _, natural2, source2 = _case(
        tmp_path / "tampered",
    )
    with store2._connect() as c:
        raw = natural2._source(c, source2.source_id)
        fake = raw.model_copy(update={"opening_quantity": None})
        c.execute("UPDATE renewable_sources SET source_json=? WHERE source_id=?",
                  (fake.model_dump_json(), source2.source_id))
    denied = _run(store2, world2, people2,
                  _proposal(world2, source2, seller2, sfac2))
    assert not denied.result.accepted
    assert _journal_counts(store2, source2) == (0, 0)


def test_regeneration_checkpoint_after_real_elapsed_day_stays_finite(tmp_path):
    store, world, people, _, seller, _, sfac, _, natural, source = _case(
        tmp_path, initial=2, renewal=2,
    )
    # A real Core sleep action, not setting or incrementing a second clock,
    # advances the global world to virtual day 1 before regeneration.
    world.properties["sleep_duration_seconds"] = 16 * 3600
    store.save_world(world)
    assert _run(
        store, world, people, _proposal(world, source, seller, sfac),
    ).result.accepted
    assert natural.get_source(source.source_id).available_quantity == 0
    sleep = ActionProposal(
        action_id="bio-sleep-between-days", world_id=world.world_id,
        actor_character_id="seller", action_type="sleep", parameters={},
    )
    assert _run(store, world, people, sleep).result.accepted
    assert world.simulation_time.day == 4
    assert natural.advance_day(source.source_id, 1, world.simulation_time) == 2
    second = _run(
        store, world, people,
        _proposal(world, source, seller, sfac, action_id="bio-harvest-day-1",
                  quantity=1, local_day=1),
    )
    assert second.result.accepted
    assert _journal_counts(store, source) == (2, 2)
    assert natural.audit_source(source.source_id) == {
        "source_id": source.source_id, "resource_type": "grain",
        "unit": "kg", "opening_quantity": 2, "regenerated_quantity": 2,
        "harvested_quantity": 3, "closing_quantity": 1,
        "capacity": 5, "days_advanced": 2,
    }


def test_settlement_rechecks_stock_changed_after_preflight(tmp_path):
    store, world, people, _, seller, buyer, sfac, bfac, natural, source = _case(
        tmp_path,
    )

    class RacingAuthority(TimedRenewableHarvestAuthority):
        def authorize(self, world, actor, request, store):
            terms = super().authorize(world, actor, request, store)
            # A separate valid old-style consumer extracts in the gap between
            # preflight and Core's BEGIN IMMEDIATE. That extraction persists;
            # the now-unfulfillable timed action must roll back completely.
            natural.harvest(
                source.source_id, buyer.organization_id, "buyer",
                bfac.facility_id, 0, 4, world.simulation_time,
            )
            return terms

    initial_body = store.load_character("seller").body
    with pytest.raises(ValueError, match="Insufficient finite source stock"):
        _run(store, world, people, _proposal(world, source, seller, sfac),
             authority=RacingAuthority())
    assert world.simulation_tick == 0
    assert store.load_world(world.world_id).simulation_tick == 0
    assert store.load_character("seller").body == initial_body
    assert natural.audit_source(source.source_id)["closing_quantity"] == 1
    assert natural.audit_source(source.source_id)["harvested_quantity"] == 4
    assert _journal_counts(store, source) == (1, 0)
    assert store.get_action_result("bio-harvest-1") is None


def test_active_remote_facility_does_not_grant_local_harvest(tmp_path):
    store, world, people, orgs, seller, _, sfac, _, natural, source = _case(tmp_path)
    remote = orgs.register_facility(
        seller.organization_id, "seller", "elsewhere",
        "Remote site", "mill", occurred_at=world.simulation_time,
    )
    result = _run(
        store, world, people,
        _proposal(world, source, seller, sfac,
                  facility_id=remote.facility_id),
    )
    assert not result.result.accepted
    assert _journal_counts(store, source) == (0, 0)
    assert natural.audit_source(source.source_id)["closing_quantity"] == 5


@pytest.mark.parametrize("damage", [
    "future_replacement", "negative_replacement", "deleted_day_zero",
    "extra_future", "invented_day_zero_growth",
])
def test_corrupted_regeneration_day_index_is_rejected_before_material_credit(tmp_path, damage):
    """QA #99 P2: equal COUNT/SUM is not evidence of a continuous day journal."""
    store, world, people, orgs, seller, _, facility, _, natural, source = _case(tmp_path)
    owned_before = [(s.stack_id, s.quantity)
                    for s in orgs.list_resources(seller.organization_id)]
    start = world.simulation_time
    with store._connect() as c:
        if damage == "future_replacement":
            c.execute(
                "UPDATE renewable_regeneration SET day=999 WHERE source_id=? AND day=0",
                (source.source_id,),
            )
        elif damage == "negative_replacement":
            c.execute(
                "UPDATE renewable_regeneration SET day=-1 WHERE source_id=? AND day=0",
                (source.source_id,),
            )
        elif damage == "deleted_day_zero":
            c.execute("DELETE FROM renewable_regeneration WHERE source_id=?",
                      (source.source_id,))
        elif damage == "extra_future":
            c.execute("INSERT INTO renewable_regeneration VALUES(?,?,?)",
                      (source.source_id, 999, 0))
        elif damage == "invented_day_zero_growth":
            c.execute(
                "UPDATE renewable_regeneration SET generated_quantity=1 WHERE source_id=? AND day=0",
                (source.source_id,),
            )
    if damage == "future_replacement":
        with store._connect() as c:
            rows = c.execute(
                "SELECT day, generated_quantity FROM renewable_regeneration WHERE source_id=?",
                (source.source_id,),
            ).fetchall()
            assert [(r["day"], r["generated_quantity"]) for r in rows] == [(999, 0)]

    rejected = _run(store, world, people, _proposal(
        world, source, seller, facility, action_id=f"bad-day-{damage}",
    ))
    assert rejected.result.accepted is False
    assert rejected.result.failure_code == "harvest_preflight_rejected"
    assert natural.get_source(source.source_id).available_quantity == 5
    assert _journal_counts(store, source) == (0, 0)
    assert [(s.stack_id, s.quantity)
            for s in orgs.list_resources(seller.organization_id)] == owned_before
    assert not any(e.event_type == EventType.NATURAL_RESOURCE_HARVESTED
                   for e in rejected.events)
    # Core's ordinary rejected-action tick remains: no accepted harvest interval
    # (1800 s), labor intensity or material settlement is charged.
    assert world.simulation_time == start + timedelta(seconds=world.tick_duration_seconds)
    assert people[0].body.physical_condition.acute_fatigue == 0
    with pytest.raises(AssertionError, match="regeneration|checkpoints"):
        natural.audit_source(source.source_id)


def test_future_day_replaces_real_day_one_even_with_matching_counts_and_sums(tmp_path):
    """A valid day-0 + day-1 journal becomes invalid if day 1 is forged."""
    store, world, people, _, seller, _, facility, _, natural, source = _case(
        tmp_path, initial=2, renewal=2,
    )
    world.properties["sleep_duration_seconds"] = 16 * 3600
    store.save_world(world)
    sleep = ActionProposal(
        action_id="cross-to-day-one", world_id=world.world_id,
        actor_character_id="seller", action_type="sleep", parameters={},
    )
    assert _run(store, world, people, sleep).result.accepted
    assert natural.advance_day(source.source_id, 1, world.simulation_time) == 2
    assert natural.audit_source(source.source_id)["regenerated_quantity"] == 2
    with store._connect() as c:
        c.execute("UPDATE renewable_regeneration SET day=999 WHERE source_id=? AND day=1",
                  (source.source_id,))
    rejected = _run(store, world, people, _proposal(
        world, source, seller, facility,
        action_id="forged-day-one", quantity=1, local_day=1,
    ))
    assert rejected.result.failure_code == "harvest_preflight_rejected"
    assert natural.get_source(source.source_id).available_quantity == 4
    assert _journal_counts(store, source) == (0, 0)
    with pytest.raises(AssertionError, match="contiguous"):
        natural.audit_source(source.source_id)


def test_duplicate_day_is_rejected_by_persisted_primary_key(tmp_path):
    """SQLite's (source_id,day) key forbids duplicate regeneration receipts."""
    import sqlite3

    store, _, _, _, _, _, _, _, _, source = _case(tmp_path)
    with pytest.raises(sqlite3.IntegrityError):
        with store._connect() as c:
            c.execute("INSERT INTO renewable_regeneration VALUES(?,?,?)",
                      (source.source_id, 0, 0))


def test_journal_corruption_after_authorize_rolls_back_whole_timed_action(tmp_path):
    """Settlement rechecks the journal under Core's lock before any source debit."""
    store, world, people, orgs, seller, _, facility, _, natural, source = _case(tmp_path)
    old_world = store.load_world(world.world_id)
    old_bodies = {p.character_id: store.load_character(p.character_id).body.model_dump_json()
                  for p in people}
    old_stacks = [(s.stack_id, s.quantity)
                  for s in orgs.list_resources(seller.organization_id)]
    events_before = len(store.list_events(world.world_id))

    class CorruptBetweenPreflightAndSettlement(TimedRenewableHarvestAuthority):
        def authorize(self, world, actor, request, store):
            terms = super().authorize(world, actor, request, store)
            with store._connect() as connection:
                connection.execute(
                    "UPDATE renewable_regeneration SET day=999 WHERE source_id=? AND day=0",
                    (request.source_id,),
                )
            return terms

    from app.simulation.renewable_resources import RenewableResourceError
    with pytest.raises(RenewableResourceError, match="contiguous"):
        _run(store, world, people, _proposal(
            world, source, seller, facility, action_id="tampered-in-race",
        ), authority=CorruptBetweenPreflightAndSettlement())
    assert store.load_world(world.world_id) == old_world
    assert world == old_world
    assert {p.character_id: store.load_character(p.character_id).body.model_dump_json()
            for p in people} == old_bodies
    assert [(s.stack_id, s.quantity)
            for s in orgs.list_resources(seller.organization_id)] == old_stacks
    assert len(store.list_events(world.world_id)) == events_before
    assert natural.get_source(source.source_id).available_quantity == 5
    assert _journal_counts(store, source) == (0, 0)
    assert store.get_action_result("tampered-in-race") is None
    # The externally corrupted journal is not silently repaired by rollback.
    with pytest.raises(AssertionError, match="contiguous"):
        natural.audit_source(source.source_id)


@pytest.mark.parametrize("damage", [
    "indexed_day", "indexed_source", "indexed_organization", "indexed_harvest_id",
    "json_day", "json_source", "json_organization", "json_harvest_id",
])
def test_corrupted_harvest_receipt_identity_denies_second_transfer(tmp_path, damage):
    """QA #111 P2: SQL and JSON identities must match despite unchanged totals."""
    import json

    store, world, people, orgs, seller, _, facility, _, natural, source = _case(tmp_path)
    first = _run(store, world, people, _proposal(
        world, source, seller, facility, action_id="one-genuine-harvest",
    ))
    assert first.result.accepted
    baseline_stock = natural.get_source(source.source_id).available_quantity
    baseline_stacks = [(x.stack_id, x.quantity)
                       for x in orgs.list_resources(seller.organization_id)]
    with store._connect() as c:
        row = c.execute(
            "SELECT harvest_id, harvest_json FROM renewable_harvests WHERE source_id=?",
            (source.source_id,),
        ).fetchone()
        if damage.startswith("indexed_"):
            field, forged = {
                "indexed_day": ("day", 999),
                "indexed_source": ("source_id", "forged-source"),
                "indexed_organization": ("organization_id", "forged-org"),
                "indexed_harvest_id": ("harvest_id", "forged-harvest"),
            }[damage]
            c.execute(
                f"UPDATE renewable_harvests SET {field}=? WHERE harvest_id=?",
                (forged, row["harvest_id"]),
            )
        else:
            payload = json.loads(row["harvest_json"])
            field, forged = {
                "json_day": ("day", 999),
                "json_source": ("source_id", "forged-source"),
                "json_organization": ("organization_id", "forged-org"),
                "json_harvest_id": ("harvest_id", "forged-harvest"),
            }[damage]
            payload[field] = forged
            c.execute(
                "UPDATE renewable_harvests SET harvest_json=? WHERE harvest_id=?",
                (json.dumps(payload), row["harvest_id"]),
            )

    second = _run(store, world, people, _proposal(
        world, source, seller, facility, action_id=f"duplicate-after-{damage}",
    ))
    assert not second.result.accepted
    assert second.result.failure_code == "harvest_preflight_rejected"
    assert natural.get_source(source.source_id).available_quantity == baseline_stock
    assert [(x.stack_id, x.quantity)
            for x in orgs.list_resources(seller.organization_id)] == baseline_stacks
    assert _journal_counts(store, source)[1] == 1
    assert not any(e.event_type == EventType.NATURAL_RESOURCE_HARVESTED
                   for e in second.events)
    with pytest.raises(AssertionError, match="journal|reconcile"):
        natural.audit_source(source.source_id)



def test_corrupted_harvest_index_is_detected_inside_core_settlement(tmp_path):
    """An accepted preflight cannot bypass the Core transaction's revalidation."""
    from app.simulation.renewable_resources import RenewableResourceError

    store, world, people, orgs, seller, buyer, sfac, bfac, natural, source = _case(tmp_path)
    first = natural.harvest(
        source.source_id, buyer.organization_id, "buyer", bfac.facility_id,
        0, 1, world.simulation_time,
    )
    assert first.day == 0
    old_world = store.load_world(world.world_id)
    old_bodies = {p.character_id: store.load_character(p.character_id).body.model_dump_json()
                  for p in people}
    old_events = len(store.list_events(world.world_id))
    old_stock = natural.get_source(source.source_id).available_quantity
    old_stacks = [(x.stack_id, x.quantity)
                  for x in orgs.list_resources(seller.organization_id)]

    class CorruptAfterAuthorize(TimedRenewableHarvestAuthority):
        def authorize(self, world, actor, request, store):
            terms = super().authorize(world, actor, request, store)
            with store._connect() as c:
                c.execute(
                    "UPDATE renewable_harvests SET day=999 WHERE harvest_id=?",
                    (first.harvest_id,),
                )
            return terms

    with pytest.raises(RenewableResourceError, match="harvest journal"):
        _run(store, world, people, _proposal(
            world, source, seller, sfac, action_id="locked-harvest-day-forgery",
        ), authority=CorruptAfterAuthorize())
    assert store.load_world(world.world_id) == old_world
    assert world == old_world
    assert {p.character_id: store.load_character(p.character_id).body.model_dump_json()
            for p in people} == old_bodies
    assert len(store.list_events(world.world_id)) == old_events
    assert natural.get_source(source.source_id).available_quantity == old_stock
    assert [(x.stack_id, x.quantity)
            for x in orgs.list_resources(seller.organization_id)] == old_stacks
    assert store.get_action_result("locked-harvest-day-forgery") is None


def test_legacy_replay_refuses_corrupted_harvest_day_and_distinct_firms_allowed(tmp_path):
    """Index corruption cannot reopen legacy claims; two firms may harvest fairly."""
    from app.simulation.renewable_resources import RenewableResourceError

    store, world, _, _, seller, buyer, sfac, bfac, natural, source = _case(tmp_path)
    first = natural.harvest(
        source.source_id, seller.organization_id, "seller",
        sfac.facility_id, 0, 2, world.simulation_time,
    )
    second = natural.harvest(
        source.source_id, buyer.organization_id, "buyer",
        bfac.facility_id, 0, 1, world.simulation_time,
    )
    assert first.harvest_id != second.harvest_id
    assert natural.audit_source(source.source_id)["harvested_quantity"] == 3
    with store._connect() as c:
        c.execute(
            "UPDATE renewable_harvests SET day=999 WHERE harvest_id=?",
            (first.harvest_id,),
        )
    with pytest.raises(RenewableResourceError, match="harvest journal"):
        natural.harvest(
            source.source_id, seller.organization_id, "seller",
            sfac.facility_id, 0, 2, world.simulation_time,
        )
    assert natural.get_source(source.source_id).available_quantity == 2

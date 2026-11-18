"""Issue #130: pre-outcome Biology checks for the opt-in Research v3 physics.

These are finite-source/Core integration probes, not completed v3 worlds or
validation of uncalibrated human physiology. They do not alter global rates.
"""
from datetime import timedelta
from math import sqrt

import pytest

from app.domain.models import BodyState, CharacterState, PhysicalConditionState
from app.simulation.physical_adaptation import PhysicalAdaptationEngine
from app.simulation.renewable_resources import RenewableResourceEngine
from test_timed_renewable_harvest import _case, _proposal, _run


PHI_V3 = {
    "seconds_per_unit": 600,
    "max_duration_seconds": 3600,
    "labor_intensity": 0.5,
    "minimum_health": 0.3,
    "minimum_energy": 0.1,
    "maximum_hunger": 0.9,
    "maximum_thirst": 0.9,
    "maximum_acute_fatigue": 0.9,
}


def _v3_physical_case(tmp_path, *, low_energy=False, renewal=6):
    store, world, people, orgs, seller, _, facility, _, natural, _ = _case(tmp_path)
    assert world.tick_duration_seconds == 60  # Core's ordinary denial fixture.
    for index in range(8):
        person = CharacterState(
            character_id=f"v3-additional-{index:02d}",
            world_id=world.world_id,
            name=f"V3 additional resident {index}",
            body=BodyState(location_id="town"),
        )
        people.append(person)
    assert len(people) == len({p.character_id for p in people}) == 12
    for person in people:
        person.body.weight_kg = 70.0
        person.body.energy = 0.15 if low_energy else 1.0
        person.body.physical_condition = PhysicalConditionState(
            skeletal_muscle_mass_kg=25.0, fat_mass_kg=15.0,
            strength_capacity=0.5, endurance_capacity=0.5,
        )
        store.save_character(person)
    world.properties["timed_harvest_physics_v1"]["grain|units"] = dict(PHI_V3)
    store.save_world(world)
    source = natural.create_source(
        world.world_id, "town", "grain", "units",
        capacity=12, initial_quantity=6, regeneration_per_day=renewal,
    )
    assert natural.advance_day(source.source_id, 0, world.simulation_time) == 0
    return store, world, people, seller, facility, natural, source


@pytest.mark.parametrize("quantity", [1, 6])
def test_v3_phi_half_accepted_harvest_charges_twelve_once(tmp_path, quantity):
    store, world, people, seller, facility, natural, source = (
        _v3_physical_case(tmp_path)
    )
    start = world.simulation_time
    original = {person.character_id: person.body.model_copy(deep=True)
                for person in people}
    proposal = _proposal(
        world, source, seller, facility, quantity=quantity,
        action_id=f"v3-biology-q{quantity}",
    )
    step = _run(store, world, people, proposal)
    assert step.result.accepted
    elapsed = 600 * quantity
    hours = elapsed / 3600
    ordinary_energy = 0.02 * hours
    labor_energy = 0.01 * quantity
    assert world.simulation_time == start + timedelta(seconds=elapsed)
    assert world.simulation_tick == 1
    assert natural.audit_source(source.source_id)["closing_quantity"] == 6 - quantity

    for person in people:
        before = original[person.character_id]
        after = person.body
        is_actor = person.character_id == "seller"
        assert after.age_days == pytest.approx(before.age_days + elapsed / 86400)
        assert after.hunger == pytest.approx(before.hunger + 0.03 * hours)
        assert after.thirst == pytest.approx(before.thirst + 0.05 * hours)
        assert after.energy == pytest.approx(
            before.energy - ordinary_energy - (labor_energy if is_actor else 0)
        )
        assert after.physical_condition.acute_fatigue == pytest.approx(
            0.125 * sqrt(hours) if is_actor else 0
        )
        assert store.load_character(person.character_id).body == after


@pytest.mark.parametrize(
    ("quantity", "accepted"),
    [(1, True), (3, True), (4, False), (6, False)],
)
def test_v3_low_energy_preflight_is_physical_not_forced_work(
        tmp_path, quantity, accepted):
    store, world, people, seller, facility, natural, source = (
        _v3_physical_case(tmp_path, low_energy=True)
    )
    start = world.simulation_time
    proposal = _proposal(
        world, source, seller, facility, quantity=quantity,
        action_id=f"v3-low-energy-{quantity}",
    )
    step = _run(store, world, people, proposal)
    assert step.result.accepted is accepted
    elapsed = 600 * quantity if accepted else 60
    assert world.simulation_time == start + timedelta(seconds=elapsed)
    assert natural.audit_source(source.source_id)["closing_quantity"] == (
        6 - quantity if accepted else 6
    )
    expected_actor_energy = (
        0.15 - elapsed / 3600 * 0.02 -
        (0.01 * quantity if accepted else 0)
    )
    assert people[0].body.energy == pytest.approx(expected_actor_energy)
    for person in people[1:]:
        assert person.body.energy == pytest.approx(0.15 - elapsed / 3600 * 0.02)
        assert person.body.physical_condition.acute_fatigue == 0
    if not accepted:
        assert all(p.body.physical_condition.acute_fatigue == 0 for p in people)
        assert world.simulation_tick == 1


@pytest.mark.parametrize(
    ("intensity", "expected_energy_q1", "expected_energy_q6",
     "expected_fatigue_q1", "expected_fatigue_q6"),
    [
        (0.5, 0.01, 0.06, 0.125 / sqrt(6), 0.125),
        (5 / 6, 1 / 60, 0.10, (5 / 24) / sqrt(6), 5 / 24),
    ],
)
def test_v3_competing_intensities_are_distinct_uncalibrated_assumptions(
        intensity, expected_energy_q1, expected_energy_q6,
        expected_fatigue_q1, expected_fatigue_q6):
    engine = PhysicalAdaptationEngine()
    for quantity, expected_energy, expected_fatigue in [
        (1, expected_energy_q1, expected_fatigue_q1),
        (6, expected_energy_q6, expected_fatigue_q6),
    ]:
        body = BodyState(
            location_id="town", weight_kg=70,
            physical_condition=PhysicalConditionState(
                skeletal_muscle_mass_kg=25, fat_mass_kg=15,
            ),
        )
        energy_cost, update = engine.record_labor(
            body, intensity, 600 * quantity,
        )
        assert energy_cost == pytest.approx(expected_energy)
        assert body.physical_condition.acute_fatigue == pytest.approx(
            expected_fatigue
        )
        assert update is not None


@pytest.mark.parametrize("renewal", [0, 6])
def test_v3_r0_r6_only_change_bounded_post_opening_growth(tmp_path, renewal):
    _, world, _, seller, facility, natural, source = (
        _v3_physical_case(tmp_path, renewal=renewal)
    )
    opening = natural.audit_source(source.source_id)
    assert opening["opening_quantity"] == 6
    assert opening["capacity"] == 12
    assert opening["regenerated_quantity"] == 0
    harvest = natural.harvest(
        source.source_id, seller.organization_id, "seller", facility.facility_id,
        0, 6, world.simulation_time,
    )
    assert harvest.quantity == 6
    assert natural.advance_day(source.source_id, 1,
                               world.simulation_time + timedelta(days=1)) == renewal
    assert natural.advance_day(source.source_id, 2,
                               world.simulation_time + timedelta(days=2)) == renewal
    report = natural.audit_source(source.source_id)
    assert report["opening_quantity"] == 6
    assert report["regenerated_quantity"] == 2 * renewal
    assert report["harvested_quantity"] == 6
    assert report["closing_quantity"] == 2 * renewal
    assert report["capacity"] == 12

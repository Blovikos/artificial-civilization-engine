"""Issue #181: analytic v1 evolution must ignore arbitrary scheduler cuts."""
from copy import deepcopy

import pytest
from pydantic import ValidationError

from app.domain.models import BodyState, PhysicalConditionState, PhysicalDevelopmentProfile
from app.simulation.physical_adaptation import PhysicalAdaptationEngine
from app.simulation.physical_time_v1 import (
    PHYSICAL_TIME_CONTRACT_V1, PhysicalTimeCarryV1, PhysicalTimeEngineV1,
)


def body_for_overlap(index=0):
    return BodyState(
        location_id="room",
        age_days=45.0 + index,
        hunger=0.3 + index * 0.02,
        thirst=0.2 + index * 0.02,
        energy=0.4,
        health=0.85,
        height_cm=105.0,
        weight_kg=65.0,
        physical_development=PhysicalDevelopmentProfile(
            birth_height_cm=50, adult_height_cm=170, birth_weight_kg=3.3,
            adult_weight_kg=80, growth_end_age_days=100,
        ),
        physical_condition=PhysicalConditionState(
            skeletal_muscle_mass_kg=30.0,
            fat_mass_kg=16.0, strength_capacity=0.35, endurance_capacity=0.4,
            acute_fatigue=0.6, pending_strength_stimulus=10.0,
            pending_endurance_stimulus=6.0,
        ),
    )


def run(base, cuts):
    engine = PhysicalTimeEngineV1()
    body = deepcopy(base)
    carry = PhysicalTimeCarryV1()
    for seconds in cuts:
        result = engine.advance(body, carry, seconds)
        assert result.contract_version == PHYSICAL_TIME_CONTRACT_V1
        assert result.elapsed_seconds == seconds
    return body, carry


def compare_states(a, b, c1, c2):
    assert a.life_stage == b.life_stage
    for key in ("age_days", "hunger", "thirst", "energy", "height_cm", "weight_kg"):
        assert getattr(a, key) == pytest.approx(getattr(b, key), abs=1e-10, rel=1e-10)
    if a.physical_condition:
        for key in (
            "acute_fatigue", "pending_strength_stimulus", "pending_endurance_stimulus",
            "strength_capacity", "endurance_capacity", "skeletal_muscle_mass_kg",
            "fat_mass_kg",
        ):
            assert getattr(a.physical_condition, key) == pytest.approx(
                getattr(b.physical_condition, key), abs=1e-10, rel=1e-10,
            )
    assert c1.deferred_muscle_gain_kg == pytest.approx(c2.deferred_muscle_gain_kg, abs=1e-10)


@pytest.mark.parametrize("index", range(12))
def test_all_twelve_bodies_same_under_due_cuts(index):
    base = body_for_overlap(index)
    whole, cw = run(base, [7200])
    half, ch = run(base, [3600, 3600])
    irregular, ci = run(base, [3600, 1800, 1800, 0])
    compare_states(whole, half, cw, ch)
    compare_states(whole, irregular, cw, ci)
    assert whole.physical_condition.pending_strength_stimulus < 10.0
    assert whole.physical_condition.acute_fatigue < 0.6
    assert whole.height_cm > 105.0


@pytest.mark.parametrize("hunger,thirst", [(0.95, 0.99), (0.2, 0.8), (0.7, 0.25)])
def test_clamps_and_need_crossings_are_partition_stable(hunger, thirst):
    base = body_for_overlap()
    base.hunger = hunger
    base.thirst = thirst
    for cuts in ([3600, 3600], [91, 17, 3091, 4001], [1] * 10 + [7190]):
        whole, cw = run(base, [7200])
        split, cs = run(base, cuts)
        compare_states(whole, split, cw, cs)


def test_muscle_capacity_bound_uses_persisted_deferred_mass_not_free_mass():
    base = body_for_overlap()
    base.weight_kg = 50.0
    base.physical_condition.skeletal_muscle_mass_kg = 30.0
    base.physical_condition.fat_mass_kg = 20.0
    base.physical_condition.pending_strength_stimulus = 1000.0
    whole, cw = run(base, [7200])
    split, cs = run(base, [3600, 1800, 1800])
    compare_states(whole, split, cw, cs)
    assert whole.physical_condition.skeletal_muscle_mass_kg + 20.0 <= whole.weight_kg + 1e-9
    assert cw.deferred_muscle_gain_kg > 0.0
    restored = PhysicalTimeCarryV1.model_validate_json(cw.model_dump_json())
    assert restored == cw


def test_fatigue_zero_recovery_rate_and_absent_growth_profile():
    from app.simulation.physical_adaptation import PhysicalAdaptationRates
    base = body_for_overlap()
    base.physical_development = None
    base.height_cm = None
    b1, c1 = deepcopy(base), PhysicalTimeCarryV1()
    b2, c2 = deepcopy(base), PhysicalTimeCarryV1()
    engine = PhysicalTimeEngineV1(adaptation_rates=PhysicalAdaptationRates(fatigue_recovery_per_hour=0))
    engine.advance(b1, c1, 7200)
    engine.advance(b2, c2, 3600)
    engine.advance(b2, c2, 3600)
    compare_states(b1, b2, c1, c2)
    assert b1.height_cm is None and b1.weight_kg == base.weight_kg


def test_zero_seconds_no_effects_or_initialization():
    body = BodyState(location_id="room", physical_development=PhysicalDevelopmentProfile())
    before = deepcopy(body)
    carry = PhysicalTimeCarryV1()
    result = PhysicalTimeEngineV1().advance(body, carry, 0)
    assert body == before
    assert carry.deferred_muscle_gain_kg == 0
    assert result.development is None and result.adaptation is None
    with pytest.raises(ValueError):
        PhysicalTimeEngineV1().advance(body, carry, True)
    with pytest.raises(ValueError):
        PhysicalTimeEngineV1().advance(body, carry, -1)
    with pytest.raises(ValueError):
        PhysicalTimeEngineV1().advance(body, None, 10)
    with pytest.raises(ValidationError):
        PhysicalTimeCarryV1(deferred_muscle_gain_kg=-1)


def test_legacy_fatigue_rule_remains_intact_and_known_noninvariant():
    base = body_for_overlap()
    body_once = deepcopy(base)
    body_twice = deepcopy(base)
    old = PhysicalAdaptationEngine()
    old.advance(body_once, 7200)
    old.advance(body_twice, 3600)
    old.advance(body_twice, 3600)
    assert abs(
        body_once.physical_condition.pending_strength_stimulus
        - body_twice.physical_condition.pending_strength_stimulus
    ) > 0.01
    new_once, c1 = run(base, [7200])
    new_twice, c2 = run(base, [3600, 3600])
    compare_states(new_once, new_twice, c1, c2)


def test_real_labor_boundary_changes_subsequent_path_but_not_number_of_cuts():
    base = body_for_overlap()
    engine = PhysicalTimeEngineV1()
    a, b = deepcopy(base), deepcopy(base)
    ca, cb = PhysicalTimeCarryV1(), PhysicalTimeCarryV1()
    engine.advance(a, ca, 3600)
    engine.advance(b, cb, 3600)
    # A real event at 3600s: end-of-action labor fatigue, no free overlap load.
    PhysicalAdaptationEngine().record_labor(a, 0.5, 3600)
    PhysicalAdaptationEngine().record_labor(b, 0.5, 3600)
    engine.advance(a, ca, 3600)
    engine.advance(b, cb, 1800)
    engine.advance(b, cb, 1800)
    compare_states(a, b, ca, cb)
    no_labor, _ = run(base, [7200])
    assert a.physical_condition.acute_fatigue > no_labor.physical_condition.acute_fatigue


def test_end_of_interval_completion_only_sleep_energy():
    base = body_for_overlap()
    full, _ = run(base, [7200])
    split, _ = run(base, [3600, 3600])
    # The bonus is NOT paid by physical_time_v1, only by trusted Core completion.
    assert full.energy == pytest.approx(base.energy - 0.02 * 2)
    assert split.energy == pytest.approx(full.energy)
    full.energy = min(1.0, full.energy + 0.25)
    assert full.energy == pytest.approx(0.61)


def test_development_progress_crosses_end_age_and_remains_stable():
    base = body_for_overlap()
    base.age_days = 99.99
    whole, cw = run(base, [86400])
    pieces, cp = run(base, [7200] * 12)
    compare_states(whole, pieces, cw, cp)
    assert whole.height_cm <= base.physical_development.adult_height_cm

import pytest

from app.domain.models import BodyState
from app.simulation.biology import BiologicalEngine


def test_age_advances_by_fractional_simulation_days():
    body = BodyState(location_id="room", age_days=100.0, life_stage="infant")
    engine = BiologicalEngine()

    assert engine.advance(body, 1) is None
    assert body.age_days == pytest.approx(100 + 1 / 86400)
    assert body.life_stage == "infant"


def test_life_stage_is_derived_from_configurable_age_thresholds():
    engine = BiologicalEngine()

    assert engine.stage_for_age(9.99, {"newborn": 0, "adult": 10}) == "newborn"
    assert engine.stage_for_age(10, {"newborn": 0, "adult": 10}) == "adult"


def test_first_stage_assignment_is_not_reported_as_a_transition():
    body = BodyState(location_id="room", age_days=100)
    assert BiologicalEngine().advance(body, 1) is None
    assert body.life_stage == "infant"


@pytest.mark.parametrize(
    "thresholds",
    [
        {},
        {"adult": 18},
        {"newborn": -1, "adult": 18},
        {"newborn": 0, "adult": 0},
        {"newborn": 0, "adult": True},
        {"": 0, "adult": 18},
    ],
)
def test_invalid_life_stage_thresholds_are_rejected(thresholds):
    with pytest.raises(ValueError):
        BiologicalEngine().stage_for_age(20, thresholds)


def test_age_does_not_advance_for_zero_duration():
    body = BodyState(location_id="room", age_days=12.5, life_stage="infant")
    BiologicalEngine().advance(body, 0)
    assert body.age_days == 12.5



def test_uninitialized_stage_can_transition_during_first_age_update():
    body = BodyState(location_id="room", age_days=9.99)
    transition = BiologicalEngine().advance(
        body, 864, {"newborn": 0, "adult": 10}
    )

    assert transition == ("newborn", "adult")
    assert body.life_stage == "adult"

import pytest
from pydantic import ValidationError

from app.domain.models import BodyState
from app.simulation.needs import NeedsEngine, NeedsRates


def test_needs_change_proportionally_to_elapsed_simulation_time():
    body = BodyState(location_id="room")
    NeedsEngine().advance(body, 1800)

    assert body.hunger == pytest.approx(0.015)
    assert body.thirst == pytest.approx(0.025)
    assert body.energy == pytest.approx(0.99)


def test_needs_engine_clamps_values_to_valid_range():
    body = BodyState(location_id="room", hunger=0.99, thirst=0.99, energy=0.01)
    NeedsEngine().advance(body, 10_000_000)

    assert body.hunger == 1.0
    assert body.thirst == 1.0
    assert body.energy == 0.0


def test_needs_engine_rejects_negative_duration():
    body = BodyState(location_id="room")
    with pytest.raises(ValueError, match="non-negative integer"):
        NeedsEngine().advance(body, -1)


def test_body_needs_are_validated():
    with pytest.raises(ValidationError):
        BodyState(location_id="room", hunger=1.1)


def test_custom_needs_rates_can_be_configured():
    body = BodyState(location_id="room")
    engine = NeedsEngine(NeedsRates(hunger_per_hour=0.1, thirst_per_hour=0.2, energy_loss_per_hour=0.05))
    engine.advance(body, 3600)

    assert body.hunger == pytest.approx(0.1)
    assert body.thirst == pytest.approx(0.2)
    assert body.energy == pytest.approx(0.95)

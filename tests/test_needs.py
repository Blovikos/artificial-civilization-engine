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


def test_simulation_step_advances_needs_by_actual_action_duration(tmp_path):
    from datetime import datetime, timezone

    from app.domain.models import ActionProposal, CharacterState, Location, WorldState
    from app.persistence.sqlite_store import SQLiteStore
    from app.simulation.engine import SimulationEngine

    store = SQLiteStore(tmp_path / "needs-integration.sqlite3")
    store.initialize()
    world = WorldState(
        world_id="needs-world",
        name="Needs world",
        simulation_time=datetime(2026, 1, 1, tzinfo=timezone.utc),
        locations={
            "room": Location(
                location_id="room", name="Room",
                properties={"exits": ["garden"], "travel_durations_seconds": {"garden": 600}},
            ),
            "garden": Location(location_id="garden", name="Garden"),
        },
    )
    character = CharacterState(
        character_id="needs-character", world_id=world.world_id,
        name="Mira", body=BodyState(location_id="room"),
    )
    start = character.body.model_copy(deep=True)
    proposal = ActionProposal(
        world_id=world.world_id, actor_character_id=character.character_id,
        action_type="move", parameters={"destination_id": "garden"},
    )

    SimulationEngine(store).step(world, character, proposal=proposal)

    assert character.body.hunger - start.hunger == pytest.approx(0.03 * (600 / 3600))
    assert character.body.thirst - start.thirst == pytest.approx(0.05 * (600 / 3600))
    assert start.energy - character.body.energy == pytest.approx(0.02 * (600 / 3600))
    restored = store.load_character(character.character_id)
    assert restored is not None
    assert restored.body == character.body

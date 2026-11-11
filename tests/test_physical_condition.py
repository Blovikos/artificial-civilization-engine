import pytest
from pydantic import ValidationError

from app.domain.models import (
    BodyState, CharacterState, PhysicalConditionState, WorldState, Location,
    ActionProposal,
)
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.engine import SimulationEngine
from app.simulation.physical_condition import PhysicalConditionEngine


def make_body(**overrides):
    values = {
        "location_id": "room",
        "height_cm": 180,
        "weight_kg": 80,
        "physical_condition": PhysicalConditionState(
            skeletal_muscle_mass_kg=32,
            fat_mass_kg=16,
            strength_capacity=0.8,
            endurance_capacity=0.65,
        ),
    }
    values.update(overrides)
    return BodyState(**values)


def test_assessment_returns_explicit_composition_and_baseline_capacities():
    result = PhysicalConditionEngine().assess(make_body())
    assert result is not None
    assert result.skeletal_muscle_mass_kg == 32
    assert result.fat_mass_kg == 16
    assert result.strength_capacity == 0.8
    assert result.endurance_capacity == 0.65


def test_current_health_energy_hunger_and_thirst_limit_effective_capability():
    engine = PhysicalConditionEngine()
    rested = make_body(health=1.0, energy=1.0, hunger=0.0, thirst=0.0)
    exhausted = make_body(health=0.7, energy=0.1, hunger=0.8, thirst=0.6)

    rested_result = engine.assess(rested)
    exhausted_result = engine.assess(exhausted)

    assert rested_result is not None and exhausted_result is not None
    assert rested_result.effective_strength == pytest.approx(0.8)
    assert rested_result.effective_endurance == pytest.approx(0.65)
    assert exhausted_result.effective_strength < rested_result.effective_strength
    assert exhausted_result.effective_endurance < rested_result.effective_endurance


def test_current_state_does_not_mutate_baseline_composition_or_capacity():
    body = make_body(energy=0.0, health=0.5, hunger=1.0)
    before = body.physical_condition.model_copy(deep=True)
    PhysicalConditionEngine().assess(body)
    assert body.physical_condition == before


def test_missing_condition_profile_returns_no_invented_assessment():
    body = BodyState(location_id="room", weight_kg=80, height_cm=180)
    assert PhysicalConditionEngine().assess(body) is None


def test_condition_requires_total_weight_and_composition_must_fit_body_mass():
    with pytest.raises(ValidationError):
        BodyState(
            location_id="room",
            physical_condition=PhysicalConditionState(
                skeletal_muscle_mass_kg=30, fat_mass_kg=15,
            ),
        )
    with pytest.raises(ValidationError):
        make_body(
            weight_kg=40,
            physical_condition=PhysicalConditionState(
                skeletal_muscle_mass_kg=30, fat_mass_kg=15,
            ),
        )


def test_condition_parameters_are_validated():
    with pytest.raises(ValidationError):
        PhysicalConditionState(skeletal_muscle_mass_kg=0, fat_mass_kg=10)
    with pytest.raises(ValidationError):
        PhysicalConditionState(skeletal_muscle_mass_kg=20, fat_mass_kg=-1)
    with pytest.raises(ValidationError):
        PhysicalConditionState(skeletal_muscle_mass_kg=20, fat_mass_kg=10, strength_capacity=1.1)


def test_physical_condition_persists_through_simulation_step(tmp_path):
    store = SQLiteStore(tmp_path / "physical-condition.sqlite3")
    store.initialize()
    world = WorldState(
        world_id="condition-world",
        name="Condition world",
        locations={"room": Location(location_id="room", name="Room")},
    )
    actor = CharacterState(
        character_id="condition-actor",
        world_id=world.world_id,
        name="Actor",
        body=make_body(),
    )
    proposal = ActionProposal(
        world_id=world.world_id,
        actor_character_id=actor.character_id,
        action_type="wait",
    )
    SimulationEngine(store).step(world, actor, proposal=proposal, world_characters=[actor])
    restored = store.load_character(actor.character_id)
    assert restored is not None
    assert restored.body.physical_condition == actor.body.physical_condition

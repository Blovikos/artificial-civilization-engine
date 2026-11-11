import pytest

from app.domain.models import (
    ActionProposal,
    BodyState,
    CharacterState,
    EventType,
    Location,
    PhysicalConditionState,
    WorldState,
)
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.engine import ActionExecutor, SimulationEngine
from app.simulation.physical_adaptation import PhysicalAdaptationEngine


def make_body(**overrides):
    values = {
        "location_id": "room",
        "weight_kg": 80,
        "physical_condition": PhysicalConditionState(
            skeletal_muscle_mass_kg=32,
            fat_mass_kg=16,
            strength_capacity=0.5,
            endurance_capacity=0.5,
        ),
    }
    values.update(overrides)
    return BodyState(**values)


def make_world():
    return WorldState(
        world_id="exercise-world",
        name="Exercise world",
        tick_duration_seconds=86400,
        locations={"room": Location(location_id="room", name="Room")},
    )


def make_character(world, body=None):
    return CharacterState(
        character_id="exercise-actor",
        world_id=world.world_id,
        name="Actor",
        body=body or make_body(),
    )


def test_exercise_action_records_load_fatigue_and_energy_cost(tmp_path):
    store = SQLiteStore(tmp_path / "exercise.sqlite3")
    store.initialize()
    world = make_world()
    actor = make_character(world)
    proposal = ActionProposal(
        world_id=world.world_id,
        actor_character_id=actor.character_id,
        action_type="exercise",
        parameters={
            "exercise_type": "strength",
            "intensity": 0.8,
            "duration_seconds": 3600,
        },
    )

    result = SimulationEngine(store).step(
        world, actor, proposal=proposal, world_characters=[actor]
    )

    condition = actor.body.physical_condition
    assert result.result.accepted
    assert result.result.completed_at == world.simulation_time
    assert condition is not None
    assert condition.acute_fatigue == pytest.approx(0.2)
    assert condition.pending_strength_stimulus == pytest.approx(0.8)
    assert condition.pending_endurance_stimulus == 0
    assert actor.body.energy == pytest.approx(0.86)
    restored = store.load_character(actor.character_id)
    assert restored is not None
    assert restored.body.physical_condition == condition


def test_recovery_converts_pending_stimulus_into_gradual_adaptation():
    body = make_body(
        physical_condition=PhysicalConditionState(
            skeletal_muscle_mass_kg=32,
            fat_mass_kg=16,
            strength_capacity=0.5,
            endurance_capacity=0.5,
            acute_fatigue=0.5,
            pending_strength_stimulus=1.0,
        ),
    )
    before = body.physical_condition.model_copy(deep=True)

    update = PhysicalAdaptationEngine().advance(body, 24 * 3600)

    condition = body.physical_condition
    assert update is not None
    assert condition.acute_fatigue < before.acute_fatigue
    assert condition.strength_capacity > before.strength_capacity
    assert condition.skeletal_muscle_mass_kg > before.skeletal_muscle_mass_kg
    assert condition.pending_strength_stimulus < before.pending_strength_stimulus
    assert condition.endurance_capacity == before.endurance_capacity


def test_endurance_exercise_uses_separate_training_stimulus():
    body = make_body()
    energy_cost = PhysicalAdaptationEngine().record_exercise(
        body, "endurance", 0.6, 1800
    )
    condition = body.physical_condition
    assert condition is not None
    assert condition.pending_endurance_stimulus == pytest.approx(0.3)
    assert condition.pending_strength_stimulus == 0
    assert condition.acute_fatigue > 0
    assert energy_cost == pytest.approx(0.045)


def test_exercise_requires_explicit_physical_condition_profile():
    world = make_world()
    actor = make_character(world, BodyState(location_id="room", weight_kg=80))
    proposal = ActionProposal(
        world_id=world.world_id,
        actor_character_id=actor.character_id,
        action_type="exercise",
        parameters={
            "exercise_type": "strength",
            "intensity": 0.5,
            "duration_seconds": 1800,
        },
    )

    execution = ActionExecutor().execute(world, actor, proposal)

    assert not execution.result.accepted
    assert execution.result.failure_code == "physical_condition_required"


@pytest.mark.parametrize(
    "parameters, failure_code",
    [
        ({"exercise_type": "unknown", "intensity": 0.5, "duration_seconds": 1800}, "invalid_exercise_type"),
        ({"exercise_type": "strength", "intensity": 0, "duration_seconds": 1800}, "invalid_exercise_intensity"),
        ({"exercise_type": "strength", "intensity": 1.1, "duration_seconds": 1800}, "invalid_exercise_intensity"),
        ({"exercise_type": "strength", "intensity": 0.5, "duration_seconds": 0}, "invalid_exercise_duration"),
        ({"exercise_type": "strength", "intensity": 0.5, "duration_seconds": 21601}, "invalid_exercise_duration"),
    ],
)
def test_invalid_exercise_parameters_are_rejected(parameters, failure_code):
    world = make_world()
    actor = make_character(world)
    proposal = ActionProposal(
        world_id=world.world_id,
        actor_character_id=actor.character_id,
        action_type="exercise",
        parameters=parameters,
    )

    execution = ActionExecutor().execute(world, actor, proposal)

    assert not execution.result.accepted
    assert execution.result.failure_code == failure_code


def test_world_time_recovery_updates_other_inhabitants_and_emits_event(tmp_path):
    store = SQLiteStore(tmp_path / "world-recovery.sqlite3")
    store.initialize()
    world = make_world()
    actor = make_character(world)
    other = CharacterState(
        character_id="other",
        world_id=world.world_id,
        name="Other",
        body=make_body(
            physical_condition=PhysicalConditionState(
                skeletal_muscle_mass_kg=30,
                fat_mass_kg=15,
                strength_capacity=0.4,
                endurance_capacity=0.4,
                acute_fatigue=0.4,
                pending_endurance_stimulus=1.0,
            ),
        ),
    )
    proposal = ActionProposal(
        world_id=world.world_id,
        actor_character_id=actor.character_id,
        action_type="wait",
    )

    result = SimulationEngine(store).step(
        world, actor, proposal=proposal, world_characters=[actor, other]
    )

    assert other.body.physical_condition.acute_fatigue < 0.4
    assert other.body.physical_condition.endurance_capacity > 0.4
    assert any(
        event.event_type == EventType.PHYSICAL_ADAPTATION_UPDATED
        and event.actor_character_id == other.character_id
        for event in result.events
    )
    restored = store.load_character(other.character_id)
    assert restored is not None
    assert restored.body.physical_condition == other.body.physical_condition

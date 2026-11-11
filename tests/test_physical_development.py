import pytest
from pydantic import ValidationError

from app.domain.models import (
    ActionProposal, BodyState, CharacterState, Location,
    PhysicalDevelopmentProfile, WorldState,
)
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.engine import SimulationEngine
from app.simulation.physical_development import PhysicalDevelopmentEngine


def test_profiled_body_initializes_at_its_age_curve():
    body = BodyState(location_id="room", age_days=0, physical_development=PhysicalDevelopmentProfile())
    result = PhysicalDevelopmentEngine().advance(body, 0)
    assert result is not None
    assert body.height_cm == pytest.approx(50.0)
    assert body.weight_kg == pytest.approx(3.3)


def test_individual_profiles_produce_different_physical_measurements():
    engine = PhysicalDevelopmentEngine()
    shorter = BodyState(location_id="room", age_days=18 * 365, physical_development=PhysicalDevelopmentProfile(adult_height_cm=158, adult_weight_kg=52))
    taller = BodyState(location_id="room", age_days=18 * 365, physical_development=PhysicalDevelopmentProfile(adult_height_cm=190, adult_weight_kg=82))
    engine.advance(shorter, shorter.age_days)
    engine.advance(taller, taller.age_days)
    assert shorter.height_cm == pytest.approx(158)
    assert taller.height_cm == pytest.approx(190)
    assert shorter.weight_kg == pytest.approx(52)
    assert taller.weight_kg == pytest.approx(82)


def test_growth_advances_smoothly_with_age_and_is_bounded_by_profile():
    body = BodyState(location_id="room", age_days=10, physical_development=PhysicalDevelopmentProfile(birth_height_cm=50, adult_height_cm=170, birth_weight_kg=3.3, adult_weight_kg=65, growth_end_age_days=100))
    engine = PhysicalDevelopmentEngine()
    engine.advance(body, 10)
    before_height, before_weight = body.height_cm, body.weight_kg
    body.age_days = 20
    result = engine.advance(body, 10)
    assert result is not None
    assert body.height_cm > before_height
    assert body.weight_kg > before_weight
    assert body.height_cm <= 170
    assert body.weight_kg <= 65


def test_growth_is_moderated_by_health_and_nutritional_needs():
    profile = PhysicalDevelopmentProfile(growth_end_age_days=100)
    healthy = BodyState(location_id="room", age_days=10, physical_development=profile, health=1.0, hunger=0.0, thirst=0.0)
    strained = BodyState(location_id="room", age_days=10, physical_development=profile.model_copy(deep=True), health=0.5, hunger=0.8, thirst=0.4)
    engine = PhysicalDevelopmentEngine()
    engine.advance(healthy, 10)
    engine.advance(strained, 10)
    healthy.age_days = strained.age_days = 20
    engine.advance(healthy, 10)
    engine.advance(strained, 10)
    assert healthy.height_cm > strained.height_cm
    assert healthy.weight_kg > strained.weight_kg


def test_body_without_profile_does_not_receive_invented_measurements():
    body = BodyState(location_id="room", age_days=100)
    assert PhysicalDevelopmentEngine().advance(body, 100) is None
    assert body.height_cm is None
    assert body.weight_kg is None


def test_invalid_physical_measurements_are_rejected():
    with pytest.raises(ValidationError):
        BodyState(location_id="room", height_cm=0)
    with pytest.raises(ValidationError):
        PhysicalDevelopmentProfile(adult_height_cm=0)
    with pytest.raises(ValidationError):
        PhysicalDevelopmentProfile(birth_height_cm=60, adult_height_cm=55)
    with pytest.raises(ValidationError):
        PhysicalDevelopmentProfile(birth_weight_kg=5, adult_weight_kg=4)


def test_simulation_step_persists_physical_development_for_all_inhabitants(tmp_path):
    store = SQLiteStore(tmp_path / "physical-development.sqlite3")
    store.initialize()
    world = WorldState(
        world_id="physical-world", name="Physical world",
        locations={"room": Location(location_id="room", name="Room")},
    )
    profile_a = PhysicalDevelopmentProfile(birth_height_cm=50, adult_height_cm=160, birth_weight_kg=3, adult_weight_kg=55, growth_end_age_days=100)
    profile_b = PhysicalDevelopmentProfile(birth_height_cm=52, adult_height_cm=190, birth_weight_kg=3.5, adult_weight_kg=85, growth_end_age_days=100)
    alice = CharacterState(character_id="physical-alice", world_id=world.world_id, name="Alice", body=BodyState(location_id="room", age_days=10, physical_development=profile_a))
    bob = CharacterState(character_id="physical-bob", world_id=world.world_id, name="Bob", body=BodyState(location_id="room", age_days=10, physical_development=profile_b))
    proposal = ActionProposal(world_id=world.world_id, actor_character_id=alice.character_id, action_type="wait")

    result = SimulationEngine(store).step(world, alice, proposal=proposal, world_characters=[alice, bob])

    assert alice.body.height_cm is not None
    assert bob.body.height_cm is not None
    assert alice.body.height_cm != bob.body.height_cm
    assert any(event.event_type.value == "biology.physical_development_updated" for event in result.events)
    restored_alice = store.load_character(alice.character_id)
    restored_bob = store.load_character(bob.character_id)
    assert restored_alice is not None and restored_alice.body == alice.body
    assert restored_bob is not None and restored_bob.body == bob.body

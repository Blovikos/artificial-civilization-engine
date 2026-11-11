"""Run the ACE first vertical-slice demonstration."""
from pathlib import Path

from app.domain.models import (
    BodyState,
    CharacterState,
    Goal,
    Location,
    WorldObject,
    WorldState,
)
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.engine import SimulationEngine


def build_demo() -> tuple[WorldState, CharacterState]:
    room = Location(
        location_id="room",
        name="Small room",
        description="A modest room with a desk and a window.",
        properties={"exits": ["garden"]},
    )
    garden = Location(
        location_id="garden",
        name="Garden",
        description="A quiet garden with a narrow path.",
        properties={"exits": ["room"]},
    )
    desk = WorldObject(
        object_id="desk",
        name="Desk",
        description="A wooden desk near the window.",
        location_id="room",
    )
    world = WorldState(
        name="ACE first test world",
        locations={"room": room, "garden": garden},
        objects={"desk": desk},
    )
    character = CharacterState(
        world_id=world.world_id,
        name="Mira",
        body=BodyState(location_id="room"),
        goals=[
            Goal(
                description="Explore the garden",
                priority=0.8,
                target_conditions={"destination_id": "garden"},
            )
        ],
    )
    return world, character


def main() -> None:
    database_path = Path("data") / "ace_demo.sqlite3"
    database_path.parent.mkdir(parents=True, exist_ok=True)

    store = SQLiteStore(database_path)
    store.initialize()

    world, character = build_demo()
    engine = SimulationEngine(store)
    step = engine.step(world, character)

    print("\\n=== Artificial Civilization Engine ===")
    print(f"World: {world.name}")
    print(f"Character: {character.name}")
    print(f"Observed location: {step.observation.location_name}")
    print(f"Visible objects: {', '.join(step.observation.visible_object_descriptions) or 'none'}")
    print(f"Decision: {step.proposal.action_type} — {step.proposal.rationale}")
    print(f"Action accepted: {step.result.accepted} ({step.result.reason})")
    print(f"Current location: {world.locations[character.body.location_id].name}")
    print(f"Memories recorded: {len(step.memories)}")
    print(f"Events recorded: {len(step.events)}")
    print(f"Database: {database_path}")
    print("\\nRun completed. This is a deterministic mechanics demo, not an LLM-driven agent.")


if __name__ == "__main__":
    main()

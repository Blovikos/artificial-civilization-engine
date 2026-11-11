from datetime import datetime, timedelta, timezone

import pytest

from app.domain.models import (
    ActionProposal,
    BodyState,
    CharacterState,
    EventType,
    Goal,
    Location,
    WorldObject,
    WorldState,
)
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.engine import (
    ActionExecutor,
    PerceptionEngine,
    SimulationEngine,
    SimpleDecisionPolicy,
)


def build_world_and_character():
    room = Location(
        location_id="room",
        name="Room",
        description="A quiet room.",
        properties={
            "exits": ["garden"],
            "travel_durations_seconds": {"garden": 600},
        },
    )
    garden = Location(
        location_id="garden",
        name="Garden",
        description="A small green garden.",
        properties={"exits": ["room"]},
    )
    lamp = WorldObject(
        object_id="lamp",
        name="Lamp",
        description="A desk lamp.",
        location_id="room",
    )
    world = WorldState(
        world_id="test-world",
        name="Test world",
        simulation_time=datetime(2026, 1, 1, 9, 0, tzinfo=timezone.utc),
        tick_duration_seconds=60,
        locations={"room": room, "garden": garden},
        objects={"lamp": lamp},
    )
    character = CharacterState(
        character_id="mira",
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


def test_perception_only_returns_objects_in_current_location():
    world, character = build_world_and_character()
    observation = PerceptionEngine().observe(world, character)

    assert observation.location_id == "room"
    assert observation.visible_object_ids == ["lamp"]
    assert "garden" in observation.visible_exit_ids
    assert "A small green garden" not in observation.location_description


def test_action_executor_rejects_unreachable_destination():
    world, character = build_world_and_character()
    proposal = ActionProposal(
        world_id=world.world_id,
        actor_character_id=character.character_id,
        action_type="move",
        parameters={"destination_id": "secret-lab"},
    )
    execution = ActionExecutor().execute(world, character, proposal)

    assert execution.result.accepted is False
    assert execution.event is None
    assert character.body.location_id == "room"


def test_action_executor_uses_one_return_contract_for_wait_and_move():
    world, character = build_world_and_character()
    wait = ActionProposal(
        world_id=world.world_id,
        actor_character_id=character.character_id,
        action_type="wait",
    )
    move = ActionProposal(
        world_id=world.world_id,
        actor_character_id=character.character_id,
        action_type="move",
        parameters={"destination_id": "garden"},
    )

    wait_execution = ActionExecutor().execute(world, character, wait)
    move_execution = ActionExecutor().execute(world, character, move)

    assert wait_execution.result.accepted is True
    assert wait_execution.event is None
    assert move_execution.result.accepted is True
    assert move_execution.event is not None


def test_simulation_step_perceives_remembers_moves_and_persists(tmp_path):
    store = SQLiteStore(tmp_path / "simulation.sqlite3")
    store.initialize()
    world, character = build_world_and_character()
    engine = SimulationEngine(store)

    step = engine.step(world, character)

    assert step.observation.location_id == "room"
    assert step.proposal.action_type == "move"
    assert step.result.accepted is True
    assert character.body.location_id == "garden"
    assert len(character.memory_ids) == 2
    assert [event.event_type for event in step.events] == [
        EventType.OBSERVATION_RECORDED,
        EventType.MEMORY_RECORDED,
        EventType.BELIEF_CREATED,
        EventType.BELIEF_CREATED,
        EventType.ACTION_PROPOSED,
        EventType.ACTION_EXECUTED,
    ]

    restored_world = store.load_world(world.world_id)
    restored_character = store.load_character(character.character_id)
    assert restored_world is not None
    assert restored_character is not None
    assert restored_character.body.location_id == "garden"
    assert len(store.list_memories(character.character_id)) == 2
    assert len(store.list_events(world.world_id)) == 5
    assert store.get_action_result(step.proposal.action_id) == step.result


def test_replayed_action_id_does_not_apply_or_persist_twice(tmp_path):
    store = SQLiteStore(tmp_path / "idempotency.sqlite3")
    store.initialize()
    world, character = build_world_and_character()
    engine = SimulationEngine(store)
    proposal = ActionProposal(
        action_id="stable-action-001",
        world_id=world.world_id,
        actor_character_id=character.character_id,
        action_type="move",
        parameters={"destination_id": "garden"},
    )

    first = engine.step(world, character, proposal=proposal)
    event_count = len(store.list_events(world.world_id))
    memory_count = len(store.list_memories(character.character_id))

    replay = engine.step(world, character, proposal=proposal)

    assert first.result.accepted is True
    assert replay.result == first.result
    assert replay.events == []
    assert replay.memories == []
    assert character.body.location_id == "garden"
    assert len(store.list_events(world.world_id)) == event_count
    assert len(store.list_memories(character.character_id)) == memory_count


def test_failed_step_commit_rolls_back_database_and_live_state(tmp_path):
    import sqlite3
    import pytest

    database = tmp_path / "rollback.sqlite3"
    store = SQLiteStore(database)
    store.initialize()
    world, character = build_world_and_character()

    with sqlite3.connect(database) as connection:
        connection.execute("""
            CREATE TRIGGER reject_memory_insert
            BEFORE INSERT ON character_memories
            BEGIN
                SELECT RAISE(ABORT, 'simulated persistence failure');
            END;
        """)

    with pytest.raises(sqlite3.IntegrityError, match="simulated persistence failure"):
        SimulationEngine(store).step(world, character)

    assert character.body.location_id == "room"
    assert character.memory_ids == []
    assert store.load_world(world.world_id) is None
    assert store.load_character(character.character_id) is None
    assert store.list_events(world.world_id) == []
    assert store.list_memories(character.character_id) == []



def test_successful_step_advances_virtual_clock_by_one_tick(tmp_path):
    store = SQLiteStore(tmp_path / "clock.sqlite3")
    store.initialize()
    world, character = build_world_and_character()
    start_time = world.simulation_time

    step = SimulationEngine(store).step(world, character)

    assert world.simulation_tick == 1
    assert world.simulation_time == start_time + timedelta(minutes=10)
    assert step.observation.observed_at == start_time
    assert all(event.occurred_at == start_time for event in step.events[:-1])
    assert step.events[-1].occurred_at == start_time + timedelta(minutes=10)
    assert step.memories[0].occurred_at == start_time
    assert step.memories[1].occurred_at == start_time + timedelta(minutes=10)
    assert step.result.completed_at == world.simulation_time

    restored = store.load_world(world.world_id)
    assert restored is not None
    assert restored.simulation_tick == 1
    assert restored.simulation_time == world.simulation_time


def test_wait_also_consumes_one_simulation_tick(tmp_path):
    store = SQLiteStore(tmp_path / "wait-clock.sqlite3")
    store.initialize()
    world, character = build_world_and_character()
    start_time = world.simulation_time
    wait = ActionProposal(
        world_id=world.world_id,
        actor_character_id=character.character_id,
        action_type="wait",
        proposed_at=start_time,
    )

    step = SimulationEngine(store).step(world, character, proposal=wait)

    assert step.result.accepted is True
    assert step.result.completed_at == start_time + timedelta(seconds=world.tick_duration_seconds)
    assert world.simulation_tick == 1
    assert world.simulation_time == start_time + timedelta(seconds=world.tick_duration_seconds)
    assert character.body.location_id == "room"


def test_failed_step_does_not_advance_live_world_clock(tmp_path):
    import sqlite3
    import pytest

    database = tmp_path / "clock-rollback.sqlite3"
    store = SQLiteStore(database)
    store.initialize()
    world, character = build_world_and_character()
    original_time = world.simulation_time
    original_tick = world.simulation_tick

    with sqlite3.connect(database) as connection:
        connection.execute("""
            CREATE TRIGGER reject_clock_memory
            BEFORE INSERT ON character_memories
            BEGIN
                SELECT RAISE(ABORT, 'clock persistence failure');
            END;
        """)

    with pytest.raises(sqlite3.IntegrityError, match="clock persistence failure"):
        SimulationEngine(store).step(world, character)

    assert world.simulation_time == original_time
    assert world.simulation_tick == original_tick



def test_move_uses_travel_duration_defined_by_world_rules(tmp_path):
    store = SQLiteStore(tmp_path / "travel-duration.sqlite3")
    store.initialize()
    world, character = build_world_and_character()
    start = world.simulation_time

    step = SimulationEngine(store).step(world, character)

    assert step.result.accepted is True
    assert step.result.completed_at == start + timedelta(minutes=10)
    assert step.events[-1].occurred_at == step.result.completed_at
    assert world.simulation_time == step.result.completed_at


def test_invalid_travel_duration_rejects_move_without_mutation(tmp_path):
    store = SQLiteStore(tmp_path / "invalid-duration.sqlite3")
    store.initialize()
    world, character = build_world_and_character()
    world.locations["room"].properties["travel_durations_seconds"] = {"garden": -10}

    step = SimulationEngine(store).step(world, character)

    assert step.result.accepted is False
    assert "positive integer" in step.result.reason
    assert character.body.location_id == "room"
    assert world.simulation_time == datetime(2026, 1, 1, 9, 1, tzinfo=timezone.utc)


def test_eat_consumes_available_food_and_reduces_hunger(tmp_path):
    store = SQLiteStore(tmp_path / "eat.sqlite3")
    store.initialize()
    world, character = build_world_and_character()
    character.body.hunger = 0.5
    world.objects["meal"] = WorldObject(
        object_id="meal", name="Meal", location_id="room",
        properties={"consumable_type": "food", "quantity": 2, "hunger_relief": 0.3,
                    "consumption_duration_seconds": 300},
    )
    proposal = ActionProposal(
        world_id=world.world_id, actor_character_id=character.character_id,
        action_type="eat", parameters={"object_id": "meal"},
    )

    step = SimulationEngine(store).step(world, character, proposal=proposal)

    assert step.result.accepted is True
    assert world.objects["meal"].properties["quantity"] == 1
    restored_world = store.load_world(world.world_id)
    assert restored_world is not None
    assert restored_world.objects["meal"].properties["quantity"] == 1
    assert character.body.hunger == pytest.approx(0.5 + 0.03 * (300 / 3600) - 0.3)
    assert step.events[-1].payload["action_type"] == "eat"


def test_drink_requires_water_and_reduces_thirst(tmp_path):
    store = SQLiteStore(tmp_path / "drink.sqlite3")
    store.initialize()
    world, character = build_world_and_character()
    character.body.thirst = 0.6
    world.objects["water"] = WorldObject(
        object_id="water", name="Water", location_id="room",
        properties={"consumable_type": "water", "quantity": 1, "thirst_relief": 0.4},
    )
    proposal = ActionProposal(
        world_id=world.world_id, actor_character_id=character.character_id,
        action_type="drink", parameters={"object_id": "water"},
    )

    step = SimulationEngine(store).step(world, character, proposal=proposal)

    assert step.result.accepted is True
    assert world.objects["water"].properties["quantity"] == 0
    assert character.body.thirst == pytest.approx(0.6 + 0.05 * (300 / 3600) - 0.4)


def test_sleep_advances_time_and_recovers_energy(tmp_path):
    store = SQLiteStore(tmp_path / "sleep.sqlite3")
    store.initialize()
    world, character = build_world_and_character()
    character.body.energy = 0.2
    proposal = ActionProposal(
        world_id=world.world_id, actor_character_id=character.character_id,
        action_type="sleep",
    )

    step = SimulationEngine(store).step(world, character, proposal=proposal)

    assert step.result.accepted is True
    assert world.simulation_time == datetime(2026, 1, 1, 17, 0, tzinfo=timezone.utc)
    assert character.body.energy == pytest.approx(0.2 - 0.02 * 8 + 0.8)
    assert character.body.hunger == pytest.approx(0.03 * 8)
    assert character.body.thirst == pytest.approx(0.05 * 8)


def test_eat_rejects_item_in_another_location_without_consuming_it(tmp_path):
    store = SQLiteStore(tmp_path / "eat-unavailable.sqlite3")
    store.initialize()
    world, character = build_world_and_character()
    world.objects["meal"] = WorldObject(
        object_id="meal", name="Meal", location_id="garden",
        properties={"consumable_type": "food", "quantity": 1},
    )
    proposal = ActionProposal(
        world_id=world.world_id, actor_character_id=character.character_id,
        action_type="eat", parameters={"object_id": "meal"},
    )

    step = SimulationEngine(store).step(world, character, proposal=proposal)

    assert step.result.accepted is False
    assert world.objects["meal"].properties["quantity"] == 1


def test_decision_policy_eats_when_hungry_and_food_is_visible():
    world, character = build_world_and_character()
    character.body.hunger = 0.8
    world.objects["food"] = WorldObject(
        object_id="food", name="Bread", location_id="room",
        properties={"consumable_type": "food", "quantity": 1},
    )
    observation = PerceptionEngine().observe(world, character)

    proposal = SimpleDecisionPolicy().decide(world, character, observation)

    assert proposal.action_type == "eat"
    assert proposal.parameters == {"object_id": "food"}


def test_decision_policy_drinks_before_eating_when_both_needs_are_high():
    world, character = build_world_and_character()
    character.body.hunger = 0.9
    character.body.thirst = 0.9
    world.objects["food"] = WorldObject(
        object_id="food", name="Bread", location_id="room",
        properties={"consumable_type": "food", "quantity": 1},
    )
    world.objects["water"] = WorldObject(
        object_id="water", name="Water", location_id="room",
        properties={"consumable_type": "water", "quantity": 1},
    )
    observation = PerceptionEngine().observe(world, character)

    proposal = SimpleDecisionPolicy().decide(world, character, observation)

    assert proposal.action_type == "drink"
    assert proposal.parameters == {"object_id": "water"}


def test_decision_policy_does_not_choose_invisible_food():
    world, character = build_world_and_character()
    character.body.hunger = 0.9
    world.objects["food"] = WorldObject(
        object_id="food", name="Bread", location_id="garden",
        properties={"consumable_type": "food", "quantity": 1},
    )
    observation = PerceptionEngine().observe(world, character)

    proposal = SimpleDecisionPolicy().decide(world, character, observation)

    assert proposal.action_type == "move"
    assert proposal.parameters == {"destination_id": "garden"}


def test_decision_policy_sleeps_when_energy_is_low():
    world, character = build_world_and_character()
    character.body.energy = 0.1
    observation = PerceptionEngine().observe(world, character)

    proposal = SimpleDecisionPolicy().decide(world, character, observation)

    assert proposal.action_type == "sleep"


def test_decision_policy_uses_goals_when_needs_are_not_urgent():
    world, character = build_world_and_character()
    observation = PerceptionEngine().observe(world, character)

    proposal = SimpleDecisionPolicy().decide(world, character, observation)

    assert proposal.action_type == "move"
    assert proposal.parameters == {"destination_id": "garden"}


def test_simulation_automatically_selects_and_executes_available_food_action(tmp_path):
    store = SQLiteStore(tmp_path / "autonomous-eat.sqlite3")
    store.initialize()
    world, character = build_world_and_character()
    character.body.hunger = 0.8
    world.objects["food"] = WorldObject(
        object_id="food", name="Bread", location_id="room",
        properties={"consumable_type": "food", "quantity": 1, "hunger_relief": 0.4},
    )

    step = SimulationEngine(store).step(world, character)

    assert step.proposal.action_type == "eat"
    assert step.result.accepted is True
    assert world.objects["food"].properties["quantity"] == 0
    assert character.body.hunger < 0.8


def test_goal_engine_creates_goal_when_need_crosses_activation_threshold():
    from app.simulation.goals import GoalEngine

    world, character = build_world_and_character()
    character.body.hunger = 0.7

    events = GoalEngine().reconcile(character, world.world_id, world.simulation_time)

    goals = [goal for goal in character.goals
             if goal.category == "physiological_need"
             and goal.target_conditions.get("need") == "hunger"]
    assert len(goals) == 1
    assert goals[0].status.value == "active"
    assert goals[0].source == "self_generated"
    assert goals[0].reason
    assert len(events) == 1
    assert events[0].event_type == EventType.GOAL_CREATED


def test_goal_engine_does_not_duplicate_an_active_need_goal():
    from app.simulation.goals import GoalEngine

    world, character = build_world_and_character()
    character.body.thirst = 0.8
    engine = GoalEngine()

    first = engine.reconcile(character, world.world_id, world.simulation_time)
    second = engine.reconcile(character, world.world_id, world.simulation_time)

    active = [goal for goal in character.goals
              if goal.category == "physiological_need"
              and goal.target_conditions.get("need") == "thirst"
              and goal.status.value == "active"]
    assert len(active) == 1
    assert len(first) == 1
    assert second == []


def test_goal_engine_updates_priority_as_need_changes():
    from app.simulation.goals import GoalEngine

    world, character = build_world_and_character()
    character.body.hunger = 0.7
    engine = GoalEngine()
    engine.reconcile(character, world.world_id, world.simulation_time)
    goal = next(goal for goal in character.goals
                if goal.category == "physiological_need")

    character.body.hunger = 0.9
    events = engine.reconcile(character, world.world_id, world.simulation_time)

    assert goal.priority == pytest.approx(0.9)
    assert len(events) == 1
    assert events[0].event_type == EventType.GOAL_UPDATED


def test_goal_engine_completes_goal_when_need_is_resolved():
    from app.simulation.goals import GoalEngine

    world, character = build_world_and_character()
    character.body.hunger = 0.8
    engine = GoalEngine()
    engine.reconcile(character, world.world_id, world.simulation_time)
    goal = next(goal for goal in character.goals
                if goal.category == "physiological_need")

    character.body.hunger = 0.2
    events = engine.reconcile(character, world.world_id, world.simulation_time)

    assert goal.status.value == "completed"
    assert len(events) == 1
    assert events[0].event_type == EventType.GOAL_COMPLETED


def test_simulation_persists_self_generated_goals_and_goal_events(tmp_path):
    store = SQLiteStore(tmp_path / "goal-lifecycle.sqlite3")
    store.initialize()
    world, character = build_world_and_character()
    character.body.hunger = 0.8

    step = SimulationEngine(store).step(world, character)

    generated = [goal for goal in character.goals
                 if goal.category == "physiological_need"
                 and goal.target_conditions.get("need") == "hunger"]
    assert len(generated) == 1
    assert any(event.event_type == EventType.GOAL_CREATED for event in step.events)
    restored = store.load_character(character.character_id)
    assert restored is not None
    assert any(goal.goal_id == generated[0].goal_id for goal in restored.goals)



def test_character_learns_only_directly_observed_locations_and_exits(tmp_path):
    store = SQLiteStore(tmp_path / "spatial-knowledge.sqlite3")
    store.initialize()
    world, character = build_world_and_character()

    SimulationEngine(store).step(world, character)

    assert character.known_location_ids == ["room"]
    assert character.known_exits == {"room": ["garden"]}
    restored = store.load_character(character.character_id)
    assert restored is not None
    assert restored.known_location_ids == ["room"]
    assert restored.known_exits == {"room": ["garden"]}


def test_character_learns_new_location_only_after_arriving_and_observing(tmp_path):
    store = SQLiteStore(tmp_path / "spatial-learning.sqlite3")
    store.initialize()
    world, character = build_world_and_character()
    engine = SimulationEngine(store)

    first = engine.step(world, character)
    assert first.result.accepted is True
    assert character.body.location_id == "garden"
    # The destination ID was known as an exit, but its contents and exits
    # are not learned until the character observes the destination.
    assert character.known_location_ids == ["room"]
    assert "garden" not in character.known_exits

    second = engine.step(world, character)
    assert second.observation.location_id == "garden"
    assert character.known_location_ids == ["room", "garden"]
    assert character.known_exits == {"room": ["garden"], "garden": ["room"]}



def test_decision_policy_explores_a_direct_unknown_exit(tmp_path):
    world, character = build_world_and_character()
    character.goals = []
    character.known_location_ids = ["room"]
    character.known_exits = {"room": ["garden"]}
    observation = PerceptionEngine().observe(world, character)

    proposal = SimpleDecisionPolicy().decide(world, character, observation)

    assert proposal.action_type == "move"
    assert proposal.parameters == {"destination_id": "garden"}


def test_decision_policy_routes_to_frontier_using_only_learned_map():
    world, character = build_world_and_character()
    character.goals = []
    world.locations["room"].properties["exits"] = ["hall"]
    world.locations["hall"] = Location(
        location_id="hall", name="Hall", properties={"exits": ["garden"]}
    )
    world.locations["garden"].properties["exits"] = ["forest"]
    world.locations["forest"] = Location(
        location_id="forest", name="Forest", properties={"exits": ["garden"]}
    )
    character.known_location_ids = ["room", "hall", "garden"]
    character.known_exits = {
        "room": ["hall"],
        "hall": ["garden"],
        "garden": ["forest"],
    }
    observation = PerceptionEngine().observe(world, character)

    proposal = SimpleDecisionPolicy().decide(world, character, observation)

    assert proposal.action_type == "move"
    assert proposal.parameters == {"destination_id": "hall"}


def test_decision_policy_does_not_invent_routes_without_known_frontiers():
    world, character = build_world_and_character()
    character.goals = []
    character.known_location_ids = ["room", "garden"]
    character.known_exits = {"room": ["garden"], "garden": ["room"]}
    observation = PerceptionEngine().observe(world, character)

    proposal = SimpleDecisionPolicy().decide(world, character, observation)

    assert proposal.action_type == "wait"



def test_observation_creates_belief_with_memory_provenance(tmp_path):
    store = SQLiteStore(tmp_path / "beliefs.sqlite3")
    store.initialize()
    world, character = build_world_and_character()

    step = SimulationEngine(store).step(world, character)

    assert len(character.beliefs) == 2
    belief = next(item for item in character.beliefs if item.predicate == "current_location")
    owner_belief = next(item for item in character.beliefs if item.predicate == "current_owner")
    assert owner_belief.object_value == "__unowned__"
    assert owner_belief.evidence_count == 1
    assert belief.statement == "Object 'lamp' is currently located in 'room'."
    assert belief.subject_id == "lamp"
    assert belief.predicate == "current_location"
    assert belief.object_value == "room"
    assert belief.is_current is True
    assert belief.confidence == 1.0
    assert belief.evidence_count == 1
    assert len(belief.source_memory_ids) == 1
    assert belief.source_memory_ids[0] in {
        memory.memory_id for memory in step.memories
    }
    assert any(event.event_type == EventType.BELIEF_CREATED for event in step.events)

    restored = store.load_character(character.character_id)
    assert restored is not None
    assert restored.beliefs[0].belief_id == belief.belief_id
    assert restored.beliefs[0].source_memory_ids == belief.source_memory_ids


def test_belief_engine_adds_new_evidence_without_duplicate_beliefs():
    from app.domain.models import MemoryEntry, MemorySource, Observation
    from app.simulation.engine import BeliefEngine

    world, character = build_world_and_character()
    observation = Observation(
        world_id=world.world_id,
        character_id=character.character_id,
        location_id="room",
        location_name="Room",
        visible_object_ids=["lamp"],
    )
    engine = BeliefEngine()
    first_memory = MemoryEntry(
        character_id=character.character_id,
        source=MemorySource.OBSERVED,
        content="Saw the lamp.",
    )
    second_memory = MemoryEntry(
        character_id=character.character_id,
        source=MemorySource.OBSERVED,
        content="Saw the lamp again.",
    )

    first_events = engine.record_observation(character, observation, first_memory)
    second_events = engine.record_observation(character, observation, second_memory)

    assert len(character.beliefs) == 1
    assert len(first_events) == 1
    assert first_events[0].event_type == EventType.BELIEF_CREATED
    assert len(second_events) == 1
    assert second_events[0].event_type == EventType.BELIEF_UPDATED
    assert character.beliefs[0].evidence_count == 2
    assert character.beliefs[0].source_memory_ids == [
        first_memory.memory_id, second_memory.memory_id
    ]


def test_belief_engine_rejects_memory_from_another_character():
    from app.domain.models import MemoryEntry, MemorySource, Observation
    from app.simulation.engine import BeliefEngine

    world, character = build_world_and_character()
    observation = Observation(
        world_id=world.world_id,
        character_id=character.character_id,
        location_id="room",
        location_name="Room",
        visible_object_ids=["lamp"],
    )
    foreign_memory = MemoryEntry(
        character_id="someone-else",
        source=MemorySource.OBSERVED,
        content="Saw the lamp.",
    )

    with pytest.raises(ValueError, match="different character"):
        BeliefEngine().record_observation(character, observation, foreign_memory)

    assert character.beliefs == []



def test_decision_policy_prefers_a_previously_consumed_visible_resource(tmp_path):
    from app.domain.models import MemoryEntry, MemorySource

    store = SQLiteStore(tmp_path / "memory-informed-choice.sqlite3")
    store.initialize()
    world, character = build_world_and_character()
    world.objects["water-a"] = WorldObject(
        object_id="water-a", name="Water A", location_id="room",
        properties={"consumable_type": "water", "quantity": 2},
    )
    world.objects["water-b"] = WorldObject(
        object_id="water-b", name="Water B", location_id="room",
        properties={"consumable_type": "water", "quantity": 2},
    )
    character.body.thirst = 0.8
    memory = MemoryEntry(
        character_id=character.character_id,
        source=MemorySource.EXPERIENCED,
        content="I previously drank water from water-b.",
        tags=["consumed:water-b", "action:drink"],
    )
    store.save_memory(memory)

    step = SimulationEngine(store).step(world, character)

    assert step.proposal.action_type == "drink"
    assert step.proposal.parameters["object_id"] == "water-b"
    assert "personal memory" in step.proposal.rationale


def test_consumption_records_resource_identity_for_future_recall(tmp_path):
    store = SQLiteStore(tmp_path / "consumption-memory-tags.sqlite3")
    store.initialize()
    world, character = build_world_and_character()
    world.objects["water-b"] = WorldObject(
        object_id="water-b", name="Water B", location_id="room",
        properties={"consumable_type": "water", "quantity": 2},
    )
    character.body.thirst = 0.8

    step = SimulationEngine(store).step(world, character)

    experienced = [
        memory for memory in step.memories
        if memory.source.value == "experienced"
    ]
    assert len(experienced) == 1
    assert "consumed:water-b" in experienced[0].tags
    assert "action:drink" in experienced[0].tags
    persisted = store.list_memories(character.character_id)
    assert any("consumed:water-b" in memory.tags for memory in persisted)



def test_rejected_action_is_recorded_as_personal_experience(tmp_path):
    store = SQLiteStore(tmp_path / "rejected-action-memory.sqlite3")
    store.initialize()
    world, character = build_world_and_character()
    world.objects["empty-water"] = WorldObject(
        object_id="empty-water", name="Empty water container", location_id="room",
        properties={"consumable_type": "water", "quantity": 0},
    )
    proposal = ActionProposal(
        world_id=world.world_id,
        actor_character_id=character.character_id,
        action_type="drink",
        parameters={"object_id": "empty-water"},
    )

    step = SimulationEngine(store).step(world, character, proposal=proposal)

    assert step.result.accepted is False
    failed_memories = [
        memory for memory in step.memories
        if memory.source.value == "experienced"
    ]
    assert len(failed_memories) == 1
    memory = failed_memories[0]
    assert "rejected" in memory.content
    assert "no remaining quantity" in memory.content.lower()
    assert "action:drink" in memory.tags
    assert "outcome:rejected" in memory.tags
    assert "failure:resource_depleted" in memory.tags
    assert step.result.failure_code == "resource_depleted"
    assert "target:object_id:empty-water" in memory.tags
    assert "location:room" in memory.tags
    assert memory.event_id in {
        event.event_id for event in step.events
        if event.event_type == EventType.ACTION_REJECTED
    }

    persisted = store.list_memories(character.character_id)
    assert any(item.memory_id == memory.memory_id for item in persisted)
    assert memory.memory_id in character.memory_ids


def test_decision_policy_avoids_consumable_with_unchanged_known_bad_configuration():
    from app.domain.models import MemoryEntry, MemorySource
    from app.simulation.engine import consumable_failure_context_tag

    world, character = build_world_and_character()
    character.goals = []
    character.body.thirst = 0.8
    world.objects["bad-water"] = WorldObject(
        object_id="bad-water", name="Bad water", location_id="room",
        properties={
            "consumable_type": "water", "quantity": 2,
            "thirst_relief": 0, "consumption_duration_seconds": 300,
        },
    )
    world.objects["good-water"] = WorldObject(
        object_id="good-water", name="Good water", location_id="room",
        properties={"consumable_type": "water", "quantity": 2},
    )
    bad_item = world.objects["bad-water"]
    memory = MemoryEntry(
        character_id=character.character_id,
        source=MemorySource.EXPERIENCED,
        content="Drinking from bad-water was rejected.",
        tags=[
            "action:drink", "outcome:rejected",
            "failure:invalid_effect_configuration",
            "target:object_id:bad-water", "location:room",
            consumable_failure_context_tag(bad_item, "drink"),
        ],
    )

    observation = PerceptionEngine().observe(world, character)
    proposal = SimpleDecisionPolicy().decide(
        world, character, observation, memories=[memory]
    )

    assert proposal.action_type == "drink"
    assert proposal.parameters == {"object_id": "good-water"}


def test_decision_policy_reconsiders_consumable_after_configuration_changes():
    from app.domain.models import MemoryEntry, MemorySource
    from app.simulation.engine import consumable_failure_context_tag

    world, character = build_world_and_character()
    character.goals = []
    character.body.thirst = 0.8
    world.objects["water"] = WorldObject(
        object_id="water", name="Water", location_id="room",
        properties={
            "consumable_type": "water", "quantity": 2,
            "thirst_relief": 0, "consumption_duration_seconds": 300,
        },
    )
    old_context = consumable_failure_context_tag(world.objects["water"], "drink")
    memory = MemoryEntry(
        character_id=character.character_id,
        source=MemorySource.EXPERIENCED,
        content="Drinking was rejected due to invalid configuration.",
        tags=[
            "action:drink", "outcome:rejected",
            "failure:invalid_effect_configuration",
            "target:object_id:water", old_context,
        ],
    )
    world.objects["water"].properties["thirst_relief"] = 0.4

    observation = PerceptionEngine().observe(world, character)
    proposal = SimpleDecisionPolicy().decide(
        world, character, observation, memories=[memory]
    )

    assert proposal.action_type == "drink"
    assert proposal.parameters == {"object_id": "water"}


def test_goal_navigation_routes_over_character_learned_map():
    world, character = build_world_and_character()
    character.body.location_id = "room"
    character.known_location_ids = ["room", "hall", "garden"]
    character.known_exits = {
        "room": ["hall"],
        "hall": ["room", "garden"],
        "garden": ["hall"],
    }
    world.locations["room"].properties["exits"] = ["hall"]
    world.locations["hall"] = Location(
        location_id="hall", name="Hall", properties={"exits": ["room", "garden"]}
    )
    observation = PerceptionEngine().observe(world, character)

    proposal = SimpleDecisionPolicy().decide(world, character, observation)

    assert proposal.action_type == "move"
    assert proposal.parameters == {"destination_id": "hall"}
    assert "previously observed route" in proposal.rationale


def test_goal_navigation_does_not_use_unobserved_shortcut():
    world, character = build_world_and_character()
    character.goals[0].target_conditions["destination_id"] = "garden"
    character.known_location_ids = ["room", "garden"]
    character.known_exits = {"room": ["hall"]}
    world.locations["room"].properties["exits"] = ["hall"]
    world.locations["hall"] = Location(
        location_id="hall", name="Hall", properties={"exits": ["garden"]}
    )
    observation = PerceptionEngine().observe(world, character)

    proposal = SimpleDecisionPolicy().decide(world, character, observation)

    # The goal location is known, but the character has not learned a route to it.
    # Exploration may take the known frontier step; it must not invent a route.
    assert proposal.action_type == "move"
    assert proposal.parameters == {"destination_id": "hall"}
    assert "previously observed route" not in proposal.rationale


def test_goal_navigation_returns_no_route_when_destination_is_current():
    world, character = build_world_and_character()
    character.known_location_ids = ["room"]
    character.known_exits = {"room": ["garden"]}

    assert SimpleDecisionPolicy._find_known_route_step(
        character, "room", "room"
    ) is None


def test_unreachable_movement_failure_updates_learned_map_and_allows_relearning(tmp_path):
    store = SQLiteStore(tmp_path / "navigation-failure-learning.sqlite3")
    store.initialize()
    world, character = build_world_and_character()
    # The character remembers this connection, but the world has since closed it.
    character.known_location_ids = ["room", "garden"]
    character.known_exits = {
        "room": ["garden"],
        "garden": ["room"],
    }
    world.locations["room"].properties["exits"] = []

    engine = SimulationEngine(store)
    failed_step = engine.step(world, character)

    assert failed_step.proposal.action_type == "move"
    assert failed_step.proposal.parameters == {"destination_id": "garden"}
    assert failed_step.result.accepted is False
    assert failed_step.result.failure_code == "target_unreachable"
    assert character.known_exits["room"] == []
    failed_memory = next(
        memory for memory in failed_step.memories
        if memory.source.value == "experienced"
    )
    assert "failure:target_unreachable" in failed_memory.tags
    assert "target:destination_id:garden" in failed_memory.tags

    # With no observed or remembered route, the character no longer repeats it.
    retry_step = engine.step(world, character)
    assert retry_step.proposal.action_type == "wait"

    # A later direct observation of the restored exit reintroduces the edge.
    world.locations["room"].properties["exits"] = ["garden"]
    restored_step = engine.step(world, character)
    assert restored_step.observation.visible_exit_ids == ["garden"]
    assert restored_step.proposal.action_type == "move"
    assert restored_step.proposal.parameters == {"destination_id": "garden"}
    assert restored_step.result.accepted is True

def test_direct_observation_supersedes_outdated_current_location_belief():
    from app.domain.models import MemoryEntry, MemorySource, Observation
    from app.simulation.engine import BeliefEngine

    world, character = build_world_and_character()
    engine = BeliefEngine()
    first_observation = Observation(
        world_id=world.world_id,
        character_id=character.character_id,
        location_id="room",
        location_name="Room",
        visible_object_ids=["lamp"],
        observed_at=world.simulation_time,
    )
    first_memory = MemoryEntry(
        character_id=character.character_id,
        source=MemorySource.OBSERVED,
        content="I saw the lamp in the room.",
        occurred_at=world.simulation_time,
    )
    created = engine.record_observation(character, first_observation, first_memory)
    old_belief = character.beliefs[0]

    later_time = world.simulation_time + timedelta(hours=1)
    second_observation = Observation(
        world_id=world.world_id,
        character_id=character.character_id,
        location_id="garden",
        location_name="Garden",
        visible_object_ids=["lamp"],
        observed_at=later_time,
    )
    second_memory = MemoryEntry(
        character_id=character.character_id,
        source=MemorySource.OBSERVED,
        content="I saw the lamp in the garden.",
        occurred_at=later_time,
    )
    revised = engine.record_observation(character, second_observation, second_memory)

    assert len(character.beliefs) == 2
    new_belief = next(item for item in character.beliefs if item.object_value == "garden")
    assert old_belief.is_current is False
    assert old_belief.superseded_by_belief_id == new_belief.belief_id
    assert old_belief.source_memory_ids == [first_memory.memory_id]
    assert new_belief.is_current is True
    assert new_belief.source_memory_ids == [second_memory.memory_id]
    assert created[0].event_type == EventType.BELIEF_CREATED
    assert [event.event_type for event in revised] == [
        EventType.BELIEF_SUPERSEDED,
        EventType.BELIEF_CREATED,
    ]
    assert revised[0].payload["previous_value"] == "room"
    assert revised[0].payload["new_value"] == "garden"


def test_repeated_observation_does_not_supersede_same_current_location():
    from app.domain.models import MemoryEntry, MemorySource, Observation
    from app.simulation.engine import BeliefEngine

    world, character = build_world_and_character()
    engine = BeliefEngine()
    observation = Observation(
        world_id=world.world_id,
        character_id=character.character_id,
        location_id="room",
        location_name="Room",
        visible_object_ids=["lamp"],
    )
    first_memory = MemoryEntry(
        character_id=character.character_id,
        source=MemorySource.OBSERVED,
        content="Saw lamp.",
    )
    engine.record_observation(character, observation, first_memory)
    belief_id = character.beliefs[0].belief_id

    second_memory = MemoryEntry(
        character_id=character.character_id,
        source=MemorySource.OBSERVED,
        content="Saw lamp again.",
    )
    events = engine.record_observation(character, observation, second_memory)

    assert len(character.beliefs) == 1
    assert character.beliefs[0].belief_id == belief_id
    assert character.beliefs[0].is_current is True
    assert character.beliefs[0].evidence_count == 2
    assert len(events) == 1
    assert events[0].event_type == EventType.BELIEF_UPDATED

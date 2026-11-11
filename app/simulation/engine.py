"""First vertical slice: perceive, remember, decide, validate, act, and persist."""
from dataclasses import dataclass
from datetime import timedelta

from app.domain.models import (
    ActionProposal,
    ActionResult,
    CharacterState,
    EventType,
    GoalStatus,
    MemoryEntry,
    MemorySource,
    Observation,
    WorldEvent,
    WorldState,
)
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.needs import NeedsEngine


class PerceptionError(ValueError):
    """Raised when an inhabitant cannot perceive its current location."""


class PerceptionEngine:
    """Builds an observation from only the character's current surroundings."""

    def observe(self, world: WorldState, character: CharacterState) -> Observation:
        if character.world_id != world.world_id:
            raise PerceptionError("Character belongs to a different world.")

        location_id = character.body.location_id
        location = world.locations.get(location_id)
        if location is None:
            raise PerceptionError("Character's current location does not exist.")

        visible_objects = [
            obj for obj in world.objects.values()
            if obj.location_id == location_id
        ]
        exits = location.properties.get("exits", [])
        if not isinstance(exits, list):
            raise PerceptionError("Location exits must be a list.")

        visible_exit_ids = [
            destination_id for destination_id in exits
            if destination_id in world.locations
        ]

        return Observation(
            world_id=world.world_id,
            character_id=character.character_id,
            location_id=location_id,
            location_name=location.name,
            location_description=location.description,
            visible_object_ids=[obj.object_id for obj in visible_objects],
            visible_object_descriptions=[
                f"{obj.name}: {obj.description}".strip(": ")
                for obj in visible_objects
            ],
            visible_exit_ids=visible_exit_ids,
        )


class SimpleDecisionPolicy:
    """A deterministic test policy; it is not intended to model human cognition."""

    def decide(
        self,
        world: WorldState,
        character: CharacterState,
        observation: Observation,
    ) -> ActionProposal:
        active_goals = sorted(
            (goal for goal in character.goals if goal.status == GoalStatus.ACTIVE),
            key=lambda goal: goal.priority,
            reverse=True,
        )

        for goal in active_goals:
            destination_id = goal.target_conditions.get("destination_id")
            if destination_id and destination_id in observation.visible_exit_ids:
                return ActionProposal(
                    world_id=world.world_id,
                    actor_character_id=character.character_id,
                    action_type="move",
                    parameters={"destination_id": destination_id},
                    rationale=f"Selected a visible destination related to goal: {goal.description}",
                    proposed_at=world.simulation_time,
                )

        return ActionProposal(
            world_id=world.world_id,
            actor_character_id=character.character_id,
            action_type="wait",
            rationale="No active goal currently suggests an available movement.",
            proposed_at=world.simulation_time,
        )


@dataclass
class ActionExecution:
    """One consistent executor return shape for every action type."""

    result: ActionResult
    event: WorldEvent | None = None
    duration_seconds: int | None = None


class ActionExecutor:
    """Validates proposals against authoritative world state before mutation."""

    def execute(
        self,
        world: WorldState,
        character: CharacterState,
        proposal: ActionProposal,
    ) -> ActionExecution:
        if proposal.world_id != world.world_id:
            return ActionExecution(ActionResult(
                action_id=proposal.action_id,
                accepted=False,
                reason="Action belongs to a different world.",
            ))
        if proposal.actor_character_id != character.character_id:
            return ActionExecution(ActionResult(
                action_id=proposal.action_id,
                accepted=False,
                reason="Action actor does not match the character.",
            ))

        if proposal.action_type == "wait":
            return ActionExecution(ActionResult(
                action_id=proposal.action_id,
                accepted=True,
                reason="Character waits; no world position changed.",
            ), duration_seconds=world.tick_duration_seconds)

        if proposal.action_type != "move":
            return ActionExecution(ActionResult(
                action_id=proposal.action_id,
                accepted=False,
                reason=f"Unsupported action type: {proposal.action_type}",
            ))

        destination_id = proposal.parameters.get("destination_id")
        current_location = world.locations.get(character.body.location_id)
        if current_location is None:
            return ActionExecution(ActionResult(
                action_id=proposal.action_id,
                accepted=False,
                reason="Character's current location does not exist.",
            ))
        if destination_id not in world.locations:
            return ActionExecution(ActionResult(
                action_id=proposal.action_id,
                accepted=False,
                reason="Destination does not exist.",
            ))

        allowed_exits = current_location.properties.get("exits", [])
        if not isinstance(allowed_exits, list) or destination_id not in allowed_exits:
            return ActionExecution(ActionResult(
                action_id=proposal.action_id,
                accepted=False,
                reason="Destination is not reachable from the current location.",
            ))

        travel_times = current_location.properties.get("travel_durations_seconds", {})
        if not isinstance(travel_times, dict):
            return ActionExecution(ActionResult(
                action_id=proposal.action_id,
                accepted=False,
                reason="Location travel_durations_seconds must be a mapping.",
            ))
        duration_seconds = travel_times.get(destination_id, world.tick_duration_seconds)
        if isinstance(duration_seconds, bool) or not isinstance(duration_seconds, int) or duration_seconds < 1:
            return ActionExecution(ActionResult(
                action_id=proposal.action_id,
                accepted=False,
                reason="Travel duration must be a positive integer number of seconds.",
            ))

        previous_location_id = character.body.location_id
        character.body.location_id = destination_id
        completion_time = world.simulation_time + timedelta(seconds=duration_seconds)
        event = WorldEvent(
            world_id=world.world_id,
            event_type=EventType.ACTION_EXECUTED,
            actor_character_id=character.character_id,
            occurred_at=completion_time,
            location_id=destination_id,
            payload={
                "action_id": proposal.action_id,
                "action_type": "move",
                "from_location_id": previous_location_id,
                "to_location_id": destination_id,
            },
        )
        result = ActionResult(
            action_id=proposal.action_id,
            accepted=True,
            reason="Movement completed.",
            resulting_event_ids=[event.event_id],
            completed_at=completion_time,
        )
        return ActionExecution(result=result, event=event, duration_seconds=duration_seconds)


@dataclass
class SimulationStep:
    observation: Observation
    proposal: ActionProposal
    result: ActionResult
    events: list[WorldEvent]
    memories: list[MemoryEntry]


class SimulationEngine:
    def __init__(
        self,
        store: SQLiteStore,
        perception: PerceptionEngine | None = None,
        decision_policy: SimpleDecisionPolicy | None = None,
        executor: ActionExecutor | None = None,
    ):
        self.store = store
        self.perception = perception or PerceptionEngine()
        self.decision_policy = decision_policy or SimpleDecisionPolicy()
        self.executor = executor or ActionExecutor()
        self.needs_engine = NeedsEngine()

    def step(
        self,
        world: WorldState,
        character: CharacterState,
        proposal: ActionProposal | None = None,
    ) -> SimulationStep:
        # Work on private copies. The caller's live objects are updated only
        # after SQLite commits the complete step successfully.
        working_world = world.model_copy(deep=True)
        working_character = character.model_copy(deep=True)

        observation = self.perception.observe(working_world, working_character)
        observation.observed_at = working_world.simulation_time
        selected_proposal = proposal or self.decision_policy.decide(
            working_world, working_character, observation
        )

        # A replayed action ID returns its original result without applying it
        # again or writing duplicate events and memories.
        previous_result = self.store.get_action_result(selected_proposal.action_id)
        if previous_result is not None:
            return SimulationStep(
                observation=observation,
                proposal=selected_proposal,
                result=previous_result,
                events=[],
                memories=[],
            )

        events: list[WorldEvent] = []
        memories: list[MemoryEntry] = []

        observation_event = WorldEvent(
            world_id=working_world.world_id,
            event_type=EventType.OBSERVATION_RECORDED,
            actor_character_id=working_character.character_id,
            occurred_at=working_world.simulation_time,
            location_id=observation.location_id,
            payload=observation.model_dump(mode="json"),
        )
        events.append(observation_event)

        observed_memory = MemoryEntry(
            character_id=working_character.character_id,
            source=MemorySource.OBSERVED,
            content=(
                f"I am at {observation.location_name}. "
                f"{observation.location_description} "
                f"Visible: {', '.join(observation.visible_object_descriptions) or 'nothing notable'}."
            ),
            event_id=observation_event.event_id,
            occurred_at=working_world.simulation_time,
            recorded_at=working_world.simulation_time,
        )
        working_character.memory_ids.append(observed_memory.memory_id)
        memories.append(observed_memory)
        events.append(WorldEvent(
            world_id=working_world.world_id,
            event_type=EventType.MEMORY_RECORDED,
            actor_character_id=working_character.character_id,
            occurred_at=working_world.simulation_time,
            location_id=observation.location_id,
            payload={
                "memory_id": observed_memory.memory_id,
                "source": observed_memory.source.value,
            },
        ))

        events.append(WorldEvent(
            world_id=working_world.world_id,
            event_type=EventType.ACTION_PROPOSED,
            actor_character_id=working_character.character_id,
            occurred_at=working_world.simulation_time,
            location_id=working_character.body.location_id,
            payload=selected_proposal.model_dump(mode="json"),
        ))

        execution = self.executor.execute(
            working_world, working_character, selected_proposal
        )
        result = execution.result
        duration_seconds = execution.duration_seconds or working_world.tick_duration_seconds
        completion_time = working_world.simulation_time + timedelta(seconds=duration_seconds)
        result.completed_at = completion_time

        if result.accepted and execution.event is not None:
            events.append(execution.event)
            movement_memory = MemoryEntry(
                character_id=working_character.character_id,
                source=MemorySource.EXPERIENCED,
                content=(
                    f"I moved from {execution.event.payload['from_location_id']} "
                    f"to {execution.event.payload['to_location_id']}."
                ),
                event_id=execution.event.event_id,
                occurred_at=completion_time,
                recorded_at=completion_time,
            )
            working_character.memory_ids.append(movement_memory.memory_id)
            memories.append(movement_memory)
        elif not result.accepted:
            events.append(WorldEvent(
                world_id=working_world.world_id,
                event_type=EventType.ACTION_REJECTED,
                actor_character_id=working_character.character_id,
                occurred_at=working_world.simulation_time,
                location_id=working_character.body.location_id,
                payload={
                    "action_id": selected_proposal.action_id,
                    "reason": result.reason,
                },
            ))

        # Advance bodily needs over the action duration on the private copy.
        self.needs_engine.advance(working_character.body, duration_seconds)

        # Observations/events/memories above belong to the step's start time.
        working_world.simulation_time = completion_time
        working_world.simulation_tick += 1

        # One transaction covers snapshots, event history, memories and the
        # action ledger. If any write fails, none of them becomes durable.
        self.store.commit_step(
            world=working_world,
            character=working_character,
            events=events,
            memories=memories,
            action_result=result,
        )

        # Publish the committed state to the caller's objects only after commit.
        world.simulation_time = working_world.simulation_time
        world.simulation_tick = working_world.simulation_tick
        character.body = working_character.body
        character.memory_ids = working_character.memory_ids

        return SimulationStep(
            observation=observation,
            proposal=selected_proposal,
            result=result,
            events=events,
            memories=memories,
        )

"""First vertical slice: perceive, remember, decide, validate, act, persist."""
from dataclasses import dataclass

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

        # Only expose exits that point to known locations. Do not expose
        # descriptions or contents of destinations before the character arrives.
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
                )

        return ActionProposal(
            world_id=world.world_id,
            actor_character_id=character.character_id,
            action_type="wait",
            rationale="No active goal currently suggests an available movement.",
        )


class ActionExecutor:
    """Validates proposals against authoritative world state before mutation."""

    def execute(
        self,
        world: WorldState,
        character: CharacterState,
        proposal: ActionProposal,
    ) -> ActionResult | tuple[ActionResult, WorldEvent]:
        if proposal.world_id != world.world_id:
            return ActionResult(
                action_id=proposal.action_id,
                accepted=False,
                reason="Action belongs to a different world.",
            )
        if proposal.actor_character_id != character.character_id:
            return ActionResult(
                action_id=proposal.action_id,
                accepted=False,
                reason="Action actor does not match the character.",
            )

        if proposal.action_type == "wait":
            return ActionResult(
                action_id=proposal.action_id,
                accepted=True,
                reason="Character waits; no world position changed.",
            )

        if proposal.action_type != "move":
            return ActionResult(
                action_id=proposal.action_id,
                accepted=False,
                reason=f"Unsupported action type: {proposal.action_type}",
            )

        destination_id = proposal.parameters.get("destination_id")
        current_location = world.locations.get(character.body.location_id)
        if current_location is None:
            return ActionResult(
                action_id=proposal.action_id,
                accepted=False,
                reason="Character's current location does not exist.",
            )
        if destination_id not in world.locations:
            return ActionResult(
                action_id=proposal.action_id,
                accepted=False,
                reason="Destination does not exist.",
            )

        allowed_exits = current_location.properties.get("exits", [])
        if destination_id not in allowed_exits:
            return ActionResult(
                action_id=proposal.action_id,
                accepted=False,
                reason="Destination is not reachable from the current location.",
            )

        previous_location_id = character.body.location_id
        character.body.location_id = destination_id
        event = WorldEvent(
            world_id=world.world_id,
            event_type=EventType.ACTION_EXECUTED,
            actor_character_id=character.character_id,
            location_id=destination_id,
            payload={
                "action_id": proposal.action_id,
                "action_type": "move",
                "from_location_id": previous_location_id,
                "to_location_id": destination_id,
            },
        )
        return ActionResult(
            action_id=proposal.action_id,
            accepted=True,
            reason="Movement completed.",
            resulting_event_ids=[event.event_id],
        ), event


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

    def _record_event(self, event: WorldEvent, events: list[WorldEvent]) -> None:
        self.store.append_event(event)
        events.append(event)

    def step(self, world: WorldState, character: CharacterState) -> SimulationStep:
        events: list[WorldEvent] = []
        memories: list[MemoryEntry] = []

        observation = self.perception.observe(world, character)
        observation_event = WorldEvent(
            world_id=world.world_id,
            event_type=EventType.OBSERVATION_RECORDED,
            actor_character_id=character.character_id,
            location_id=observation.location_id,
            payload=observation.model_dump(mode="json"),
        )
        self._record_event(observation_event, events)

        memory = MemoryEntry(
            character_id=character.character_id,
            source=MemorySource.OBSERVED,
            content=(
                f"I am at {observation.location_name}. "
                f"{observation.location_description} "
                f"Visible: {', '.join(observation.visible_object_descriptions) or 'nothing notable'}."
            ),
            event_id=observation_event.event_id,
        )
        self.store.save_memory(memory)
        character.memory_ids.append(memory.memory_id)
        memories.append(memory)
        memory_event = WorldEvent(
            world_id=world.world_id,
            event_type=EventType.MEMORY_RECORDED,
            actor_character_id=character.character_id,
            location_id=observation.location_id,
            payload={"memory_id": memory.memory_id, "source": memory.source.value},
        )
        self._record_event(memory_event, events)

        proposal = self.decision_policy.decide(world, character, observation)
        proposed_event = WorldEvent(
            world_id=world.world_id,
            event_type=EventType.ACTION_PROPOSED,
            actor_character_id=character.character_id,
            location_id=character.body.location_id,
            payload=proposal.model_dump(mode="json"),
        )
        self._record_event(proposed_event, events)

        execution = self.executor.execute(world, character, proposal)
        if isinstance(execution, tuple):
            result, action_event = execution
        else:
            result, action_event = execution, None

        if result.accepted and action_event is not None:
            self._record_event(action_event, events)
            movement_memory = MemoryEntry(
                character_id=character.character_id,
                source=MemorySource.EXPERIENCED,
                content=(
                    f"I moved from {action_event.payload['from_location_id']} "
                    f"to {action_event.payload['to_location_id']}."
                ),
                event_id=action_event.event_id,
            )
            self.store.save_memory(movement_memory)
            character.memory_ids.append(movement_memory.memory_id)
            memories.append(movement_memory)
        elif not result.accepted:
            rejected_event = WorldEvent(
                world_id=world.world_id,
                event_type=EventType.ACTION_REJECTED,
                actor_character_id=character.character_id,
                location_id=character.body.location_id,
                payload={"action_id": proposal.action_id, "reason": result.reason},
            )
            self._record_event(rejected_event, events)

        self.store.save_world(world)
        self.store.save_character(character)
        return SimulationStep(
            observation=observation,
            proposal=proposal,
            result=result,
            events=events,
            memories=memories,
        )

"""First vertical slice: perceive, remember, decide, validate, act, and persist."""
import hashlib
import json
from dataclasses import dataclass
from datetime import timedelta

from app.domain.models import (
    ActionProposal,
    ActionResult,
    Belief,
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
from app.simulation.biology import BiologicalEngine
from app.simulation.physical_development import PhysicalDevelopmentEngine
from app.simulation.physical_adaptation import PhysicalAdaptationEngine
from app.simulation.goals import GoalEngine
from app.simulation.social import select_location_report
from app.simulation.memory import MemoryQuery, MemoryRetrievalEngine
from app.simulation.timed_harvest import (
    TimedHarvestAuthorization, TimedHarvestAuthority, TimedHarvestCommit,
    TimedHarvestRequest, TimedHarvestPreconditions, proposal_identity, attempt_identity,
)
from pydantic import ValidationError


def _v3_action_request_fingerprint(proposal: ActionProposal) -> str:
    """Immutable action identity; never persist rationale or private provider traces."""
    payload = {
        "contract": "ace.core_v3_economic_action_identity.v1",
        "world_id": proposal.world_id,
        "actor_id": proposal.actor_character_id,
        "action_type": proposal.action_type,
        "parameters": proposal.model_dump(mode="json")["parameters"],
    }
    return hashlib.sha256(json.dumps(
        payload, sort_keys=True, separators=(",", ":"),
    ).encode("utf-8")).hexdigest()


def consumable_failure_context_tag(item, action_type: str) -> str:
    """Fingerprint only configuration fields that determine consumable validity."""
    effect_key = "hunger_relief" if action_type == "eat" else "thirst_relief"
    context = {
        "consumable_type": item.properties.get("consumable_type"),
        "effect": item.properties.get(effect_key, 0.25),
        "duration": item.properties.get("consumption_duration_seconds", 300),
    }
    encoded = json.dumps(context, sort_keys=True, separators=(",", ":"), default=str)
    digest = hashlib.sha256(encoded.encode("utf-8")).hexdigest()[:16]
    return f"failure-context:{digest}"




class KnowledgeEngine:
    """Integrates direct observations into an inhabitant's limited world knowledge."""

    def learn_from(self, character: CharacterState, observation: Observation) -> None:
        if observation.character_id != character.character_id:
            raise ValueError("Observation belongs to a different character.")
        if observation.location_id not in character.known_location_ids:
            character.known_location_ids.append(observation.location_id)
        known = character.known_exits.setdefault(observation.location_id, [])
        for exit_id in observation.visible_exit_ids:
            if exit_id not in known:
                known.append(exit_id)

    def record_unreachable_exit(
        self,
        character: CharacterState,
        location_id: str,
        destination_id: str,
    ) -> bool:
        """Remove a learned edge after the authoritative world rejects it."""
        known = character.known_exits.get(location_id, [])
        if destination_id not in known:
            return False
        known.remove(destination_id)
        return True


class BeliefEngine:
    """Maintains evidence-grounded beliefs and revises current-location claims."""

    def record_observation(
        self,
        character: CharacterState,
        observation: Observation,
        memory: MemoryEntry,
    ) -> list[WorldEvent]:
        if observation.character_id != character.character_id:
            raise ValueError("Observation belongs to a different character.")
        if memory.character_id != character.character_id:
            raise ValueError("Evidence memory belongs to a different character.")
        if memory.source != MemorySource.OBSERVED:
            raise ValueError("Direct observation beliefs require observed memory.")

        events: list[WorldEvent] = []
        for object_id in observation.visible_object_ids:
            statement = (
                f"Object '{object_id}' is currently located in "
                f"'{observation.location_id}'."
            )
            belief = next(
                (
                    item for item in character.beliefs
                    if item.subject_id == object_id
                    and item.predicate == "current_location"
                    and item.object_value == observation.location_id
                    and item.is_current
                ),
                None,
            )
            if belief is None:
                belief = Belief(
                    statement=statement,
                    confidence=memory.confidence,
                    source_memory_ids=[memory.memory_id],
                    formed_at=observation.observed_at,
                    last_updated_at=observation.observed_at,
                    evidence_count=1,
                    subject_id=object_id,
                    predicate="current_location",
                    object_value=observation.location_id,
                )
                for previous in character.beliefs:
                    if (
                        previous.is_current
                        and previous.subject_id == object_id
                        and previous.predicate == "current_location"
                        and previous.object_value != observation.location_id
                    ):
                        previous.is_current = False
                        previous.superseded_by_belief_id = belief.belief_id
                        previous.last_updated_at = observation.observed_at
                        events.append(WorldEvent(
                            world_id=observation.world_id,
                            event_type=EventType.BELIEF_SUPERSEDED,
                            actor_character_id=character.character_id,
                            occurred_at=observation.observed_at,
                            location_id=observation.location_id,
                            payload={
                                "belief_id": previous.belief_id,
                                "superseded_by_belief_id": belief.belief_id,
                                "subject_id": object_id,
                                "predicate": "current_location",
                                "previous_value": previous.object_value,
                                "new_value": observation.location_id,
                                "evidence_memory_id": memory.memory_id,
                            },
                        ))
                character.beliefs.append(belief)
                event_type = EventType.BELIEF_CREATED
            else:
                if memory.memory_id in belief.source_memory_ids:
                    continue
                belief.source_memory_ids.append(memory.memory_id)
                belief.evidence_count = len(belief.source_memory_ids)
                belief.confidence = max(belief.confidence, memory.confidence)
                belief.last_updated_at = observation.observed_at
                event_type = EventType.BELIEF_UPDATED

            events.append(WorldEvent(
                world_id=observation.world_id,
                event_type=event_type,
                actor_character_id=character.character_id,
                occurred_at=observation.observed_at,
                location_id=observation.location_id,
                payload={
                    "belief_id": belief.belief_id,
                    "statement": belief.statement,
                    "subject_id": belief.subject_id,
                    "predicate": belief.predicate,
                    "object_value": belief.object_value,
                    "evidence_memory_id": memory.memory_id,
                    "evidence_count": belief.evidence_count,
                    "confidence": belief.confidence,
                    "is_current": belief.is_current,
                },
            ))

        # Ownership knowledge is a separate, evidence-grounded belief. A null
        # owner is represented explicitly as unowned, not as missing knowledge.
        for object_id, owner_id in observation.visible_object_owners.items():
            owner_value = owner_id if owner_id is not None else "__unowned__"
            statement = (
                f"Object '{object_id}' is owned by character '{owner_id}'."
                if owner_id is not None
                else f"Object '{object_id}' is currently unowned."
            )
            belief = next((
                item for item in character.beliefs
                if item.subject_id == object_id
                and item.predicate == "current_owner"
                and item.is_current
                and item.object_value == owner_value
            ), None)
            if belief is None:
                belief = Belief(
                    statement=statement,
                    confidence=memory.confidence,
                    source_memory_ids=[memory.memory_id],
                    formed_at=observation.observed_at,
                    last_updated_at=observation.observed_at,
                    evidence_count=1,
                    subject_id=object_id,
                    predicate="current_owner",
                    object_value=owner_value,
                )
                for previous in character.beliefs:
                    if (
                        previous.is_current
                        and previous.subject_id == object_id
                        and previous.predicate == "current_owner"
                        and previous.object_value != owner_value
                    ):
                        previous.is_current = False
                        previous.superseded_by_belief_id = belief.belief_id
                        previous.last_updated_at = observation.observed_at
                        events.append(WorldEvent(
                            world_id=observation.world_id,
                            event_type=EventType.BELIEF_SUPERSEDED,
                            actor_character_id=character.character_id,
                            occurred_at=observation.observed_at,
                            location_id=observation.location_id,
                            payload={
                                "belief_id": previous.belief_id,
                                "superseded_by_belief_id": belief.belief_id,
                                "subject_id": object_id,
                                "predicate": "current_owner",
                                "previous_value": previous.object_value,
                                "new_value": owner_value,
                                "evidence_memory_id": memory.memory_id,
                            },
                        ))
                character.beliefs.append(belief)
                owner_event_type = EventType.BELIEF_CREATED
            else:
                if memory.memory_id in belief.source_memory_ids:
                    continue
                belief.source_memory_ids.append(memory.memory_id)
                belief.evidence_count = len(belief.source_memory_ids)
                belief.confidence = max(belief.confidence, memory.confidence)
                belief.last_updated_at = observation.observed_at
                owner_event_type = EventType.BELIEF_UPDATED

            events.append(WorldEvent(
                world_id=observation.world_id,
                event_type=owner_event_type,
                actor_character_id=character.character_id,
                occurred_at=observation.observed_at,
                location_id=observation.location_id,
                payload={
                    "belief_id": belief.belief_id,
                    "statement": belief.statement,
                    "subject_id": object_id,
                    "predicate": "current_owner",
                    "object_value": owner_value,
                    "evidence_memory_id": memory.memory_id,
                    "evidence_count": belief.evidence_count,
                    "confidence": belief.confidence,
                    "is_current": belief.is_current,
                },
            ))
        return events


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
            visible_object_owners={
                obj.object_id: obj.owner_character_id for obj in visible_objects
            },
            visible_exit_ids=visible_exit_ids,
        )


class SimpleDecisionPolicy:
    """Deterministic baseline policy using needs, visible resources, and active goals.

    This is a transparent rule-based policy, not a human cognition model.
    """

    use_location_testimony = False

    def __init__(self, *, use_location_testimony: bool = False):
        self.use_location_testimony = use_location_testimony

    def decide(
        self,
        world: WorldState,
        character: CharacterState,
        observation: Observation,
        memories: list[MemoryEntry] | None = None,
    ) -> ActionProposal:
        def proposal(action_type: str, parameters: dict | None = None, rationale: str = ""):
            return ActionProposal(
                world_id=world.world_id,
                actor_character_id=character.character_id,
                action_type=action_type,
                parameters=parameters or {},
                rationale=rationale,
                proposed_at=world.simulation_time,
            )

        memories = memories or []
        retrieval = MemoryRetrievalEngine()

        def has_current_configuration_failure(obj, action_type):
            relevant_codes = {"invalid_effect_configuration", "invalid_duration"}
            context_tag = consumable_failure_context_tag(obj, action_type)
            target_tag = f"target:object_id:{obj.object_id}"
            return any(
                memory.source == MemorySource.EXPERIENCED
                and target_tag in memory.tags
                and context_tag in memory.tags
                and any(f"failure:{code}" in memory.tags for code in relevant_codes)
                and f"action:{action_type}" in memory.tags
                for memory in memories
            )

        def familiarity_key(obj):
            recalled = retrieval.retrieve(
                memories,
                MemoryQuery(tags=(f"consumed:{obj.object_id}",), limit=1),
            )
            return (0 if recalled else 1, obj.object_id)

        visible_objects = [
            world.objects[object_id]
            for object_id in observation.visible_object_ids
            if object_id in world.objects
        ]

        if character.body.thirst >= 0.6:
            water = sorted(
                (obj for obj in visible_objects
                 if obj.properties.get("consumable_type") == "water"
                 and isinstance(obj.properties.get("quantity", 0), (int, float))
                 and not isinstance(obj.properties.get("quantity", 0), bool)
                 and obj.properties.get("quantity", 0) >= 1
                 and not has_current_configuration_failure(obj, "drink")),
                key=familiarity_key,
            )
            if water:
                familiar = familiarity_key(water[0])[0] == 0
                rationale = (
                    "Selected water previously consumed successfully, based on personal memory."
                    if familiar else "Thirst is high and water is available nearby."
                )
                return proposal("drink", {"object_id": water[0].object_id}, rationale)

        if character.body.hunger >= 0.6:
            food = sorted(
                (obj for obj in visible_objects
                 if obj.properties.get("consumable_type") == "food"
                 and isinstance(obj.properties.get("quantity", 0), (int, float))
                 and not isinstance(obj.properties.get("quantity", 0), bool)
                 and obj.properties.get("quantity", 0) >= 1
                 and not has_current_configuration_failure(obj, "eat")),
                key=familiarity_key,
            )
            if food:
                familiar = familiarity_key(food[0])[0] == 0
                rationale = (
                    "Selected food previously consumed successfully, based on personal memory."
                    if familiar else "Hunger is high and food is available nearby."
                )
                return proposal("eat", {"object_id": food[0].object_id}, rationale)

        if character.body.energy <= 0.2:
            return proposal("sleep", rationale="Energy is low; sleep is selected for recovery.")

        active_goals = sorted(
            (goal for goal in character.goals if goal.status == GoalStatus.ACTIVE),
            key=lambda goal: goal.priority,
            reverse=True,
        )

        for goal in active_goals:
            destination_id = goal.target_conditions.get("destination_id")
            if not isinstance(destination_id, str) or not destination_id:
                object_id = goal.target_conditions.get("object_id")
                if (self.use_location_testimony and isinstance(object_id, str) and object_id
                        and object_id not in observation.visible_object_ids):
                    lead = select_location_report(
                        character, memories, object_id, observation.observed_at,
                    )
                    if lead is not None:
                        location, memory_id = lead
                        step = (
                            location if location in observation.visible_exit_ids else
                            self._find_known_route_step(character, observation.location_id, location)
                        )
                        if step in observation.visible_exit_ids:
                            return proposal(
                                "move", {"destination_id": step},
                                f"Checking a reported object location from memory {memory_id}.",
                            )
                continue
            if destination_id in observation.visible_exit_ids:
                return proposal(
                    "move", {"destination_id": destination_id},
                    f"Selected a visible destination related to goal: {goal.description}",
                )
            route_step = self._find_known_route_step(
                character, observation.location_id, destination_id
            )
            if route_step is not None:
                return proposal(
                    "move", {"destination_id": route_step},
                    f"Following a previously observed route toward goal: {goal.description}",
                )

        exploration_step = self._find_exploration_step(character, observation)
        if exploration_step is not None:
            return proposal(
                "move", {"destination_id": exploration_step},
                "Exploring an exit using only the character's learned spatial knowledge.",
            )

        return proposal("wait", rationale="No currently available need-related action, goal-directed movement, or known frontier.")

    @staticmethod
    def _find_known_route_step(
        character: CharacterState, current_location_id: str, destination_id: str
    ) -> str | None:
        """Return the first step on a shortest route in the character's learned map."""
        if current_location_id == destination_id:
            return None
        known_locations = set(character.known_location_ids)
        if destination_id not in known_locations:
            return None

        queue: list[tuple[str, str | None]] = [(current_location_id, None)]
        visited = {current_location_id}
        index = 0
        while index < len(queue):
            location_id, first_step = queue[index]
            index += 1
            for neighbor in sorted(character.known_exits.get(location_id, [])):
                if neighbor == destination_id:
                    return neighbor if first_step is None else first_step
                if neighbor in known_locations and neighbor not in visited:
                    visited.add(neighbor)
                    queue.append((
                        neighbor,
                        neighbor if first_step is None else first_step,
                    ))
        return None

    @staticmethod
    def _find_exploration_step(character: CharacterState, observation: Observation) -> str | None:
        """Return the first step toward the nearest known unexplored exit.

        The search graph is built exclusively from exits the character has
        personally observed. Unknown destinations are treated as frontiers:
        their identifiers are known, but their contents and connections are not.
        """
        known_locations = set(character.known_location_ids)
        current = observation.location_id

        direct_frontiers = sorted(
            destination for destination in observation.visible_exit_ids
            if destination not in known_locations
        )
        if direct_frontiers:
            return direct_frontiers[0]

        # Breadth-first search over the character's learned map. Sorting keeps
        # tie-breaking deterministic and independent of dictionary insertion order.
        queue: list[tuple[str, str | None]] = [(current, None)]
        visited = {current}
        index = 0
        while index < len(queue):
            location_id, first_step = queue[index]
            index += 1
            exits = character.known_exits.get(location_id, [])
            frontier_exists = any(destination not in known_locations for destination in exits)
            if frontier_exists and location_id != current:
                return first_step
            for destination in sorted(exits):
                if destination in known_locations and destination not in visited:
                    visited.add(destination)
                    queue.append((
                        destination,
                        destination if first_step is None else first_step,
                    ))
        return None


@dataclass
class ActionExecution:
    """One consistent executor return shape for every action type."""

    result: ActionResult
    event: WorldEvent | None = None
    duration_seconds: int | None = None
    body_effects: dict[str, float] | None = None
    work_session: dict | None = None
    work_break: dict | None = None
    owned_food: dict | None = None
    timed_harvest: TimedHarvestCommit | None = None


class ActionExecutor:
    """Validates proposals against authoritative world state before mutation."""

    def execute(
        self,
        world: WorldState,
        character: CharacterState,
        proposal: ActionProposal,
        world_characters: list[CharacterState] | None = None,
        employment_engine=None,
        shift_engine=None,
        inventory_store: SQLiteStore | None = None,
    ) -> ActionExecution:
        if proposal.world_id != world.world_id:
            return ActionExecution(ActionResult(
                action_id=proposal.action_id,
                accepted=False,
                reason="Action belongs to a different world.", failure_code="world_mismatch",
            ))
        if proposal.actor_character_id != character.character_id:
            return ActionExecution(ActionResult(
                action_id=proposal.action_id,
                accepted=False,
                reason="Action actor does not match the character.", failure_code="actor_mismatch",
            ))

        if proposal.action_type in {"claim", "transfer"}:
            object_id = proposal.parameters.get("object_id")
            item = world.objects.get(object_id)
            if item is None or item.location_id != character.body.location_id:
                return ActionExecution(ActionResult(
                    action_id=proposal.action_id, accepted=False,
                    reason="Object is not available in the current location.",
                    failure_code="target_unavailable",
                ))

            if proposal.action_type == "claim":
                if item.owner_character_id is not None:
                    return ActionExecution(ActionResult(
                        action_id=proposal.action_id, accepted=False,
                        reason="Object already has an owner.", failure_code="already_owned",
                    ))
                item.owner_character_id = character.character_id
                event_type = EventType.OBJECT_CLAIMED
                payload = {
                    "action_id": proposal.action_id,
                    "object_id": item.object_id,
                    "owner_character_id": character.character_id,
                }
                reason = f"Claimed {item.name}."
            else:
                if item.owner_character_id != character.character_id:
                    return ActionExecution(ActionResult(
                        action_id=proposal.action_id, accepted=False,
                        reason="Only the current owner can transfer this object.",
                        failure_code="not_owner",
                    ))
                recipient_id = proposal.parameters.get("recipient_character_id")
                participants = {person.character_id: person for person in (world_characters or [])}
                recipient = participants.get(recipient_id)
                if recipient is None or recipient.world_id != world.world_id:
                    return ActionExecution(ActionResult(
                        action_id=proposal.action_id, accepted=False,
                        reason="Recipient is not present in the supplied world population.",
                        failure_code="recipient_unavailable",
                    ))
                if recipient.character_id == character.character_id:
                    return ActionExecution(ActionResult(
                        action_id=proposal.action_id, accepted=False,
                        reason="An object cannot be transferred to its current owner.",
                        failure_code="invalid_recipient",
                    ))
                if recipient.body.location_id != character.body.location_id:
                    return ActionExecution(ActionResult(
                        action_id=proposal.action_id, accepted=False,
                        reason="Recipient must be in the same location.",
                        failure_code="recipient_not_co_located",
                    ))
                previous_owner_id = item.owner_character_id
                item.owner_character_id = recipient.character_id
                event_type = EventType.OBJECT_TRANSFERRED
                payload = {
                    "action_id": proposal.action_id,
                    "object_id": item.object_id,
                    "from_character_id": previous_owner_id,
                    "to_character_id": recipient.character_id,
                }
                reason = f"Transferred {item.name}."

            completion_time = world.simulation_time + timedelta(seconds=world.tick_duration_seconds)
            event = WorldEvent(
                world_id=world.world_id,
                event_type=event_type,
                actor_character_id=character.character_id,
                occurred_at=completion_time,
                location_id=character.body.location_id,
                payload=payload,
            )
            return ActionExecution(
                result=ActionResult(
                    action_id=proposal.action_id, accepted=True, reason=reason,
                    resulting_event_ids=[event.event_id], completed_at=completion_time,
                ),
                event=event,
                duration_seconds=world.tick_duration_seconds,
            )

        if proposal.action_type == "wait":
            return ActionExecution(ActionResult(
                action_id=proposal.action_id,
                accepted=True,
                reason="Character waits; no world position changed.",
            ), duration_seconds=world.tick_duration_seconds)

        if proposal.action_type == "eat_owned_flour":
            from app.simulation.household_market import paid_flour_stack_for_owner
            day=proposal.parameters.get("local_day")
            if type(day) is not int or day<0 or inventory_store is None:
                return ActionExecution(ActionResult(
                    action_id=proposal.action_id,accepted=False,
                    reason="A valid local day and real inventory authority are required.",
                    failure_code="invalid_paid_food_request"))
            if character.body.hunger<0.4:
                return ActionExecution(ActionResult(
                    action_id=proposal.action_id,accepted=False,
                    reason="Character is not hungry enough to eat.",
                    failure_code="not_hungry"))
            with inventory_store._connect() as c:
                consumed_exists=c.execute("""SELECT 1 FROM sqlite_master WHERE type='table'
                    AND name='household_food_consumption'""").fetchone()
                prior=consumed_exists and c.execute("""SELECT 1 FROM household_food_consumption
                    WHERE world_id=? AND buyer_character_id=? AND local_day=?""",
                    (world.world_id,character.character_id,day)).fetchone()
                stack=paid_flour_stack_for_owner(c,world.world_id,
                    character.character_id,character.body.location_id)
            if prior or stack is None:
                return ActionExecution(ActionResult(
                    action_id=proposal.action_id,accepted=False,
                    reason="No unconsumed locally owned flour with purchase provenance.",
                    failure_code="paid_food_unavailable"))
            # Nutrition is a physical property of the scenario's edible
            # product, not a discretionary household decision or money grant.
            relief=world.properties.get("paid_flour_hunger_relief",0.55)
            if (type(relief) not in (int,float) or not 0<relief<=1):
                return ActionExecution(ActionResult(
                    action_id=proposal.action_id,accepted=False,
                    reason="Purchased food must have valid physical nutritional relief.",
                    failure_code="invalid_paid_food_nutrition"))
            duration=world.properties.get("paid_food_duration_seconds",1800)
            if type(duration) is not int or not 1<=duration<=86400:
                return ActionExecution(ActionResult(
                    action_id=proposal.action_id,accepted=False,
                    reason="Paid food consumption duration must be 1..86400 seconds.",
                    failure_code="invalid_duration"))
            completed=world.simulation_time+timedelta(seconds=duration)
            event=WorldEvent(world_id=world.world_id,event_type=EventType.ACTION_EXECUTED,
                actor_character_id=character.character_id,occurred_at=completed,
                location_id=character.body.location_id,
                payload={"action_id":proposal.action_id,"action_type":"eat_owned_flour",
                         "stack_id":stack.stack_id,"local_day":day,
                         "quantity":1,"duration_seconds":duration})
            return ActionExecution(
                result=ActionResult(action_id=proposal.action_id,accepted=True,
                    reason="Consumed privately purchased food.",
                    resulting_event_ids=[event.event_id],completed_at=completed),
                event=event,duration_seconds=duration,
                body_effects={"hunger_relief":relief},
                owned_food={"world_id":world.world_id,"actor_id":character.character_id,
                    "location_id":character.body.location_id,"local_day":day,
                    "stack_id":stack.stack_id,"consumed_at":completed})

        if proposal.action_type in {"eat", "drink"}:
            object_id = proposal.parameters.get("object_id")
            item = world.objects.get(object_id)
            expected_kind = "food" if proposal.action_type == "eat" else "water"
            if item is None or item.location_id != character.body.location_id:
                return ActionExecution(ActionResult(
                    action_id=proposal.action_id, accepted=False,
                    reason="Consumable item is not available in the current location.", failure_code="target_unavailable",
                ))
            if item.properties.get("consumable_type") != expected_kind:
                return ActionExecution(ActionResult(
                    action_id=proposal.action_id, accepted=False,
                    reason=f"Item is not a valid {expected_kind} consumable.", failure_code="wrong_consumable_type",
                ))
            quantity = item.properties.get("quantity", 0)
            if isinstance(quantity, bool) or not isinstance(quantity, (int, float)) or quantity < 1:
                return ActionExecution(ActionResult(
                    action_id=proposal.action_id, accepted=False,
                    reason="Consumable item has no remaining quantity.", failure_code="resource_depleted",
                ))
            effect_key = "hunger_relief" if expected_kind == "food" else "thirst_relief"
            relief = item.properties.get(effect_key, 0.25)
            if isinstance(relief, bool) or not isinstance(relief, (int, float)) or not 0 < relief <= 1:
                return ActionExecution(ActionResult(
                    action_id=proposal.action_id, accepted=False,
                    reason=f"{effect_key} must be a number greater than 0 and at most 1.", failure_code="invalid_effect_configuration",
                ))
            duration = item.properties.get("consumption_duration_seconds", 300)
            if isinstance(duration, bool) or not isinstance(duration, int) or duration < 1:
                return ActionExecution(ActionResult(
                    action_id=proposal.action_id, accepted=False,
                    reason="Consumption duration must be a positive integer number of seconds.", failure_code="invalid_duration",
                ))
            item.properties["quantity"] = quantity - 1
            completion_time = world.simulation_time + timedelta(seconds=duration)
            event = WorldEvent(
                world_id=world.world_id, event_type=EventType.ACTION_EXECUTED,
                actor_character_id=character.character_id,
                occurred_at=completion_time, location_id=character.body.location_id,
                payload={"action_id": proposal.action_id, "action_type": proposal.action_type,
                         "object_id": item.object_id, "object_name": item.name},
            )
            return ActionExecution(
                result=ActionResult(action_id=proposal.action_id, accepted=True,
                                    reason=f"Consumed {item.name}.",
                                    resulting_event_ids=[event.event_id], completed_at=completion_time),
                event=event, duration_seconds=duration,
                body_effects={effect_key: float(relief)},
            )

        if proposal.action_type == "participate":
            location = world.locations.get(character.body.location_id)
            activities = [] if location is None else location.properties.get("activities", [])
            if not isinstance(activities, list):
                return ActionExecution(ActionResult(
                    action_id=proposal.action_id, accepted=False,
                    reason="Location activities must be a list.",
                    failure_code="invalid_activity_configuration",
                ))
            activity_id = proposal.parameters.get("activity_id")
            matches = [
                item for item in activities
                if isinstance(item, dict) and item.get("activity_id") == activity_id
            ]
            if len(matches) != 1:
                return ActionExecution(ActionResult(
                    action_id=proposal.action_id, accepted=False,
                    reason="Activity is not available exactly once at the current location.",
                    failure_code="activity_unavailable",
                ))
            activity = matches[0]
            name = activity.get("name")
            category = activity.get("category")
            duration = activity.get("duration_seconds")
            energy_cost = activity.get("energy_cost", 0.0)
            if not isinstance(name, str) or not name.strip() or not isinstance(category, str) or not category.strip():
                return ActionExecution(ActionResult(
                    action_id=proposal.action_id, accepted=False,
                    reason="Activity name and category must be non-empty strings.",
                    failure_code="invalid_activity_configuration",
                ))
            if isinstance(duration, bool) or not isinstance(duration, int) or not 1 <= duration <= 24 * 3600:
                return ActionExecution(ActionResult(
                    action_id=proposal.action_id, accepted=False,
                    reason="Activity duration must be an integer from 1 second to 24 hours.",
                    failure_code="invalid_duration",
                ))
            if isinstance(energy_cost, bool) or not isinstance(energy_cost, (int, float)) or not 0 <= energy_cost <= 1:
                return ActionExecution(ActionResult(
                    action_id=proposal.action_id, accepted=False,
                    reason="Activity energy_cost must be between 0 and 1.",
                    failure_code="invalid_effect_configuration",
                ))
            completion_time = world.simulation_time + timedelta(seconds=duration)
            event = WorldEvent(
                world_id=world.world_id, event_type=EventType.ACTIVITY_COMPLETED,
                actor_character_id=character.character_id, occurred_at=completion_time,
                location_id=character.body.location_id,
                payload={
                    "action_id": proposal.action_id,
                    "activity_id": activity_id,
                    "activity_name": name,
                    "activity_category": category,
                    "duration_seconds": duration,
                },
            )
            return ActionExecution(
                result=ActionResult(
                    action_id=proposal.action_id, accepted=True,
                    reason=f"Completed activity: {name}.",
                    resulting_event_ids=[event.event_id], completed_at=completion_time,
                ),
                event=event, duration_seconds=duration,
                body_effects={"energy_cost": float(energy_cost)},
            )

        if proposal.action_type == "work":
            contract_id = proposal.parameters.get("contract_id")
            duration = proposal.parameters.get("duration_seconds")
            intensity = proposal.parameters.get("intensity", 0.5)
            shift_id = proposal.parameters.get("shift_id")
            production_order_id = proposal.parameters.get("production_order_id")
            if production_order_id is not None and (not isinstance(production_order_id, str) or not production_order_id.strip()):
                return ActionExecution(ActionResult(action_id=proposal.action_id, accepted=False, reason="Invalid production order ID.", failure_code="invalid_production_order"))
            if not isinstance(contract_id, str) or not contract_id.strip():
                return ActionExecution(ActionResult(action_id=proposal.action_id, accepted=False, reason="Work requires a contract_id.", failure_code="invalid_contract"))
            if isinstance(duration, bool) or not isinstance(duration, int) or not 1 <= duration <= 24 * 3600:
                return ActionExecution(ActionResult(action_id=proposal.action_id, accepted=False, reason="Work duration must be an integer from 1 second to 24 hours.", failure_code="invalid_duration"))
            if isinstance(intensity, bool) or not isinstance(intensity, (int, float)) or not 0 <= intensity <= 1:
                return ActionExecution(ActionResult(action_id=proposal.action_id, accepted=False, reason="Work intensity must be between 0 and 1.", failure_code="invalid_work_intensity"))
            if employment_engine is None:
                return ActionExecution(ActionResult(action_id=proposal.action_id, accepted=False, reason="Employment service is not connected to the simulation engine.", failure_code="labor_system_unavailable"))
            completion_time = world.simulation_time + timedelta(seconds=duration)
            try:
                employment_engine.validate_work(contract_id, character.character_id, duration, completion_time, shift_id)
            except (ValueError, TypeError) as exc:
                return ActionExecution(ActionResult(action_id=proposal.action_id, accepted=False, reason=str(exc), failure_code="work_not_permitted"))
            event = WorldEvent(
                world_id=world.world_id, event_type=EventType.ACTION_EXECUTED,
                actor_character_id=character.character_id, occurred_at=completion_time,
                location_id=character.body.location_id,
                payload={"action_id": proposal.action_id, "action_type": "work",
                         "contract_id": contract_id, "duration_seconds": duration,
                         "intensity": float(intensity)},
            )
            return ActionExecution(
                result=ActionResult(action_id=proposal.action_id, accepted=True,
                    reason="Work session completed.", resulting_event_ids=[event.event_id],
                    completed_at=completion_time),
                event=event, duration_seconds=duration,
                body_effects={"labor_intensity": float(intensity)},
                work_session={"contract_id": contract_id,
                    "worker_character_id": character.character_id,
                    "duration_seconds": duration, "occurred_at": completion_time,
                    "idempotency_key": f"simulation-work:{proposal.action_id}",
                    "shift_id": shift_id,
                    "production_order_id": production_order_id},
            )

        if proposal.action_type == "work_break":
            shift_id = proposal.parameters.get("shift_id")
            duration = proposal.parameters.get("duration_seconds")
            if not isinstance(shift_id, str) or not shift_id.strip():
                return ActionExecution(ActionResult(action_id=proposal.action_id, accepted=False, reason="A work break requires a shift_id.", failure_code="invalid_shift"))
            if isinstance(duration, bool) or not isinstance(duration, int) or not 1 <= duration <= 4 * 3600:
                return ActionExecution(ActionResult(action_id=proposal.action_id, accepted=False, reason="Break duration must be an integer from 1 second to 4 hours.", failure_code="invalid_duration"))
            if shift_engine is None:
                return ActionExecution(ActionResult(action_id=proposal.action_id, accepted=False, reason="Shift service is not connected to the simulation engine.", failure_code="shift_system_unavailable"))
            try:
                shift_engine.validate_break(shift_id, character.character_id, world.simulation_time, duration)
            except (ValueError, TypeError) as exc:
                return ActionExecution(ActionResult(action_id=proposal.action_id, accepted=False, reason=str(exc), failure_code="break_not_permitted"))
            completion_time = world.simulation_time + timedelta(seconds=duration)
            event = WorldEvent(
                world_id=world.world_id, event_type=EventType.ACTION_EXECUTED,
                actor_character_id=character.character_id, occurred_at=completion_time,
                location_id=character.body.location_id,
                payload={"action_id": proposal.action_id, "action_type": "work_break",
                         "shift_id": shift_id, "duration_seconds": duration},
            )
            return ActionExecution(
                result=ActionResult(action_id=proposal.action_id, accepted=True,
                    reason="Work break completed.", resulting_event_ids=[event.event_id],
                    completed_at=completion_time),
                event=event, duration_seconds=duration,
                work_break={"shift_id": shift_id,
                    "worker_character_id": character.character_id,
                    "duration_seconds": duration, "started_at": world.simulation_time},
            )

        if proposal.action_type == "sleep":
            duration = world.properties.get("sleep_duration_seconds", 8 * 3600)
            recovery = world.properties.get("sleep_energy_recovery", 0.8)
            if isinstance(duration, bool) or not isinstance(duration, int) or duration < 1:
                return ActionExecution(ActionResult(
                    action_id=proposal.action_id, accepted=False,
                    reason="Sleep duration must be a positive integer number of seconds.", failure_code="invalid_duration",
                ))
            if isinstance(recovery, bool) or not isinstance(recovery, (int, float)) or not 0 < recovery <= 1:
                return ActionExecution(ActionResult(
                    action_id=proposal.action_id, accepted=False,
                    reason="Sleep energy recovery must be greater than 0 and at most 1.", failure_code="invalid_effect_configuration",
                ))
            completion_time = world.simulation_time + timedelta(seconds=duration)
            event = WorldEvent(
                world_id=world.world_id, event_type=EventType.ACTION_EXECUTED,
                actor_character_id=character.character_id,
                occurred_at=completion_time, location_id=character.body.location_id,
                payload={"action_id": proposal.action_id, "action_type": "sleep",
                         "duration_seconds": duration},
            )
            return ActionExecution(
                result=ActionResult(action_id=proposal.action_id, accepted=True,
                                    reason="Sleep completed.", resulting_event_ids=[event.event_id],
                                    completed_at=completion_time),
                event=event, duration_seconds=duration,
                body_effects={"energy_recovery": float(recovery)},
            )

        if proposal.action_type == "exercise":
            if character.body.physical_condition is None:
                return ActionExecution(ActionResult(
                    action_id=proposal.action_id, accepted=False,
                    reason="Exercise requires an explicit physical-condition profile.",
                    failure_code="physical_condition_required",
                ))
            exercise_type = proposal.parameters.get("exercise_type")
            if exercise_type not in {"strength", "endurance"}:
                return ActionExecution(ActionResult(
                    action_id=proposal.action_id, accepted=False,
                    reason="exercise_type must be 'strength' or 'endurance'.",
                    failure_code="invalid_exercise_type",
                ))
            intensity = proposal.parameters.get("intensity", 0.5)
            if isinstance(intensity, bool) or not isinstance(intensity, (int, float)) or not 0 < intensity <= 1:
                return ActionExecution(ActionResult(
                    action_id=proposal.action_id, accepted=False,
                    reason="Exercise intensity must be greater than 0 and at most 1.",
                    failure_code="invalid_exercise_intensity",
                ))
            duration = proposal.parameters.get("duration_seconds")
            if isinstance(duration, bool) or not isinstance(duration, int) or not 1 <= duration <= 6 * 3600:
                return ActionExecution(ActionResult(
                    action_id=proposal.action_id, accepted=False,
                    reason="Exercise duration must be an integer from 1 second to 6 hours.",
                    failure_code="invalid_exercise_duration",
                ))
            completion_time = world.simulation_time + timedelta(seconds=duration)
            event = WorldEvent(
                world_id=world.world_id, event_type=EventType.ACTION_EXECUTED,
                actor_character_id=character.character_id,
                occurred_at=completion_time, location_id=character.body.location_id,
                payload={
                    "action_id": proposal.action_id,
                    "action_type": "exercise",
                    "exercise_type": exercise_type,
                    "intensity": float(intensity),
                    "duration_seconds": duration,
                },
            )
            return ActionExecution(
                result=ActionResult(
                    action_id=proposal.action_id, accepted=True,
                    reason=f"Completed {exercise_type} exercise.",
                    resulting_event_ids=[event.event_id], completed_at=completion_time,
                ),
                event=event, duration_seconds=duration,
            )

        if proposal.action_type != "move":
            return ActionExecution(ActionResult(
                action_id=proposal.action_id,
                accepted=False,
                reason=f"Unsupported action type: {proposal.action_type}", failure_code="unsupported_action",
            ))

        destination_id = proposal.parameters.get("destination_id")
        current_location = world.locations.get(character.body.location_id)
        if current_location is None:
            return ActionExecution(ActionResult(
                action_id=proposal.action_id,
                accepted=False,
                reason="Character's current location does not exist.", failure_code="invalid_current_location",
            ))
        if destination_id not in world.locations:
            return ActionExecution(ActionResult(
                action_id=proposal.action_id,
                accepted=False,
                reason="Destination does not exist.", failure_code="target_missing",
            ))

        allowed_exits = current_location.properties.get("exits", [])
        if not isinstance(allowed_exits, list) or destination_id not in allowed_exits:
            return ActionExecution(ActionResult(
                action_id=proposal.action_id,
                accepted=False,
                reason="Destination is not reachable from the current location.", failure_code="target_unreachable",
            ))

        travel_times = current_location.properties.get("travel_durations_seconds", {})
        if not isinstance(travel_times, dict):
            return ActionExecution(ActionResult(
                action_id=proposal.action_id,
                accepted=False,
                reason="Location travel_durations_seconds must be a mapping.", failure_code="invalid_world_configuration",
            ))
        duration_seconds = travel_times.get(destination_id, world.tick_duration_seconds)
        if isinstance(duration_seconds, bool) or not isinstance(duration_seconds, int) or duration_seconds < 1:
            return ActionExecution(ActionResult(
                action_id=proposal.action_id,
                accepted=False,
                reason="Travel duration must be a positive integer number of seconds.", failure_code="invalid_duration",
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
        employment_engine=None,
        shift_engine=None,
        timed_harvest_authority: TimedHarvestAuthority | None = None,
        v3_domain_time=None,
    ):
        self.store = store
        self.timed_harvest_authority = timed_harvest_authority
        # Explicit same-writer economic clock dependency for opted-in worlds.
        self.v3_domain_time = v3_domain_time
        self.perception = perception or PerceptionEngine()
        self.decision_policy = decision_policy or SimpleDecisionPolicy()
        self.executor = executor or ActionExecutor()
        self.employment_engine = employment_engine
        self.shift_engine = shift_engine
        self.needs_engine = NeedsEngine()
        self.biological_engine = BiologicalEngine(self.needs_engine)
        self.physical_development_engine = PhysicalDevelopmentEngine()
        self.physical_adaptation_engine = PhysicalAdaptationEngine()
        self.goal_engine = GoalEngine()
        self.knowledge_engine = KnowledgeEngine()
        self.belief_engine = BeliefEngine()

    def _execute_timed_harvest(
        self, world: WorldState, actor: CharacterState,
        proposal: ActionProposal, preconditions: TimedHarvestPreconditions,
    ) -> ActionExecution:
        # Population is validated before any harvest outcome, including malformed
        # requests and missing authorities. Keep ordinary 60-second refusals.
        if proposal.world_id != world.world_id or proposal.actor_character_id != actor.character_id:
            return self.executor.execute(world, actor, proposal)
        if self.timed_harvest_authority is None:
            return ActionExecution(ActionResult(
                action_id=proposal.action_id, accepted=False,
                reason="Timed extraction authority is not configured.",
                failure_code="harvest_authority_missing",
            ))
        try:
            request = TimedHarvestRequest.model_validate(proposal.parameters)
        except ValidationError:
            return ActionExecution(ActionResult(
                action_id=proposal.action_id, accepted=False,
                reason="Invalid typed harvest proposal.",
                failure_code="invalid_harvest_request",
            ))
        try:
            terms = TimedHarvestAuthorization.model_validate(
                self.timed_harvest_authority.authorize(world, actor, request, self.store)
            )
        except ValueError:
            return ActionExecution(ActionResult(
                action_id=proposal.action_id, accepted=False,
                reason="Harvest denied by trusted domain preflight.",
                failure_code="harvest_preflight_rejected",
            ))
        completed_at = world.simulation_time + timedelta(seconds=terms.duration_seconds)
        event = WorldEvent(
            world_id=world.world_id, event_type=EventType.ACTION_EXECUTED,
            actor_character_id=actor.character_id, occurred_at=completed_at,
            location_id=actor.body.location_id, correlation_id=proposal.action_id,
            payload={
                "action_id": proposal.action_id, "action_type": "harvest_renewable",
                "source_id": request.source_id, "organization_id": request.organization_id,
                "facility_id": request.facility_id, "local_day": request.local_day,
                "quantity": request.quantity, "duration_seconds": terms.duration_seconds,
                **({"labor_intensity": terms.labor_intensity}
                   if terms.labor_intensity is not None else {}),
            },
        )
        return ActionExecution(
            result=ActionResult(
                action_id=proposal.action_id, accepted=True,
                reason="Validated renewable resource extraction completed.",
                resulting_event_ids=[event.event_id], completed_at=completed_at,
            ),
            event=event, duration_seconds=terms.duration_seconds,
            body_effects=(
                {"labor_intensity": terms.labor_intensity}
                if terms.labor_intensity is not None else None
            ),
            timed_harvest=TimedHarvestCommit(
                action_id=proposal.action_id, world_id=world.world_id,
                actor_id=actor.character_id, request=request,
                authorization=terms, authority=self.timed_harvest_authority,
                expected_world_json=preconditions.expected_world_json,
                expected_characters=preconditions.expected_characters,
            ),
        )

    def step(
        self,
        world: WorldState,
        character: CharacterState,
        proposal: ActionProposal | None = None,
        world_characters: list[CharacterState] | None = None,
        scheduler_next_character_id: str | None = None,
    ) -> SimulationStep:
        # Work on private copies. The caller's live objects are updated only
        # after SQLite commits the complete step successfully.
        working_world = world.model_copy(deep=True)
        working_character = character.model_copy(deep=True)

        goal_events = self.goal_engine.reconcile(
            working_character, working_world.world_id, working_world.simulation_time
        )
        observation = self.perception.observe(working_world, working_character)
        observation.observed_at = working_world.simulation_time
        self.knowledge_engine.learn_from(working_character, observation)
        prior_memories = self.store.list_memories(working_character.character_id)
        selected_proposal = proposal or self.decision_policy.decide(
            working_world, working_character, observation, memories=prior_memories
        )

        # A replayed action ID returns its original result without applying it
        # again or writing duplicate events and memories.
        previous_result = self.store.get_action_result(selected_proposal.action_id)
        if previous_result is not None:
            recorded_economic = self.store.get_v3_economic_action_identity(
                selected_proposal.action_id
            )
            if (recorded_economic is not None
                    or world.properties.get("v3_transactional_domain_time_v1") is not None):
                if recorded_economic != _v3_action_request_fingerprint(selected_proposal):
                    raise ValueError(
                        "Replayed v3 economic action changed world, actor, type or parameters."
                    )
            recorded_harvest = self.store.get_timed_harvest_attempt_identity(
                selected_proposal.action_id
            )
            if recorded_harvest is not None or selected_proposal.action_type == "harvest_renewable":
                if (selected_proposal.world_id != world.world_id
                        or selected_proposal.actor_character_id != character.character_id
                        or recorded_harvest != attempt_identity(selected_proposal)):
                    raise ValueError("Replayed harvest action changed actor, world, type or parameters.")
                if previous_result.accepted:
                    request = TimedHarvestRequest.model_validate(selected_proposal.parameters)
                    self.store.assert_timed_harvest_replay(
                        selected_proposal.action_id,
                        proposal_identity(selected_proposal.world_id,
                                          selected_proposal.actor_character_id, request),
                    )
            return SimulationStep(
                observation=observation,
                proposal=selected_proposal,
                result=previous_result,
                events=[],
                memories=[],
            )

        # Every opted-in v3 action, not just harvest, must carry complete
        # pre-step population/world snapshots for one authoritative CAS.
        # Outside this opt-in fixture keep historical action semantics.
        v3_preconditions = None
        if world.properties.get("research_v3_core_idle_v1") is True:
            if world_characters is None:
                raise ValueError("V3 time-bearing actions require the full world population.")
            expected_ids = {f"resident-{i:03d}" for i in range(12)}
            population = {p.character_id: p for p in world_characters}
            if (len(world_characters) != 12 or set(population) != expected_ids
                    or character.character_id not in population
                    or character.world_id != world.world_id
                    or any(p.world_id != world.world_id for p in world_characters)
                    or population[character.character_id].model_dump_json()
                       != character.model_dump_json()):
                raise ValueError("V3 action population does not match the full world.")
            v3_preconditions = TimedHarvestPreconditions(
                expected_world_json=world.model_dump_json(),
                expected_characters={
                    cid: p.model_dump_json() for cid, p in population.items()
                },
            )
        harvest_preconditions = None
        if selected_proposal.action_type == "harvest_renewable":
            # All NEW attempts, including malformed/missing-authority denials,
            # must age the complete authoritative world population together.
            # Exact action-ID replays return above without a fresh population.
            if world_characters is None:
                raise ValueError("Timed harvesting requires the complete persisted world population.")
            population = {person.character_id: person for person in world_characters}
            if (len(population) != len(world_characters)
                    or character.character_id not in population
                    or character.world_id != world.world_id
                    or any(person.world_id != world.world_id for person in world_characters)):
                raise ValueError("Timed harvest population does not match actor and world.")
            if population[character.character_id].model_dump_json() != character.model_dump_json():
                raise ValueError("Timed harvest actor differs from supplied population snapshot.")
            harvest_preconditions = TimedHarvestPreconditions(
                expected_world_json=world.model_dump_json(),
                expected_characters={
                    cid: person.model_dump_json() for cid, person in population.items()
                },
            )

        events: list[WorldEvent] = list(goal_events)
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

        ownership_descriptions = [
            (f"{object_id} belongs to {owner_id}" if owner_id is not None
             else f"{object_id} is unowned")
            for object_id, owner_id in observation.visible_object_owners.items()
        ]
        observed_memory = MemoryEntry(
            character_id=working_character.character_id,
            source=MemorySource.OBSERVED,
            content=(
                f"I am at {observation.location_name}. "
                f"{observation.location_description} "
                f"Visible: {', '.join(observation.visible_object_descriptions) or 'nothing notable'}. "
                f"Ownership: {', '.join(ownership_descriptions) or 'no ownership information'}."
            ),
            event_id=observation_event.event_id,
            occurred_at=working_world.simulation_time,
            recorded_at=working_world.simulation_time,
            tags=[f"world:{working_world.world_id}", f"observed-location:{observation.location_id}"],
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
        events.extend(self.belief_engine.record_observation(
            working_character, observation, observed_memory
        ))

        events.append(WorldEvent(
            world_id=working_world.world_id,
            event_type=EventType.ACTION_PROPOSED,
            actor_character_id=working_character.character_id,
            occurred_at=working_world.simulation_time,
            location_id=working_character.body.location_id,
            payload=(
                {"action_id": selected_proposal.action_id,
                 "action_type": selected_proposal.action_type}
                if selected_proposal.action_type == "harvest_renewable"
                else selected_proposal.model_dump(mode="json")
            ),
        ))

        if selected_proposal.action_type == "harvest_renewable":
            execution = self._execute_timed_harvest(
                working_world, working_character, selected_proposal, harvest_preconditions,
            )
        else:
            execution = self.executor.execute(
                working_world, working_character, selected_proposal,
                world_characters=world_characters or [character],
                employment_engine=self.employment_engine,
                shift_engine=self.shift_engine,
                inventory_store=self.store,
            )
        result = execution.result
        duration_seconds = execution.duration_seconds or working_world.tick_duration_seconds
        completion_time = working_world.simulation_time + timedelta(seconds=duration_seconds)
        result.completed_at = completion_time

        if result.accepted and execution.event is not None:
            events.append(execution.event)
            if execution.event.payload.get("action_type") == "move":
                experienced_content = (
                    f"I moved from {execution.event.payload['from_location_id']} "
                    f"to {execution.event.payload['to_location_id']}."
                )
            else:
                experienced_content = execution.result.reason
            experienced_memory = MemoryEntry(
                character_id=working_character.character_id,
                source=MemorySource.EXPERIENCED,
                content=experienced_content,
                event_id=execution.event.event_id,
                occurred_at=completion_time,
                recorded_at=completion_time,
                tags=(
                    [f"consumed:{execution.event.payload['object_id']}",
                     f"action:{execution.event.payload['action_type']}",
                     f"location:{execution.event.location_id}"]
                    if execution.event.payload.get("action_type") in {"eat", "drink"}
                    else (
                        [f"action:exercise",
                         f"exercise:{execution.event.payload['exercise_type']}",
                         f"location:{execution.event.location_id}"]
                        if execution.event.payload.get("action_type") == "exercise"
                        else (
                            [f"action:work",
                             f"contract:{execution.event.payload['contract_id']}",
                             *([f"shift:{execution.event.payload['shift_id']}"] if execution.event.payload.get("shift_id") else []),
                             f"location:{execution.event.location_id}"]
                            if execution.event.payload.get("action_type") == "work"
                            else (
                                [f"action:work_break",
                                 f"shift:{execution.event.payload['shift_id']}",
                                 f"location:{execution.event.location_id}"]
                                if execution.event.payload.get("action_type") == "work_break"
                                else []
                            )
                        )
                    )
                ),
            )
            working_character.memory_ids.append(experienced_memory.memory_id)
            memories.append(experienced_memory)
        elif not result.accepted:
            if (
                selected_proposal.action_type == "move"
                and result.failure_code == "target_unreachable"
            ):
                destination_id = selected_proposal.parameters.get("destination_id")
                if isinstance(destination_id, str) and destination_id:
                    self.knowledge_engine.record_unreachable_exit(
                        working_character,
                        working_character.body.location_id,
                        destination_id,
                    )

            rejection_event = WorldEvent(
                world_id=working_world.world_id,
                event_type=EventType.ACTION_REJECTED,
                actor_character_id=working_character.character_id,
                occurred_at=working_world.simulation_time,
                location_id=working_character.body.location_id,
                payload={
                    "action_id": selected_proposal.action_id,
                    "action_type": selected_proposal.action_type,
                    "parameters": (
                        {} if selected_proposal.action_type == "harvest_renewable"
                        else selected_proposal.parameters
                    ),
                    "reason": result.reason,
                    "failure_code": result.failure_code,
                },
            )
            events.append(rejection_event)

            # A rejected attempt is still personal experience. Store its
            # context and reason without treating the failure as a permanent
            # fact about the target or the world.
            outcome_tags = [
                f"action:{selected_proposal.action_type}",
                "outcome:rejected",
                "failure:" + (result.failure_code or "unspecified"),
                f"location:{working_character.body.location_id}",
            ]
            for key in ("object_id", "destination_id"):
                target_id = selected_proposal.parameters.get(key)
                if isinstance(target_id, str) and target_id:
                    outcome_tags.append(f"target:{key}:{target_id}")

            if (
                selected_proposal.action_type in {"eat", "drink"}
                and result.failure_code in {"invalid_effect_configuration", "invalid_duration"}
            ):
                failed_item = working_world.objects.get(
                    selected_proposal.parameters.get("object_id")
                )
                if failed_item is not None:
                    outcome_tags.append(
                        consumable_failure_context_tag(failed_item, selected_proposal.action_type)
                    )

            failed_memory = MemoryEntry(
                character_id=working_character.character_id,
                source=MemorySource.EXPERIENCED,
                content=(
                    f"I attempted renewable extraction, but it was rejected: {result.reason}"
                    if selected_proposal.action_type == "harvest_renewable"
                    else (
                        f"I attempted action '{selected_proposal.action_type}' "
                        f"with parameters {selected_proposal.parameters}, but it "
                        f"was rejected: {result.reason}"
                    )
                ),
                event_id=rejection_event.event_id,
                occurred_at=working_world.simulation_time,
                recorded_at=working_world.simulation_time,
                tags=outcome_tags,
            )
            working_character.memory_ids.append(failed_memory.memory_id)
            memories.append(failed_memory)

        # Advance bodily needs over the action duration on the private copy.
        actor_age_before = working_character.body.age_days
        stage_change = self.biological_engine.advance(
            working_character.body, duration_seconds,
            working_world.properties.get("life_stage_thresholds_days"),
        )
        if stage_change is not None:
            previous_stage, new_stage = stage_change
            events.append(WorldEvent(
                world_id=working_world.world_id,
                event_type=EventType.LIFE_STAGE_CHANGED,
                actor_character_id=working_character.character_id,
                occurred_at=completion_time,
                location_id=working_character.body.location_id,
                payload={
                    "previous_stage": previous_stage,
                    "new_stage": new_stage,
                    "age_days": working_character.body.age_days,
                    "elapsed_seconds": duration_seconds,
                },
                correlation_id=selected_proposal.action_id,
            ))
        adaptation_update = self.physical_adaptation_engine.advance(
            working_character.body, duration_seconds
        )
        if adaptation_update is not None:
            events.append(WorldEvent(
                world_id=working_world.world_id,
                event_type=EventType.PHYSICAL_ADAPTATION_UPDATED,
                actor_character_id=working_character.character_id,
                occurred_at=completion_time,
                location_id=working_character.body.location_id,
                payload=adaptation_update,
                correlation_id=selected_proposal.action_id,
            ))

        effects = execution.body_effects or {}
        if "hunger_relief" in effects:
            working_character.body.hunger = max(0.0, working_character.body.hunger - effects["hunger_relief"])
        if "thirst_relief" in effects:
            working_character.body.thirst = max(0.0, working_character.body.thirst - effects["thirst_relief"])
        if "energy_recovery" in effects:
            working_character.body.energy = min(1.0, working_character.body.energy + effects["energy_recovery"])
        if "energy_cost" in effects:
            working_character.body.energy = max(0.0, working_character.body.energy - effects["energy_cost"])

        if (
            result.accepted
            and execution.event is not None
            and execution.event.payload.get("action_type") == "exercise"
        ):
            exercise_payload = execution.event.payload
            energy_cost = self.physical_adaptation_engine.record_exercise(
                working_character.body,
                exercise_payload["exercise_type"],
                exercise_payload["intensity"],
                exercise_payload["duration_seconds"],
            )
            working_character.body.energy = max(0.0, working_character.body.energy - energy_cost)

        if result.accepted and "labor_intensity" in effects:
            labor_energy_cost, labor_fatigue = self.physical_adaptation_engine.record_labor(
                working_character.body, effects["labor_intensity"], duration_seconds
            )
            working_character.body.energy = max(
                0.0, working_character.body.energy - labor_energy_cost
            )
            if labor_fatigue is not None:
                events.append(WorldEvent(
                    world_id=working_world.world_id,
                    event_type=EventType.PHYSICAL_ADAPTATION_UPDATED,
                    actor_character_id=working_character.character_id,
                    occurred_at=completion_time,
                    location_id=working_character.body.location_id,
                    payload={"occupational_fatigue": labor_fatigue},
                    correlation_id=selected_proposal.action_id,
                ))

        physical_update = self.physical_development_engine.advance(
            working_character.body, actor_age_before
        )
        if physical_update is not None:
            events.append(WorldEvent(
                world_id=working_world.world_id,
                event_type=EventType.PHYSICAL_DEVELOPMENT_UPDATED,
                actor_character_id=working_character.character_id,
                occurred_at=completion_time,
                location_id=working_character.body.location_id,
                payload=physical_update,
                correlation_id=selected_proposal.action_id,
            ))

        # Observations/events/memories above belong to the step's start time.
        working_world.simulation_time = completion_time
        working_world.simulation_tick += 1

        # One transaction covers snapshots, event history, memories and the
        # action ledger. If any write fails, none of them becomes durable.
        # Advance every other inhabitant over the same elapsed world time.
        # Their snapshots are committed atomically with the acting character.
        other_working: dict[str, CharacterState] = {}
        if world_characters is not None:
            participant_ids = [item.character_id for item in world_characters]
            if len(participant_ids) != len(set(participant_ids)):
                raise ValueError("World character IDs must be unique.")
            if any(item.world_id != working_world.world_id for item in world_characters):
                raise ValueError("All world characters must belong to the stepped world.")
            if character.character_id not in participant_ids:
                raise ValueError("Acting character must be included in world_characters.")
            for participant in world_characters:
                if participant.character_id == character.character_id:
                    continue
                copy = participant.model_copy(deep=True)
                other_age_before = copy.body.age_days
                other_stage_change = self.biological_engine.advance(
                    copy.body, duration_seconds,
                    working_world.properties.get("life_stage_thresholds_days"),
                )
                if other_stage_change is not None:
                    previous_stage, new_stage = other_stage_change
                    events.append(WorldEvent(
                        world_id=working_world.world_id,
                        event_type=EventType.LIFE_STAGE_CHANGED,
                        actor_character_id=copy.character_id,
                        occurred_at=completion_time,
                        location_id=copy.body.location_id,
                        payload={
                            "previous_stage": previous_stage,
                            "new_stage": new_stage,
                            "age_days": copy.body.age_days,
                            "elapsed_seconds": duration_seconds,
                        },
                        correlation_id=selected_proposal.action_id,
                    ))
                other_adaptation_update = self.physical_adaptation_engine.advance(
                    copy.body, duration_seconds
                )
                if other_adaptation_update is not None:
                    events.append(WorldEvent(
                        world_id=working_world.world_id,
                        event_type=EventType.PHYSICAL_ADAPTATION_UPDATED,
                        actor_character_id=copy.character_id,
                        occurred_at=completion_time,
                        location_id=copy.body.location_id,
                        payload=other_adaptation_update,
                        correlation_id=selected_proposal.action_id,
                    ))
                other_physical_update = self.physical_development_engine.advance(
                    copy.body, other_age_before
                )
                if other_physical_update is not None:
                    events.append(WorldEvent(
                        world_id=working_world.world_id,
                        event_type=EventType.PHYSICAL_DEVELOPMENT_UPDATED,
                        actor_character_id=copy.character_id,
                        occurred_at=completion_time,
                        location_id=copy.body.location_id,
                        payload=other_physical_update,
                        correlation_id=selected_proposal.action_id,
                    ))
                other_working[participant.character_id] = copy

        # Preserve the pre-v1 commit_step calling shape for every legacy action
        # and for custom test stores that implement the historical signature.
        harvest_commit_kwargs = {}
        if v3_preconditions is not None:
            harvest_commit_kwargs["v3_preconditions"] = v3_preconditions
            harvest_commit_kwargs["v3_domain_time"] = self.v3_domain_time
            if working_world.properties.get("v3_transactional_domain_time_v1") is not None:
                harvest_commit_kwargs["v3_action_identity"] = (
                    _v3_action_request_fingerprint(selected_proposal)
                )
        if selected_proposal.action_type == "harvest_renewable":
            harvest_commit_kwargs["harvest_request_identity"] = attempt_identity(
                selected_proposal
            )
            harvest_commit_kwargs["harvest_preconditions"] = harvest_preconditions
        if execution.timed_harvest is not None and result.accepted:
            harvest_commit_kwargs["timed_harvest"] = execution.timed_harvest
        committed_material_event = self.store.commit_step(
            world=working_world,
            character=working_character,
            events=events,
            memories=memories,
            action_result=result,
            additional_characters=list(other_working.values()),
            scheduler_next_character_id=scheduler_next_character_id,
            work_session=execution.work_session if result.accepted else None,
            work_break=execution.work_break if result.accepted else None,
            owned_food=execution.owned_food if result.accepted else None,
            **harvest_commit_kwargs,
        )
        if committed_material_event is not None:
            # Core's public step history includes the domain material event,
            # but only when the shared SQLite settlement has committed.
            events.append(committed_material_event)

        # Publish the committed state to the caller's objects only after commit.
        world.simulation_time = working_world.simulation_time
        world.simulation_tick = working_world.simulation_tick
        world.objects = working_world.objects
        character.body = working_character.body
        character.memory_ids = working_character.memory_ids
        character.goals = working_character.goals
        character.beliefs = working_character.beliefs
        character.known_location_ids = working_character.known_location_ids
        character.known_exits = working_character.known_exits
        for participant in (world_characters or []):
            updated = other_working.get(participant.character_id)
            if updated is not None:
                participant.body = updated.body

        return SimulationStep(
            observation=observation,
            proposal=selected_proposal,
            result=result,
            events=events,
            memories=memories,
        )

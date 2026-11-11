"""Deterministic goal maintenance from persistent physiological state."""
from datetime import datetime

from app.domain.models import CharacterState, EventType, Goal, GoalStatus, WorldEvent


class GoalEngine:
    """Creates, reprioritizes, and completes simple self-generated need goals."""

    NEED_RULES = {
        "thirst": (0.6, 0.3, "Find water", "Thirst has become significant."),
        "hunger": (0.6, 0.3, "Find food", "Hunger has become significant."),
        "rest": (0.8, 0.5, "Get some rest", "Energy has become critically low."),
    }

    def reconcile(self, character: CharacterState, world_id: str, at: datetime) -> list[WorldEvent]:
        events: list[WorldEvent] = []
        values = {
            "thirst": character.body.thirst,
            "hunger": character.body.hunger,
            "rest": 1.0 - character.body.energy,
        }

        for need, (activation, resolution, description, reason) in self.NEED_RULES.items():
            active = next(
                (goal for goal in character.goals
                 if goal.category == "physiological_need"
                 and goal.target_conditions.get("need") == need
                 and goal.status == GoalStatus.ACTIVE),
                None,
            )
            level = values[need]

            if active is not None and level <= resolution:
                active.status = GoalStatus.COMPLETED
                active.updated_at = at
                events.append(WorldEvent(
                    world_id=world_id, event_type=EventType.GOAL_COMPLETED,
                    actor_character_id=character.character_id, occurred_at=at,
                    location_id=character.body.location_id,
                    payload={"goal_id": active.goal_id, "need": need},
                ))
                continue

            if active is None and level >= activation:
                active = Goal(
                    description=description,
                    category="physiological_need",
                    source="self_generated",
                    reason=reason,
                    priority=min(1.0, level),
                    created_at=at,
                    updated_at=at,
                    target_conditions={"need": need},
                )
                character.goals.append(active)
                events.append(WorldEvent(
                    world_id=world_id, event_type=EventType.GOAL_CREATED,
                    actor_character_id=character.character_id, occurred_at=at,
                    location_id=character.body.location_id,
                    payload={"goal_id": active.goal_id, "need": need,
                             "description": active.description, "reason": reason},
                ))
            elif active is not None:
                new_priority = min(1.0, level)
                if abs(active.priority - new_priority) >= 0.05:
                    active.priority = new_priority
                    active.updated_at = at
                    events.append(WorldEvent(
                        world_id=world_id, event_type=EventType.GOAL_UPDATED,
                        actor_character_id=character.character_id, occurred_at=at,
                        location_id=character.body.location_id,
                        payload={"goal_id": active.goal_id, "need": need,
                                 "priority": new_priority},
                    ))
        return events

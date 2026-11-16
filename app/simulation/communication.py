"""Direct, location-bounded communication between simulated inhabitants."""
from dataclasses import dataclass

from app.domain.models import (
    CharacterState,
    ConversationSession,
    MemoryEntry,
    MemorySource,
    SocialMessage,
    WorldEvent,
    EventType,
    Relationship,
    utc_now,
)
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.social_reactions import SocialReactionEngine
from app.simulation.social import SocialClaim, SocialInformationEngine
from app.simulation.social_conflicts import SocialConflictEngine
from app.simulation.conflict_dynamics import ConflictDynamicsEngine
from app.domain.models import ConflictPerspective


class CommunicationError(ValueError):
    """Raised when a direct message cannot be delivered."""


@dataclass(frozen=True)
class MessageDelivery:
    message: SocialMessage
    recipient_memory: MemoryEntry


class CommunicationEngine:
    """Delivers direct messages without granting global knowledge or telepathy."""

    def __init__(
        self,
        store: SQLiteStore,
        reaction_engine: SocialReactionEngine | None = None,
        conflict_engine: SocialConflictEngine | None = None,
        conflict_dynamics_engine: ConflictDynamicsEngine | None = None,
    ):
        self.store = store
        self.reaction_engine = reaction_engine
        self.conflict_engine = conflict_engine
        self.conflict_dynamics_engine = conflict_dynamics_engine

    def send(
        self,
        sender: CharacterState,
        recipient: CharacterState,
        content: str,
        *,
        message_id: str | None = None,
        conversation_id: str | None = None,
        turn_number: int | None = None,
        conversation: ConversationSession | None = None,
        occurred_at=None,
        source_motivation_id: str | None = None,
        claim: SocialClaim | None = None,
    ) -> MessageDelivery:
        if sender.world_id != recipient.world_id:
            raise CommunicationError("Characters belong to different worlds.")
        if sender.character_id == recipient.character_id:
            raise CommunicationError("A character cannot send a direct message to itself.")
        if sender.body.location_id != recipient.body.location_id:
            raise CommunicationError("Characters must be in the same location to communicate.")
        if not content.strip():
            raise CommunicationError("Message content must not be empty.")

        now = occurred_at or utc_now()
        message = SocialMessage(
            message_id=message_id or __import__("uuid").uuid4().hex,
            world_id=sender.world_id,
            sender_character_id=sender.character_id,
            recipient_character_id=recipient.character_id,
            location_id=sender.body.location_id,
            content=content,
            sent_at=now,
            delivered_at=now,
            conversation_id=conversation_id,
            turn_number=turn_number,
        )
        memory = MemoryEntry(
            character_id=recipient.character_id,
            source=MemorySource.REPORTED,
            source_character_id=sender.character_id,
            content=f"{sender.name} said: {content}",
            occurred_at=now,
            recorded_at=now,
            tags=["social:message", f"message:{message.message_id}"],
        )
        if claim is not None:
            memory = SocialInformationEngine().receive(
                recipient, sender.character_id, claim, testimony_id=message.message_id,
                occurred_at=now,
            )
            memory.recorded_at = now
            memory.tags.extend(["social:message", f"message:{message.message_id}", f"world:{message.world_id}"])
        sender_working = sender.model_copy(deep=True)
        recipient_working = recipient.model_copy(deep=True)
        sender_relationship = sender_working.relationships.get(recipient.character_id)
        if sender_relationship is None:
            sender_relationship = Relationship(target_character_id=recipient.character_id)
            sender_working.relationships[recipient.character_id] = sender_relationship
        recipient_relationship = recipient_working.relationships.get(sender.character_id)
        if recipient_relationship is None:
            recipient_relationship = Relationship(target_character_id=sender.character_id)
            recipient_working.relationships[sender.character_id] = recipient_relationship

        for relationship, counter in (
            (sender_relationship, "initiated_interaction_count"),
            (recipient_relationship, "received_interaction_count"),
        ):
            if relationship.first_interaction_at is None:
                relationship.first_interaction_at = now
            relationship.last_interaction_at = now
            setattr(relationship, counter, getattr(relationship, counter) + 1)

        recipient_working.memory_ids.append(memory.memory_id)
        event = WorldEvent(
            world_id=message.world_id,
            event_type=EventType.SOCIAL_INTERACTION_RECORDED,
            occurred_at=now,
            actor_character_id=sender.character_id,
            location_id=message.location_id,
            correlation_id=message.message_id,
            payload={
                "interaction_kind": "direct_message",
                "sender_character_id": sender.character_id,
                "recipient_character_id": recipient.character_id,
                "message_id": message.message_id,
                "conversation_id": conversation_id,
                "turn_number": turn_number,
                "source_motivation_id": source_motivation_id,
            },
        )
        if claim is not None:
            memory.event_id = event.event_id
        additional_memories = []
        additional_events = []
        if self.reaction_engine is not None:
            for subject, target, subject_memory in (
                (sender_working, recipient_working, None),
                (recipient_working, sender_working, memory),
            ):
                reaction = self.reaction_engine.assess_interaction(
                    subject,
                    target,
                    event_id=event.event_id,
                    interaction_id=message.message_id,
                    interaction_kind="direct_message",
                    interaction_content=content,
                    memories=self.store.list_memories(subject.character_id)
                    + ([subject_memory] if subject_memory is not None else []),
                )
                relationship_event = WorldEvent(
                    world_id=message.world_id,
                    event_type=EventType.RELATIONSHIP_UPDATED,
                    occurred_at=now,
                    actor_character_id=subject.character_id,
                    location_id=message.location_id,
                    correlation_id=message.message_id,
                    payload={
                        "target_character_id": target.character_id,
                        "interaction_kind": "direct_message",
                        "message_id": message.message_id,
                        "familiarity_delta": reaction.familiarity_delta,
                        "trust_delta": reaction.trust_delta,
                        "affection_delta": reaction.affection_delta,
                        "respect_delta": reaction.respect_delta,
                    },
                )
                self.reaction_engine.apply(
                    subject,
                    target.character_id,
                    reaction,
                    event_id=relationship_event.event_id,
                    occurred_at=now,
                )
                reaction_memory = MemoryEntry(
                    character_id=subject.character_id,
                    source=MemorySource.EXPERIENCED,
                    content=(
                        reaction.note
                        or f"My view of {target.name} was affected by our interaction."
                    ),
                    event_id=relationship_event.event_id,
                    occurred_at=now,
                    recorded_at=now,
                    tags=[
                        "social", "relationship_update", "direct_message",
                        f"target:{target.character_id}", f"message:{message.message_id}",
                    ],
                )
                subject.memory_ids.append(reaction_memory.memory_id)
                additional_memories.append(reaction_memory)
                additional_events.append(relationship_event)

        conflicts = []
        active_conflicts = self.store.list_social_conflicts(message.world_id, status="active")
        pair_ids = {sender.character_id, recipient.character_id}
        pair_has_active_conflict = any(set(item.participant_ids) == pair_ids for item in active_conflicts)
        if self.conflict_engine is not None and not pair_has_active_conflict:
            participants = (
                (sender_working, recipient_working, None),
                (recipient_working, sender_working, memory),
            )
            perspectives = {}
            for subject, target, subject_memory in participants:
                assessment = self.conflict_engine.assess_participant(
                    subject, target,
                    event_id=event.event_id,
                    interaction_id=message.message_id,
                    interaction_kind="direct_message",
                    interaction_content=content,
                    memories=self.store.list_memories(subject.character_id)
                    + ([subject_memory] if subject_memory is not None else []),
                )
                perspectives[subject.character_id] = ConflictPerspective(
                    participant_character_id=subject.character_id,
                    perceives_conflict=assessment.perceives_conflict,
                    perceived_severity=assessment.perceived_severity,
                    tension=assessment.perceived_severity if assessment.perceives_conflict else 0.0,
                    stance=assessment.stance,
                    private_note=assessment.private_note,
                )
            if any(item.perceives_conflict for item in perspectives.values()):
                conflict_event = WorldEvent(
                    world_id=message.world_id,
                    event_type=EventType.SOCIAL_CONFLICT_IDENTIFIED,
                    occurred_at=now,
                    actor_character_id=sender.character_id,
                    location_id=message.location_id,
                    correlation_id=message.message_id,
                    payload={
                        "interaction_kind": "direct_message",
                        "message_id": message.message_id,
                        "participant_ids": [sender.character_id, recipient.character_id],
                        "perceiving_participant_ids": [
                            key for key, value in perspectives.items() if value.perceives_conflict
                        ],
                    },
                )
                conflict = self.conflict_engine.create_episode(
                    world_id=message.world_id,
                    participant_ids=[sender.character_id, recipient.character_id],
                    trigger_event_id=conflict_event.event_id,
                    interaction_id=message.message_id,
                    interaction_kind="direct_message",
                    topic=content[:300],
                    perspectives=perspectives,
                    occurred_at=now,
                )
                conflicts.append(conflict)
                additional_events.append(conflict_event)
                for subject, target, _ in participants:
                    perspective = perspectives[subject.character_id]
                    if not perspective.perceives_conflict:
                        continue
                    conflict_memory = MemoryEntry(
                        character_id=subject.character_id,
                        source=MemorySource.EXPERIENCED,
                        content=(
                            perspective.private_note
                            or f"I perceived a conflict with {target.name} during our interaction."
                        ),
                        event_id=conflict_event.event_id,
                        occurred_at=now,
                        recorded_at=now,
                        tags=[
                            "social", "conflict", "conflict_identified",
                            f"target:{target.character_id}", f"message:{message.message_id}",
                        ],
                    )
                    subject.memory_ids.append(conflict_memory.memory_id)
                    additional_memories.append(conflict_memory)
        if self.conflict_dynamics_engine is not None:
            for existing in active_conflicts:
                if set(existing.participant_ids) != pair_ids:
                    continue
                updated_conflict = existing.model_copy(deep=True)
                changed_perspectives = []
                for subject, target, subject_memory in (
                    (sender_working, recipient_working, None),
                    (recipient_working, sender_working, memory),
                ):
                    previous = updated_conflict.perspectives[subject.character_id]
                    updated, decision = self.conflict_dynamics_engine.update_participant(
                        updated_conflict, subject, target, previous,
                        event_id=event.event_id,
                        interaction_id=message.message_id,
                        interaction_kind="direct_message",
                        interaction_content=content,
                        memories=self.store.list_memories(subject.character_id)
                        + ([subject_memory] if subject_memory is not None else []),
                    )
                    if updated != previous:
                        updated_conflict.perspectives[subject.character_id] = updated
                        changed_perspectives.append((subject, target, previous, updated, decision))
                if not changed_perspectives:
                    continue
                updated_conflict = self.conflict_dynamics_engine.refresh_status(updated_conflict, now)
                was_active = existing.status.value == "active"
                event_type = (
                    EventType.SOCIAL_CONFLICT_RESOLVED
                    if was_active and updated_conflict.status.value != "active"
                    else EventType.SOCIAL_CONFLICT_UPDATED
                )
                dynamics_event = WorldEvent(
                    world_id=message.world_id,
                    event_type=event_type,
                    occurred_at=now,
                    actor_character_id=sender.character_id,
                    location_id=message.location_id,
                    correlation_id=message.message_id,
                    payload={
                        "conflict_id": existing.conflict_id,
                        "interaction_id": message.message_id,
                        "changed_participant_ids": [item[0].character_id for item in changed_perspectives],
                        "status": updated_conflict.status.value,
                        "tensions": {subject.character_id: updated.tension for subject, _, _, updated, _ in changed_perspectives},
                    },
                )
                additional_events.append(dynamics_event)
                for subject, target, previous, updated, decision in changed_perspectives:
                    note = decision.private_note or updated.private_note
                    if not note and updated.tension != previous.tension:
                        note = f"My unresolved conflict with {target.name} changed in intensity."
                    if note:
                        dynamics_memory = MemoryEntry(
                            character_id=subject.character_id,
                            source=MemorySource.EXPERIENCED,
                            content=note,
                            event_id=dynamics_event.event_id,
                            occurred_at=now,
                            recorded_at=now,
                            tags=["social", "conflict", "conflict_dynamics", f"conflict:{existing.conflict_id}", f"target:{target.character_id}", f"message:{message.message_id}"],
                        )
                        subject.memory_ids.append(dynamics_memory.memory_id)
                        additional_memories.append(dynamics_memory)
                conflicts.append(updated_conflict)
        self.store.commit_message(
            message, sender_working, recipient_working, memory, event, conversation,
            additional_memories=additional_memories,
            additional_events=additional_events,
            conflicts=conflicts,
        )
        sender.relationships = sender_working.relationships
        recipient.relationships = recipient_working.relationships
        sender.memory_ids = sender_working.memory_ids
        recipient.memory_ids = recipient_working.memory_ids
        return MessageDelivery(message=message, recipient_memory=memory)


    def start_conversation(self, participants: list[CharacterState], *, conversation_id: str | None = None) -> ConversationSession:
        if len(participants) < 2:
            raise CommunicationError("A conversation requires at least two participants.")
        ids = [p.character_id for p in participants]
        if len(set(ids)) != len(ids):
            raise CommunicationError("Conversation participants must be unique.")
        if len({p.world_id for p in participants}) != 1:
            raise CommunicationError("All participants must belong to the same world.")
        if len({p.body.location_id for p in participants}) != 1:
            raise CommunicationError("All participants must be in the same location.")
        session = ConversationSession(conversation_id=conversation_id or __import__("uuid").uuid4().hex, world_id=participants[0].world_id, location_id=participants[0].body.location_id, participant_ids=ids)
        self.store.save_conversation(session)
        return session

    def send_turn(
        self, conversation_id: str, sender: CharacterState, recipient: CharacterState,
        content: str, *, message_id: str | None = None,
        source_motivation_id: str | None = None, occurred_at=None,
        claim: SocialClaim | None = None,
    ) -> MessageDelivery:
        session = self.store.load_conversation(conversation_id)
        if session is None or not session.is_active:
            raise CommunicationError("Conversation does not exist or is closed.")
        if sender.character_id not in session.participant_ids or recipient.character_id not in session.participant_ids:
            raise CommunicationError("Both characters must participate in this conversation.")
        if sender.world_id != session.world_id or recipient.world_id != session.world_id:
            raise CommunicationError("Conversation participants must remain in the same world.")
        if sender.body.location_id != session.location_id or recipient.body.location_id != session.location_id:
            raise CommunicationError("Conversation participants must remain at its location.")
        updated = session.model_copy(deep=True)
        updated.turn_count += 1
        updated.last_activity_at = occurred_at or utc_now()
        return self.send(
            sender, recipient, content, message_id=message_id, occurred_at=occurred_at,
            conversation_id=conversation_id, turn_number=updated.turn_count,
            conversation=updated, source_motivation_id=source_motivation_id, claim=claim,
        )

    def get_context(self, conversation_id: str, *, limit: int = 10) -> list[SocialMessage]:
        if limit < 1:
            raise ValueError("Context limit must be positive.")
        if self.store.load_conversation(conversation_id) is None:
            raise CommunicationError("Conversation does not exist.")
        return self.store.list_conversation_messages(conversation_id)[-limit:]

"""Direct, location-bounded communication between simulated inhabitants."""
from dataclasses import dataclass

from app.domain.models import (
    CharacterState,
    ConversationSession,
    MemoryEntry,
    MemorySource,
    SocialMessage,
    utc_now,
)
from app.persistence.sqlite_store import SQLiteStore


class CommunicationError(ValueError):
    """Raised when a direct message cannot be delivered."""


@dataclass(frozen=True)
class MessageDelivery:
    message: SocialMessage
    recipient_memory: MemoryEntry


class CommunicationEngine:
    """Delivers direct messages without granting global knowledge or telepathy."""

    def __init__(self, store: SQLiteStore):
        self.store = store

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
    ) -> MessageDelivery:
        if sender.world_id != recipient.world_id:
            raise CommunicationError("Characters belong to different worlds.")
        if sender.character_id == recipient.character_id:
            raise CommunicationError("A character cannot send a direct message to itself.")
        if sender.body.location_id != recipient.body.location_id:
            raise CommunicationError("Characters must be in the same location to communicate.")
        if not content.strip():
            raise CommunicationError("Message content must not be empty.")

        now = utc_now()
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
        recipient.memory_ids.append(memory.memory_id)
        try:
            self.store.commit_message(message, recipient, memory, conversation)
        except Exception:
            recipient.memory_ids.remove(memory.memory_id)
            raise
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

    def send_turn(self, conversation_id: str, sender: CharacterState, recipient: CharacterState, content: str, *, message_id: str | None = None) -> MessageDelivery:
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
        updated.last_activity_at = utc_now()
        return self.send(sender, recipient, content, message_id=message_id, conversation_id=conversation_id, turn_number=updated.turn_count, conversation=updated)

    def get_context(self, conversation_id: str, *, limit: int = 10) -> list[SocialMessage]:
        if limit < 1:
            raise ValueError("Context limit must be positive.")
        if self.store.load_conversation(conversation_id) is None:
            raise CommunicationError("Conversation does not exist.")
        return self.store.list_conversation_messages(conversation_id)[-limit:]

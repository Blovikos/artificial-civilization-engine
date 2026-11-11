"""Direct, location-bounded communication between simulated inhabitants."""
from dataclasses import dataclass

from app.domain.models import (
    CharacterState,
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
            self.store.commit_message(message, recipient, memory)
        except Exception:
            recipient.memory_ids.remove(memory.memory_id)
            raise
        return MessageDelivery(message=message, recipient_memory=memory)

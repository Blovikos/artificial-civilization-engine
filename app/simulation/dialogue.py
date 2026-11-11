"""Provider-independent dialogue decisions grounded in an inhabitant's own context."""
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict

from app.domain.models import (
    CharacterState,
    ConversationSession,
    Goal,
    MemoryEntry,
    Relationship,
    SocialMessage,
    SocialMotivation,
    SocialMotivationStatus,
)
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.communication import CommunicationEngine, MessageDelivery


class DialogueError(ValueError):
    """Raised when a dialogue decision is invalid in the current world state."""


class DialogueCandidate(BaseModel):
    """Information about another inhabitant visible to the acting character."""
    model_config = ConfigDict(extra="forbid")

    character_id: str
    name: str
    relationship: Relationship | None = None


class DialogueRequest(BaseModel):
    """Bounded, actor-specific context passed to a replaceable dialogue provider."""
    model_config = ConfigDict(extra="forbid")

    actor_id: str
    actor_name: str
    world_id: str
    location_id: str
    actor_traits: dict[str, float]
    actor_goals: list[Goal]
    actor_relationships: list[Relationship]
    active_social_motivations: list[SocialMotivation]
    candidates: list[DialogueCandidate]
    recent_memories: list[MemoryEntry]
    conversation: ConversationSession | None = None
    recent_messages: list[SocialMessage]


class DialogueDecision(BaseModel):
    """A proposed social choice; it is not itself a world-state mutation."""
    model_config = ConfigDict(extra="forbid")

    action: Literal["initiate", "reply", "no_action"]
    recipient_character_id: str | None = None
    content: str | None = None
    rationale: str = ""
    motivation_id: str | None = None


class DialogueProvider(Protocol):
    """Interface implemented by any local or hosted model provider."""

    def generate(self, request: DialogueRequest) -> DialogueDecision:
        """Choose whether to initiate, reply, or take no conversational action."""


class DialogueEngine:
    """Builds bounded personal context, validates provider output, and dispatches it."""

    def __init__(
        self,
        store: SQLiteStore,
        provider: DialogueProvider,
        *,
        memory_limit: int = 20,
        message_limit: int = 10,
    ):
        if memory_limit < 1 or message_limit < 1:
            raise ValueError("Dialogue context limits must be positive.")
        self.store = store
        self.provider = provider
        self.communication = CommunicationEngine(store)
        self.memory_limit = memory_limit
        self.message_limit = message_limit

    def propose(
        self,
        actor: CharacterState,
        candidates: list[CharacterState],
        *,
        conversation_id: str | None = None,
    ) -> DialogueDecision:
        candidate_ids = [item.character_id for item in candidates]
        if len(candidate_ids) != len(set(candidate_ids)):
            raise DialogueError("Dialogue candidates must be unique.")
        if actor.character_id in candidate_ids:
            raise DialogueError("The acting character cannot be their own candidate.")
        for candidate in candidates:
            if candidate.world_id != actor.world_id:
                raise DialogueError("Dialogue candidates must belong to the same world.")
            if candidate.body.location_id != actor.body.location_id:
                raise DialogueError("Dialogue candidates must be in the actor's location.")

        conversation = None
        recent_messages: list[SocialMessage] = []
        if conversation_id is not None:
            conversation = self.store.load_conversation(conversation_id)
            if conversation is None or not conversation.is_active:
                raise DialogueError("Conversation does not exist or is closed.")
            if actor.character_id not in conversation.participant_ids:
                raise DialogueError("The acting character is not a conversation participant.")
            if actor.world_id != conversation.world_id or actor.body.location_id != conversation.location_id:
                raise DialogueError("The acting character is no longer at the conversation location.")
            if any(item.character_id not in conversation.participant_ids for item in candidates):
                raise DialogueError("Reply candidates must participate in this conversation.")
            recent_messages = self.store.list_conversation_messages(conversation_id)[-self.message_limit:]

        memories = self.store.list_memories(actor.character_id)[-self.memory_limit:]
        request = DialogueRequest(
            actor_id=actor.character_id,
            actor_name=actor.name,
            world_id=actor.world_id,
            location_id=actor.body.location_id,
            actor_traits=dict(actor.traits),
            actor_goals=list(actor.goals),
            actor_relationships=list(actor.relationships.values()),
            active_social_motivations=[m for m in actor.social_motivations if m.status == SocialMotivationStatus.ACTIVE],
            candidates=[
                DialogueCandidate(
                    character_id=item.character_id,
                    name=item.name,
                    relationship=actor.relationships.get(item.character_id),
                )
                for item in candidates
            ],
            recent_memories=memories,
            conversation=conversation,
            recent_messages=recent_messages,
        )
        raw_decision = self.provider.generate(request)
        decision = DialogueDecision.model_validate(raw_decision)
        self._validate_decision(decision, request)
        return decision

    @staticmethod
    def _validate_decision(decision: DialogueDecision, request: DialogueRequest) -> None:
        if decision.action == "no_action":
            if decision.recipient_character_id is not None or decision.content is not None:
                raise DialogueError("A no_action decision cannot include a recipient or message.")
            return

        candidate_ids = {item.character_id for item in request.candidates}
        if decision.motivation_id is not None:
            motivation = next(
                (item for item in request.active_social_motivations
                 if item.motivation_id == decision.motivation_id),
                None,
            )
            if motivation is None:
                raise DialogueError("The referenced social motivation is not active for this character.")
            if motivation.target_character_id is not None and motivation.target_character_id != decision.recipient_character_id:
                raise DialogueError("The selected recipient does not match the motivation target.")
        if decision.recipient_character_id not in candidate_ids:
            raise DialogueError("The selected recipient is not an available dialogue candidate.")
        if not decision.content or not decision.content.strip():
            raise DialogueError("A dialogue message must not be empty.")
        if decision.action == "initiate" and request.conversation is not None:
            raise DialogueError("A new conversation cannot be initiated from inside an active session.")
        if decision.action == "reply" and request.conversation is None:
            raise DialogueError("A reply requires an active conversation session.")

    def execute(
        self,
        actor: CharacterState,
        candidates: list[CharacterState],
        decision: DialogueDecision,
        *,
        conversation_id: str | None = None,
    ) -> MessageDelivery | None:
        """Revalidate a proposal and deliver it; no_action leaves the world unchanged."""
        if decision.action == "no_action":
            self._validate_decision(decision, DialogueRequest(
                actor_id=actor.character_id,
                actor_name=actor.name,
                world_id=actor.world_id,
                location_id=actor.body.location_id,
                actor_traits=dict(actor.traits),
                actor_goals=list(actor.goals),
                actor_relationships=list(actor.relationships.values()),
                active_social_motivations=[m for m in actor.social_motivations if m.status == SocialMotivationStatus.ACTIVE],
                candidates=[
                    DialogueCandidate(
                        character_id=item.character_id,
                        name=item.name,
                        relationship=actor.relationships.get(item.character_id),
                    ) for item in candidates
                ],
                recent_memories=[],
                recent_messages=[],
            ))
            return None

        # Revalidate against current positions and session membership without
        # invoking the provider a second time (which could be costly or stochastic).
        expected_action = "reply" if conversation_id is not None else "initiate"
        if decision.action != expected_action:
            raise DialogueError("Decision action does not match the requested execution mode.")
        candidate_ids = [item.character_id for item in candidates]
        if len(candidate_ids) != len(set(candidate_ids)) or actor.character_id in candidate_ids:
            raise DialogueError("Dialogue candidates must be unique and exclude the actor.")
        for candidate in candidates:
            if candidate.world_id != actor.world_id:
                raise DialogueError("Dialogue candidates must belong to the same world.")
            if candidate.body.location_id != actor.body.location_id:
                raise DialogueError("Dialogue candidates must be in the actor's location.")

        conversation = None
        recent_messages: list[SocialMessage] = []
        if conversation_id is not None:
            conversation = self.store.load_conversation(conversation_id)
            if conversation is None or not conversation.is_active:
                raise DialogueError("Conversation does not exist or is closed.")
            if actor.character_id not in conversation.participant_ids:
                raise DialogueError("The acting character is not a conversation participant.")
            if actor.world_id != conversation.world_id or actor.body.location_id != conversation.location_id:
                raise DialogueError("The acting character is no longer at the conversation location.")
            if any(item.character_id not in conversation.participant_ids for item in candidates):
                raise DialogueError("Reply candidates must participate in this conversation.")
            recent_messages = self.store.list_conversation_messages(conversation_id)[-self.message_limit:]

        request = DialogueRequest(
            actor_id=actor.character_id,
            actor_name=actor.name,
            world_id=actor.world_id,
            location_id=actor.body.location_id,
            actor_traits=dict(actor.traits),
            actor_goals=list(actor.goals),
            actor_relationships=list(actor.relationships.values()),
            active_social_motivations=[m for m in actor.social_motivations if m.status == SocialMotivationStatus.ACTIVE],
            candidates=[
                DialogueCandidate(
                    character_id=item.character_id,
                    name=item.name,
                    relationship=actor.relationships.get(item.character_id),
                ) for item in candidates
            ],
            recent_memories=self.store.list_memories(actor.character_id)[-self.memory_limit:],
            conversation=conversation,
            recent_messages=recent_messages,
        )
        self._validate_decision(decision, request)

        recipient = next(item for item in candidates if item.character_id == decision.recipient_character_id)
        if decision.action == "initiate":
            session = self.communication.start_conversation([actor, recipient])
            return self.communication.send_turn(
                session.conversation_id, actor, recipient, decision.content or "",
                source_motivation_id=decision.motivation_id,
            )
        return self.communication.send_turn(
            conversation_id or "", actor, recipient, decision.content or "",
            source_motivation_id=decision.motivation_id,
        )

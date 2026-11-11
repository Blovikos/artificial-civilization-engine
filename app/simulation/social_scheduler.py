"""Periodic autonomous opportunities for inhabitants to engage socially."""
from dataclasses import dataclass
from datetime import datetime

from app.domain.models import CharacterState
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.dialogue import DialogueDecision, DialogueEngine, DialogueError
from app.simulation.communication import MessageDelivery


@dataclass(frozen=True)
class SocialScheduleResult:
    character_id: str
    status: str
    decision: DialogueDecision | None = None
    delivery: MessageDelivery | None = None
    conversation_id: str | None = None


class SocialScheduler:
    """Gives each inhabitant periodic, persistent opportunities to initiate or reply."""

    def __init__(
        self,
        store: SQLiteStore,
        dialogue: DialogueEngine,
        *,
        check_interval_seconds: int = 900,
    ):
        if check_interval_seconds < 1:
            raise ValueError("Social check interval must be positive.")
        self.store = store
        self.dialogue = dialogue
        self.check_interval_seconds = check_interval_seconds

    def run_cycle(
        self,
        characters: list[CharacterState],
        simulation_time: datetime,
    ) -> list[SocialScheduleResult]:
        """Evaluate eligible inhabitants once per interval in deterministic order."""
        ids = [item.character_id for item in characters]
        if len(ids) != len(set(ids)):
            raise ValueError("Scheduler character IDs must be unique.")
        by_id = {item.character_id: item for item in characters}
        results: list[SocialScheduleResult] = []

        for actor in sorted(characters, key=lambda item: item.character_id):
            if not self.store.claim_social_check(
                actor.character_id, simulation_time, self.check_interval_seconds
            ):
                results.append(SocialScheduleResult(actor.character_id, "cooldown"))
                continue

            colocated = [
                item for item in characters
                if item.character_id != actor.character_id
                and item.world_id == actor.world_id
                and item.body.location_id == actor.body.location_id
            ]
            if not colocated:
                results.append(SocialScheduleResult(actor.character_id, "no_candidates"))
                continue

            active_sessions = self.store.list_active_conversations(
                actor.world_id, actor.body.location_id
            )
            reply_session = None
            is_waiting_for_other_turn = False
            for session in active_sessions:
                if actor.character_id not in session.participant_ids:
                    continue
                messages = self.store.list_conversation_messages(session.conversation_id)
                if not messages:
                    continue
                if messages[-1].recipient_character_id == actor.character_id:
                    reply_session = session
                    break
                is_waiting_for_other_turn = True

            if reply_session is None and is_waiting_for_other_turn:
                results.append(SocialScheduleResult(actor.character_id, "awaiting_other_turn"))
                continue

            conversation_id = reply_session.conversation_id if reply_session else None
            candidates = colocated
            if reply_session is not None:
                candidates = [
                    by_id[participant_id]
                    for participant_id in reply_session.participant_ids
                    if participant_id != actor.character_id
                    and participant_id in by_id
                    and by_id[participant_id].world_id == actor.world_id
                    and by_id[participant_id].body.location_id == actor.body.location_id
                ]
                if not candidates:
                    results.append(SocialScheduleResult(actor.character_id, "no_available_recipients", conversation_id=conversation_id))
                    continue

            try:
                decision = self.dialogue.propose(
                    actor, candidates, conversation_id=conversation_id
                )
                if decision.action == "no_action":
                    results.append(SocialScheduleResult(
                        actor.character_id, "no_action", decision=decision,
                        conversation_id=conversation_id,
                    ))
                    continue
                delivery = self.dialogue.execute(
                    actor, candidates, decision, conversation_id=conversation_id
                )
                results.append(SocialScheduleResult(
                    actor.character_id, "message_sent", decision=decision,
                    delivery=delivery,
                    conversation_id=delivery.message.conversation_id if delivery else conversation_id,
                ))
            except DialogueError as exc:
                results.append(SocialScheduleResult(
                    actor.character_id, "rejected", conversation_id=conversation_id
                ))
        return results

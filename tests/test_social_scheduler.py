from datetime import datetime, timedelta, timezone

from app.domain.models import BodyState, CharacterState
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.dialogue import DialogueDecision, DialogueEngine
from app.simulation.social_scheduler import SocialScheduler


def character(identifier, location="room", world="world-1"):
    return CharacterState(
        character_id=identifier,
        world_id=world,
        name=identifier.title(),
        body=BodyState(location_id=location),
    )


class SequenceProvider:
    def __init__(self, *decisions):
        self.decisions = list(decisions)
        self.requests = []

    def generate(self, request):
        self.requests.append(request)
        return self.decisions.pop(0)


def test_scheduler_checks_each_character_once_per_interval_and_persists_cooldown(tmp_path):
    store = SQLiteStore(tmp_path / "scheduler.sqlite3")
    store.initialize()
    alice, bob = character("alice"), character("bob")
    provider = SequenceProvider(
        DialogueDecision(action="no_action"),
        DialogueDecision(action="no_action"),
        DialogueDecision(action="no_action"),
        DialogueDecision(action="no_action"),
    )
    dialogue = DialogueEngine(store, provider)
    scheduler = SocialScheduler(store, dialogue, check_interval_seconds=600)
    start = datetime(2030, 1, 1, tzinfo=timezone.utc)

    first = scheduler.run_cycle([alice, bob], start)
    second = scheduler.run_cycle([alice, bob], start + timedelta(minutes=5))
    third = scheduler.run_cycle([alice, bob], start + timedelta(minutes=11))

    assert [item.status for item in first] == ["no_action", "no_action"]
    assert [item.status for item in second] == ["cooldown", "cooldown"]
    assert [item.status for item in third] == ["no_action", "no_action"]
    assert len(provider.requests) == 4


def test_scheduler_initiates_conversation_when_provider_selects_contact(tmp_path):
    store = SQLiteStore(tmp_path / "scheduler.sqlite3")
    store.initialize()
    alice, bob = character("alice"), character("bob")
    provider = SequenceProvider(
        DialogueDecision(
            action="initiate",
            recipient_character_id="bob",
            content="Want to talk?",
        ),
        DialogueDecision(action="no_action"),
    )
    scheduler = SocialScheduler(store, DialogueEngine(store, provider), check_interval_seconds=60)
    results = scheduler.run_cycle(
        [alice, bob], datetime(2030, 1, 1, tzinfo=timezone.utc)
    )

    sent = next(item for item in results if item.character_id == "alice")
    assert sent.status == "message_sent"
    assert sent.delivery.message.content == "Want to talk?"
    assert store.load_conversation(sent.conversation_id).turn_count == 1


def test_scheduler_only_offers_reply_to_the_person_addressed(tmp_path):
    store = SQLiteStore(tmp_path / "scheduler.sqlite3")
    store.initialize()
    alice, bob = character("alice"), character("bob")
    from app.simulation.communication import CommunicationEngine
    communication = CommunicationEngine(store)
    session = communication.start_conversation([alice, bob], conversation_id="chat")
    communication.send_turn("chat", alice, bob, "Hello", message_id="m1")

    provider = SequenceProvider(
        DialogueDecision(
            action="reply",
            recipient_character_id="alice",
            content="Hi.",
        ),
    )
    scheduler = SocialScheduler(store, DialogueEngine(store, provider), check_interval_seconds=60)
    results = scheduler.run_cycle(
        [alice, bob], datetime(2030, 1, 1, tzinfo=timezone.utc)
    )

    bob_result = next(item for item in results if item.character_id == "bob")
    alice_result = next(item for item in results if item.character_id == "alice")
    assert alice_result.status == "awaiting_other_turn"
    assert bob_result.status == "message_sent"
    assert bob_result.delivery.message.conversation_id == session.conversation_id
    assert bob_result.delivery.message.turn_number == 2
    assert len(provider.requests) == 1

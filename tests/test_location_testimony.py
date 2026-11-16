from datetime import datetime, timedelta, timezone

import pytest

from app.domain.models import BodyState, CharacterState, Goal, Location, MemorySource, WorldObject, WorldState
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.communication import CommunicationEngine, CommunicationError
from app.simulation.engine import SimulationEngine, SimpleDecisionPolicy
from app.simulation.social import SocialClaim, TrustModel, select_location_report


def _scenario(tmp_path):
    store = SQLiteStore(tmp_path / "testimony.sqlite3")
    store.initialize()
    now = datetime(2031, 6, 1, 9, tzinfo=timezone.utc)
    routes = {"hub": ["road"], "road": ["hub", "shed"], "shed": ["road"]}
    world = WorldState(
        world_id="testimony", name="A search", simulation_time=now,
        locations={
            key: Location(location_id=key, name=key, properties={"exits": exits})
            for key, exits in routes.items()
        },
        objects={"tools": WorldObject(object_id="tools", name="Tools", location_id="shed")},
    )
    store.save_world(world)
    people = []
    for actor_id in ("speaker", "listener", "skeptic"):
        person = CharacterState(
            world_id=world.world_id, character_id=actor_id, name=actor_id,
            body=BodyState(location_id="hub"),
            known_location_ids=list(routes), known_exits=routes,
            goals=[Goal(description="Find the tools", target_conditions={"object_id": "tools"})],
        )
        people.append(person)
    trust = TrustModel()
    trust.record_verified_outcome(people[1], "speaker", "prior-accurate-report", was_accurate=True)
    for person in people:
        store.save_character(person)
    return store, world, people


def test_trusted_report_changes_navigation_until_own_observation(tmp_path):
    store, world, (speaker, listener, skeptic) = _scenario(tmp_path)
    communication = CommunicationEngine(store)
    for recipient in (listener, skeptic):
        delivery = communication.send(
            speaker, recipient, "I saw the tools at the shed.",
            claim=SocialClaim("tools", "current_location", "shed"), occurred_at=world.simulation_time,
        )
        assert delivery.recipient_memory.source == MemorySource.REPORTED
        assert delivery.recipient_memory.source_character_id == "speaker"
        assert delivery.recipient_memory.event_id
        assert not recipient.beliefs

    reopened = SQLiteStore(tmp_path / "testimony.sqlite3")
    policy = SimpleDecisionPolicy(use_location_testimony=True)
    engine = SimulationEngine(reopened, decision_policy=policy)
    listener = reopened.load_character("listener")
    skeptic = reopened.load_character("skeptic")

    assert engine.step(world, skeptic).proposal.action_type == "wait"
    first = engine.step(world, listener)
    assert first.proposal.parameters["destination_id"] == "road"
    assert first.result.accepted and not listener.beliefs
    second = engine.step(world, listener)
    assert second.proposal.parameters["destination_id"] == "shed"
    assert second.result.accepted
    assert engine.step(world, listener).proposal.action_type == "wait"
    own_location = [b for b in listener.beliefs
                    if b.subject_id == "tools" and b.predicate == "current_location" and b.is_current]
    assert len(own_location) == 1 and own_location[0].object_value == "shed"
    memory_by_id = {m.memory_id: m for m in reopened.list_memories("listener")}
    assert all(memory_by_id[key].source == MemorySource.OBSERVED
               for key in own_location[0].source_memory_ids)


def test_delivered_reports_are_scoped_and_expire(tmp_path):
    store, world, (speaker, listener, skeptic) = _scenario(tmp_path)
    now = world.simulation_time
    communication = CommunicationEngine(store)
    delivery = communication.send(
        speaker, listener, "Check the shed.",
        claim=SocialClaim("tools", "current_location", "shed"), occurred_at=now,
    )
    memories = [delivery.recipient_memory]
    assert select_location_report(listener, memories, "tools", now)
    assert select_location_report(skeptic, memories, "tools", now) is None
    assert select_location_report(listener, memories, "tools", now + timedelta(days=2)) is None
    assert select_location_report(
        listener.model_copy(update={"world_id": "other-world"}), memories, "tools", now,
    ) is None

    speaker.body.location_id = "shed"
    with pytest.raises(CommunicationError, match="same location"):
        communication.send(
            speaker, listener, "Check the shed.",
            claim=SocialClaim("tools", "current_location", "shed"), occurred_at=now,
        )
    assert len(store.list_messages("listener")) == 1


def test_checking_an_empty_location_consumes_the_lead(tmp_path):
    store, world, (speaker, listener, _) = _scenario(tmp_path)
    world.objects.clear()
    communication = CommunicationEngine(store)
    communication.send(
        speaker, listener, "I think the tools are on the road.",
        claim=SocialClaim("tools", "current_location", "road"), occurred_at=world.simulation_time,
    )
    engine = SimulationEngine(store, decision_policy=SimpleDecisionPolicy(use_location_testimony=True))
    assert engine.step(world, listener).proposal.action_type == "move"
    assert engine.step(world, listener).proposal.action_type == "wait"
    assert select_location_report(
        listener, store.list_memories("listener"), "tools", world.simulation_time,
    ) is None
    assert not listener.beliefs


def test_conflicting_equally_trusted_reports_do_not_pick_a_destination(tmp_path):
    store, world, (speaker, listener, second_source) = _scenario(tmp_path)
    TrustModel().record_verified_outcome(
        listener, second_source.character_id, "verified-second-source", was_accurate=True,
    )
    communication = CommunicationEngine(store)
    session = communication.start_conversation([speaker, second_source, listener])
    for source, location in ((speaker, "shed"), (second_source, "road")):
        communication.send_turn(
            session.conversation_id, source, listener, f"I saw the tools at {location}.",
            claim=SocialClaim("tools", "current_location", location), occurred_at=world.simulation_time,
        )
    memories = store.list_memories("listener")
    assert select_location_report(listener, memories, "tools", world.simulation_time) is None
    engine = SimulationEngine(store, decision_policy=SimpleDecisionPolicy(use_location_testimony=True))
    assert engine.step(world, listener).proposal.action_type == "wait"

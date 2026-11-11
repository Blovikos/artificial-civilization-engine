from datetime import datetime, timezone

from app.domain.models import BodyState, CharacterState, Location, Relationship, WorldState
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.engine import SimulationEngine
from app.simulation.social_mobility import EncounterDecision, SocialMobilityScheduler
from app.simulation.social_opportunities import SocialOpportunityDecision, SocialOpportunityEngine

class OpportunityProvider:
    def discover(self, request):
        return SocialOpportunityDecision(action="visit", target_location_id=request.current_location_id, target_character_id="bob")

class EncounterProvider:
    def __init__(self, *decisions):
        self.decisions = list(decisions)
        self.requests = []
    def assess(self, request):
        self.requests.append(request)
        return self.decisions.pop(0)

def person(identifier):
    other = "bob" if identifier == "alice" else "alice"
    return CharacterState(character_id=identifier, world_id="w", name=identifier.title(),
        body=BodyState(location_id="room"), relationships={other: Relationship(target_character_id=other)})

def make_scheduler(tmp_path, provider):
    store = SQLiteStore(tmp_path / "mobility.sqlite3")
    store.initialize()
    alice, bob = person("alice"), person("bob")
    world = WorldState(world_id="w", name="test",
        simulation_time=datetime(2030, 1, 1, tzinfo=timezone.utc),
        locations={"room": Location(location_id="room", name="Room")})
    opportunity = SocialOpportunityEngine(store, OpportunityProvider())
    scheduler = SocialMobilityScheduler(store, SimulationEngine(store), opportunity, provider, check_interval_seconds=60)
    return store, world, alice, bob, scheduler

def test_social_encounter_requires_both_participants_to_engage(tmp_path):
    provider = EncounterProvider(EncounterDecision(action="engage", opening_message="Привет!"),
        EncounterDecision(action="engage", opening_message="И тебе привет!"))
    store, world, alice, bob, scheduler = make_scheduler(tmp_path, provider)
    result = scheduler.run_cycle(world, [alice, bob])[0]
    assert result.status == "encounter_started"
    assert result.delivery.message.content == "Привет!"
    assert result.delivery.message.conversation_id is not None
    assert store.load_conversation(result.delivery.message.conversation_id).turn_count == 1
    assert [item.actor_id for item in provider.requests] == ["alice", "bob"]
    assert not hasattr(provider.requests[0], "other_private_memories")
    assert len(store.list_memories("bob")) == 1

def test_social_encounter_does_not_contact_when_other_declines(tmp_path):
    provider = EncounterProvider(EncounterDecision(action="engage", opening_message="Привет!"), EncounterDecision(action="decline"))
    store, world, alice, bob, scheduler = make_scheduler(tmp_path, provider)
    result = scheduler.run_cycle(world, [alice, bob])[0]
    assert result.status == "no_mutual_contact"
    assert result.delivery is None
    assert store.list_messages("alice") == []
    assert store.list_messages("bob") == []

def test_social_mobility_cooldown_is_persistent(tmp_path):
    provider = EncounterProvider(EncounterDecision(action="decline"))
    store, world, alice, bob, scheduler = make_scheduler(tmp_path, provider)
    first = scheduler.run_cycle(world, [alice, bob])
    second = scheduler.run_cycle(world, [alice, bob])
    assert first[0].status == "decline"
    assert second[0].status == "cooldown"
def test_social_mobility_uses_authoritative_route_and_virtual_time(tmp_path):
    provider = EncounterProvider(
        EncounterDecision(action="engage", opening_message="Привет!"),
        EncounterDecision(action="engage", opening_message="Привет!"),
    )
    store, world, alice, bob, scheduler = make_scheduler(tmp_path, provider)
    world.locations = {
        "home": Location(location_id="home", name="Home", properties={"exits": ["park"], "travel_durations_seconds": {"park": 120}}),
        "park": Location(location_id="park", name="Park"),
    }
    alice.body.location_id = "home"
    alice.known_location_ids = ["home", "park"]
    alice.known_exits = {"home": ["park"]}
    bob.body.location_id = "park"
    class ParkOpportunityProvider:
        def discover(self, request):
            return SocialOpportunityDecision(action="visit", target_location_id="park", target_character_id="bob")
    scheduler.opportunity_engine = SocialOpportunityEngine(store, ParkOpportunityProvider())

    result = scheduler.run_cycle(world, [alice, bob])[0]

    assert result.status == "encounter_started"
    assert result.movement.result.accepted
    assert alice.body.location_id == "park"
    assert world.simulation_time == datetime(2030, 1, 1, 0, 2, tzinfo=timezone.utc)
    assert result.delivery.message.location_id == "park"

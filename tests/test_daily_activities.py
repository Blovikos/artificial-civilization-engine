from datetime import datetime, timezone

from app.domain.models import BodyState, CharacterState, Location, WorldState
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.daily_activities import DailyActivityDecision, DailyActivityScheduler
from app.simulation.engine import SimulationEngine

class ActivityProvider:
    def __init__(self, decision):
        self.decision = decision
        self.requests = []
    def decide(self, request):
        self.requests.append(request)
        return self.decision

def make_world(tmp_path):
    store = SQLiteStore(tmp_path / "activities.sqlite3")
    store.initialize()
    world = WorldState(world_id="w", name="test", simulation_time=datetime(2030, 1, 1, tzinfo=timezone.utc),
        locations={"room": Location(location_id="room", name="Room", properties={
            "activities": [{"activity_id": "study", "category": "work", "name": "Study",
                "duration_seconds": 3600, "energy_cost": 0.1}]})})
    actor = CharacterState(character_id="alice", world_id="w", name="Alice",
        body=BodyState(location_id="room", energy=0.8))
    return store, world, actor

def test_daily_activity_executes_available_local_activity_and_advances_time(tmp_path):
    store, world, actor = make_world(tmp_path)
    provider = ActivityProvider(DailyActivityDecision(action="participate", activity_id="study"))
    scheduler = DailyActivityScheduler(store, SimulationEngine(store), provider)
    result = scheduler.run_cycle(world, [actor])[0]
    assert result.status == "completed"
    assert result.step.result.accepted
    assert actor.body.energy < 0.8
    assert world.simulation_time == datetime(2030, 1, 1, 1, 0, tzinfo=timezone.utc)
    events = store.list_events("w")
    completed = [event for event in events if event.event_type.value == "activity.completed"]
    assert len(completed) == 1
    assert completed[0].payload["activity_category"] == "work"

def test_daily_activity_cannot_select_activity_not_available_here(tmp_path):
    store, world, actor = make_world(tmp_path)
    provider = ActivityProvider(DailyActivityDecision(action="participate", activity_id="hidden_shop"))
    scheduler = DailyActivityScheduler(store, SimulationEngine(store), provider)
    result = scheduler.run_cycle(world, [actor])[0]
    assert result.status == "activity_unavailable"
    assert world.simulation_tick == 0
    assert actor.body.energy == 0.8

def test_daily_activity_move_uses_only_known_route_and_authoritative_executor(tmp_path):
    store, world, actor = make_world(tmp_path)
    world.locations["room"].properties["exits"] = ["park"]
    world.locations["room"].properties["travel_durations_seconds"] = {"park": 120}
    world.locations["park"] = Location(location_id="park", name="Park", properties={
        "activities": [{"activity_id": "walk", "category": "leisure", "name": "Walk", "duration_seconds": 600}]})
    actor.known_location_ids = ["room", "park"]
    actor.known_exits = {"room": ["park"]}
    provider = ActivityProvider(DailyActivityDecision(action="move", target_location_id="park"))
    scheduler = DailyActivityScheduler(store, SimulationEngine(store), provider)
    result = scheduler.run_cycle(world, [actor])[0]
    assert result.status == "completed"
    assert actor.body.location_id == "park"
    assert world.simulation_time == datetime(2030, 1, 1, 0, 2, tzinfo=timezone.utc)
    assert provider.requests[0].available_activities[0].activity_id == "study"

def test_daily_activity_cooldown_survives_scheduler_restart(tmp_path):
    store, world, actor = make_world(tmp_path)
    provider = ActivityProvider(DailyActivityDecision(action="no_action"))
    first = DailyActivityScheduler(store, SimulationEngine(store), provider)
    assert first.run_cycle(world, [actor])[0].status == "no_action"
    restarted = DailyActivityScheduler(store, SimulationEngine(store), provider)
    assert restarted.run_cycle(world, [actor])[0].status == "cooldown"
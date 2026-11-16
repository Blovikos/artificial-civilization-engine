"""An opt-in, authoritative single-interval batch of independent voluntary sleep.

This deliberately narrow primitive supports only sleep, never markets, work or
resource-conflicting actions. All inhabitants advance over *one* real interval
and all accepted personal sleep results commit in one SQLite transaction.
"""
from __future__ import annotations

import json
from datetime import timedelta
from uuid import NAMESPACE_URL, uuid5

from app.domain.models import (
    ActionProposal, CharacterState, EventType, MemoryEntry, MemorySource,
    WorldEvent, WorldState,
)
from app.simulation.engine import ActionExecutor, BiologicalEngine
from app.simulation.physical_adaptation import PhysicalAdaptationEngine
from app.simulation.physical_development import PhysicalDevelopmentEngine


class OverlappingSleepError(ValueError):
    """A concurrent care batch is invalid or no longer based on current state."""


class OverlappingSleepScheduler:
    """Independent private choices followed by one validated atomic settlement."""

    def __init__(self, store, provider):
        self.store = store
        self.provider = provider
        self.executor = ActionExecutor()
        self.biology = BiologicalEngine()
        self.adaptation = PhysicalAdaptationEngine()
        self.development = PhysicalDevelopmentEngine()
        with self.store._connect() as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS overlapping_sleep_batches(
                    batch_id TEXT PRIMARY KEY,
                    world_id TEXT NOT NULL,
                    local_day INTEGER NOT NULL,
                    invited_json TEXT NOT NULL,
                    slept_json TEXT NOT NULL,
                    duration_seconds INTEGER NOT NULL,
                    UNIQUE(world_id,local_day)
                )
            """)

    def run_day(self, world: WorldState, day: int, actors: list[str], *,
                clock_audit=None):
        from app.simulation.daily_personal_recovery import RecoveryChoice, RecoveryDay, RecoveryRequest

        if (not isinstance(world, WorldState) or type(day) is not int or day < 0
                or not actors or len(actors) != len(set(actors))
                or any(not isinstance(cid, str) or not cid for cid in actors)):
            raise OverlappingSleepError("A bounded world, day and distinct invited residents are required.")
        invited = sorted(actors)
        batch_id = str(uuid5(NAMESPACE_URL, f"ace:overlapping-sleep:{world.world_id}:{day}"))
        with self.store._connect() as connection:
            prior = connection.execute(
                "SELECT invited_json,slept_json FROM overlapping_sleep_batches WHERE batch_id=?",
                (batch_id,),
            ).fetchone()
            if prior is not None:
                if json.loads(prior["invited_json"]) != invited:
                    raise OverlappingSleepError("A replay cannot change the invited population.")
                slept = json.loads(prior["slept_json"])
                # The authoritative group may commit before its caller receives
                # a result. On replay, publish the latest persisted world time
                # rather than allowing a stale caller to rewind the shared clock.
                committed_world = self.store.load_world(world.world_id)
                if committed_world is None:
                    raise OverlappingSleepError("A committed cohort needs a persisted world.")
                world.simulation_time = committed_world.simulation_time
                world.simulation_tick = committed_world.simulation_tick
                world.objects = committed_world.objects
                world.properties = committed_world.properties
                return RecoveryDay(slept=len(slept), ate=0,
                                   declined=len(invited)-len(slept), rejected=0)
            world_row = connection.execute(
                "SELECT state_json FROM world_snapshots WHERE world_id=?", (world.world_id,)
            ).fetchone()
            if world_row is None:
                raise OverlappingSleepError("Observed world must be persisted.")
            snapshot_world = WorldState.model_validate_json(world_row["state_json"])
            if snapshot_world.model_dump() != world.model_dump():
                raise OverlappingSleepError("Care must begin from the committed world state.")
            rows = connection.execute(
                """SELECT character_id,state_json FROM character_snapshots
                   WHERE world_id=? ORDER BY character_id""", (world.world_id,)
            ).fetchall()
            snapshots = {row["character_id"]: row["state_json"] for row in rows}
        if not set(invited).issubset(snapshots):
            raise OverlappingSleepError("All private decisions require persisted local residents.")
        current = {
            cid: CharacterState.model_validate_json(raw) for cid, raw in snapshots.items()
        }
        before = clock_audit.snapshot() if clock_audit is not None else None
        started_at = world.simulation_time
        sleepers: list[str] = []
        proposals: dict[str, ActionProposal] = {}
        for cid in invited:
            actor = current[cid]
            visible = sorted(
                item.object_id for item in world.objects.values()
                if item.location_id == actor.body.location_id
                and item.owner_character_id is None
                and item.properties.get("consumable_type") == "food"
                and type(item.properties.get("quantity")) is int
                and item.properties["quantity"] > 0
            )
            request = RecoveryRequest(
                actor_id=cid, location_id=actor.body.location_id,
                energy=actor.body.energy, hunger=actor.body.hunger,
                health=actor.body.health, local_day=day,
                visible_public_food_ids=visible,
            )
            choice = RecoveryChoice.model_validate(self.provider.decide(request))
            if choice.action == "eat":
                raise OverlappingSleepError(
                    "Public food decisions cannot be bundled into a sleep-only batch."
                )
            if choice.action == "sleep":
                sleepers.append(cid)
                proposals[cid] = ActionProposal(
                    action_id=str(uuid5(NAMESPACE_URL,
                        f"ace:recovery:{world.world_id}:{cid}:{day}")),
                    world_id=world.world_id, actor_character_id=cid,
                    action_type="sleep", parameters={},
                    rationale="Independently chose actual overlapping rest.",
                    proposed_at=started_at,
                )

        results = []
        events: list[WorldEvent] = []
        memories: list[MemoryEntry] = []
        duration = 0
        if sleepers:
            executions = {}
            for cid in sleepers:
                execution = self.executor.execute(
                    world.model_copy(deep=True), current[cid].model_copy(deep=True),
                    proposals[cid], world_characters=list(current.values()),
                    inventory_store=self.store,
                )
                if not execution.result.accepted or execution.event is None:
                    raise OverlappingSleepError(
                        f"Authoritative sleep validator rejected actor {cid}: {execution.result.reason}"
                    )
                if duration and duration != execution.duration_seconds:
                    raise OverlappingSleepError("Only equal-length independent sleep may overlap.")
                duration = execution.duration_seconds
                executions[cid] = execution
            completed_at = started_at + timedelta(seconds=duration)
            sleeping = set(sleepers)
            for cid, actor in current.items():
                age_before = actor.body.age_days
                stage = self.biology.advance(
                    actor.body, duration,
                    world.properties.get("life_stage_thresholds_days"),
                )
                if stage is not None:
                    events.append(WorldEvent(
                        world_id=world.world_id, event_type=EventType.LIFE_STAGE_CHANGED,
                        actor_character_id=cid, occurred_at=completed_at,
                        location_id=actor.body.location_id,
                        correlation_id=batch_id,
                        payload={
                            "previous_stage": stage[0], "new_stage": stage[1],
                            "age_days": actor.body.age_days,
                            "elapsed_seconds": duration,
                        },
                    ))
                adaptation = self.adaptation.advance(actor.body, duration)
                if adaptation is not None:
                    events.append(WorldEvent(
                        world_id=world.world_id,
                        event_type=EventType.PHYSICAL_ADAPTATION_UPDATED,
                        actor_character_id=cid, occurred_at=completed_at,
                        location_id=actor.body.location_id,
                        correlation_id=batch_id, payload=adaptation,
                    ))
                if cid in sleeping:
                    recovery = executions[cid].body_effects["energy_recovery"]
                    actor.body.energy = min(1.0, actor.body.energy + recovery)
                growth = self.development.advance(actor.body, age_before)
                if growth is not None:
                    events.append(WorldEvent(
                        world_id=world.world_id,
                        event_type=EventType.PHYSICAL_DEVELOPMENT_UPDATED,
                        actor_character_id=cid, occurred_at=completed_at,
                        location_id=actor.body.location_id,
                        correlation_id=batch_id, payload=growth,
                    ))
            for cid in sleepers:
                proposal = proposals[cid]
                execution = executions[cid]
                events.append(WorldEvent(
                    world_id=world.world_id, event_type=EventType.ACTION_PROPOSED,
                    actor_character_id=cid, occurred_at=started_at,
                    location_id=current[cid].body.location_id,
                    correlation_id=batch_id, payload=proposal.model_dump(mode="json"),
                ))
                events.append(execution.event)
                experience = MemoryEntry(
                    character_id=cid, source=MemorySource.EXPERIENCED,
                    content="I chose sleep and rested through one shared world interval.",
                    event_id=execution.event.event_id, occurred_at=completed_at,
                    recorded_at=completed_at,
                    tags=["action:sleep", "experience:overlapping-rest"],
                )
                current[cid].memory_ids.append(experience.memory_id)
                memories.append(experience)
                events.append(WorldEvent(
                    world_id=world.world_id, event_type=EventType.MEMORY_RECORDED,
                    actor_character_id=cid, occurred_at=completed_at,
                    location_id=current[cid].body.location_id,
                    correlation_id=batch_id,
                    payload={"memory_id": experience.memory_id, "source": experience.source.value},
                ))
                results.append(execution.result)

        settled = world.model_copy(deep=True)
        if duration:
            settled.simulation_time = started_at + timedelta(seconds=duration)
            settled.simulation_tick += 1
        self.store.commit_overlapping_sleep(
            settled, list(current.values()), events, memories, results,
            batch_id=batch_id, day=day, invited=invited, sleepers=sleepers,
            duration=duration, expected_world_json=world_row["state_json"],
            expected_characters=snapshots,
        )
        # Publish in-memory world state only after *all* actor results commit.
        world.simulation_time = settled.simulation_time
        world.simulation_tick = settled.simulation_tick
        if clock_audit is not None and duration:
            clock_audit.record_overlap(
                batch_id=batch_id, actors=set(sleepers), before=before,
                started_at=started_at, completed_at=world.simulation_time,
            )
        return RecoveryDay(
            slept=len(sleepers), ate=0,
            declined=len(invited)-len(sleepers), rejected=0,
        )

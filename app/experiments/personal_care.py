"""Bounded personal sustenance decisions using real finite local consumables.

Public reserves are explicitly initialized by the experiment. A resident can
choose at most one need-based consumption per calendar-day opportunity and only
when a physically present valid consumable remains. ACE's authoritative action
executor decrements supply and updates the individual's body transactionally.
"""
from typing import Protocol
from app.domain.models import ActionProposal, CharacterState, WorldState
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.engine import SimulationEngine


class Workplace(Protocol):
    worker_id: str
    manager_id: str


def attend_basic_needs(store: SQLiteStore, world: WorldState,
                       people: list[CharacterState],
                       workplaces: list[Workplace]) -> dict[str,int]:
    outcomes={"food_consumed":0,"water_consumed":0,"care_rejected":0,"care_skipped":0}
    people_by_id={p.character_id:p for p in people}
    ids=sorted({a for w in workplaces for a in (w.worker_id,w.manager_id)})
    engine=SimulationEngine(store)
    for person_id in ids:
        actor=people_by_id.get(person_id)
        if actor is None or actor.world_id!=world.world_id:
            continue
        need="water" if actor.body.thirst>=0.55 else ("food" if actor.body.hunger>=0.55 else None)
        if need is None:
            outcomes["care_skipped"]+=1
            continue
        candidates=sorted(
            (o for o in world.objects.values()
             if o.location_id==actor.body.location_id
             and o.properties.get("consumable_type")==need
             and type(o.properties.get("quantity")) in (int,float)
             and o.properties["quantity"]>=1),
            key=lambda item:item.object_id,
        )
        if not candidates:
            outcomes["care_skipped"]+=1
            continue
        proposal=ActionProposal(
            world_id=world.world_id,actor_character_id=actor.character_id,
            action_type="drink" if need=="water" else "eat",
            parameters={"object_id":candidates[0].object_id},
            rationale="Personal immediate need; consumes a real locally visible unit.",
            proposed_at=world.simulation_time,
        )
        step=engine.step(world,actor,proposal=proposal,world_characters=people)
        if step.result.accepted:
            outcomes["water_consumed" if need=="water" else "food_consumed"]+=1
        else:
            outcomes["care_rejected"]+=1
    return outcomes

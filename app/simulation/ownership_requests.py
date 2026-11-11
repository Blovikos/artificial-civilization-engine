"""Voluntary, co-located ownership requests between inhabitants.

This service records a request and lets the current owner explicitly accept or
decline it. Merely requesting an object never changes authoritative ownership.
"""
from app.domain.models import (
    CharacterState,
    EventType,
    MemoryEntry,
    MemorySource,
    OwnershipRequest,
    OwnershipRequestStatus,
    WorldEvent,
    WorldState,
    new_id,
)
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.social_reactions import SocialReactionEngine


class OwnershipRequestError(ValueError):
    """Raised when an ownership request cannot be created or resolved."""


class OwnershipRequestEngine:
    """Creates and resolves persistent requests without deciding for either party."""

    def request_object(
        self,
        world: WorldState,
        requester: CharacterState,
        owner: CharacterState,
        object_id: str,
        store: SQLiteStore,
        request_id: str | None = None,
    ) -> OwnershipRequest:
        if requester.character_id == owner.character_id:
            raise OwnershipRequestError("An inhabitant cannot request their own object.")
        if requester.world_id != world.world_id or owner.world_id != world.world_id:
            raise OwnershipRequestError("Both participants must belong to this world.")
        item = world.objects.get(object_id)
        if item is None or item.owner_character_id != owner.character_id:
            raise OwnershipRequestError("The specified character is not the object's current owner.")
        if (
            requester.body.location_id != owner.body.location_id
            or requester.body.location_id != item.location_id
        ):
            raise OwnershipRequestError("The requester, owner, and object must share a location.")
        if request_id is not None and store.load_ownership_request(request_id) is not None:
            raise OwnershipRequestError("This ownership request ID already exists.")

        working_world = world.model_copy(deep=True)
        working_requester = requester.model_copy(deep=True)
        working_owner = owner.model_copy(deep=True)
        request = OwnershipRequest(
            request_id=request_id or new_id(),
            world_id=world.world_id,
            object_id=object_id,
            requester_character_id=requester.character_id,
            owner_character_id=owner.character_id,
            created_at=world.simulation_time,
        )
        created_event = WorldEvent(
            world_id=world.world_id,
            event_type=EventType.OWNERSHIP_REQUEST_CREATED,
            occurred_at=world.simulation_time,
            actor_character_id=requester.character_id,
            location_id=requester.body.location_id,
            payload={
                "request_id": request.request_id,
                "object_id": object_id,
                "owner_character_id": owner.character_id,
            },
        )
        received_event = WorldEvent(
            world_id=world.world_id,
            event_type=EventType.OWNERSHIP_REQUEST_RECEIVED,
            occurred_at=world.simulation_time,
            actor_character_id=owner.character_id,
            location_id=owner.body.location_id,
            payload={
                "request_id": request.request_id,
                "object_id": object_id,
                "requester_character_id": requester.character_id,
            },
        )
        requester_memory = MemoryEntry(
            character_id=requester.character_id,
            source=MemorySource.EXPERIENCED,
            content=f"I asked {owner.name} to give me {item.name}.",
            event_id=created_event.event_id,
            occurred_at=world.simulation_time,
            recorded_at=world.simulation_time,
            tags=["social", "ownership_request", f"object:{object_id}"],
        )
        owner_memory = MemoryEntry(
            character_id=owner.character_id,
            source=MemorySource.REPORTED,
            source_character_id=requester.character_id,
            content=f"{requester.name} asked me to give them {item.name}.",
            event_id=received_event.event_id,
            occurred_at=world.simulation_time,
            recorded_at=world.simulation_time,
            tags=["social", "ownership_request", f"object:{object_id}"],
        )
        working_requester.memory_ids.append(requester_memory.memory_id)
        working_owner.memory_ids.append(owner_memory.memory_id)
        store.commit_ownership_request(
            request,
            working_world,
            [working_requester, working_owner],
            [requester_memory, owner_memory],
            [created_event, received_event],
        )
        requester.memory_ids = working_requester.memory_ids
        owner.memory_ids = working_owner.memory_ids
        return request

    def respond_to_request(
        self,
        world: WorldState,
        owner: CharacterState,
        requester: CharacterState,
        request_id: str,
        decision: str,
        store: SQLiteStore,
        note: str = "",
        reaction_engine: SocialReactionEngine | None = None,
    ) -> OwnershipRequest:
        if decision not in {"accept", "decline"}:
            raise OwnershipRequestError("Decision must be 'accept' or 'decline'.")
        request = store.load_ownership_request(request_id)
        if request is None or request.world_id != world.world_id:
            raise OwnershipRequestError("Ownership request does not exist in this world.")
        if request.status != OwnershipRequestStatus.PENDING:
            raise OwnershipRequestError("Ownership request has already been resolved.")
        if owner.character_id != request.owner_character_id:
            raise OwnershipRequestError("Only the addressed current owner can respond.")
        if requester.character_id != request.requester_character_id:
            raise OwnershipRequestError("Requester does not match the ownership request.")
        if owner.world_id != world.world_id or requester.world_id != world.world_id:
            raise OwnershipRequestError("Both participants must belong to this world.")
        item = world.objects.get(request.object_id)
        if item is None or item.owner_character_id != owner.character_id:
            raise OwnershipRequestError("The request is stale: the object is no longer owned by the recipient.")
        if (
            owner.body.location_id != requester.body.location_id
            or owner.body.location_id != item.location_id
        ):
            raise OwnershipRequestError("Both participants and the object must still share a location.")

        working_world = world.model_copy(deep=True)
        working_owner = owner.model_copy(deep=True)
        working_requester = requester.model_copy(deep=True)
        working_item = working_world.objects[request.object_id]
        resolved_at = world.simulation_time
        if decision == "accept":
            working_item.owner_character_id = requester.character_id
            request.status = OwnershipRequestStatus.ACCEPTED
            response_type = EventType.OWNERSHIP_REQUEST_ACCEPTED
            response_text = f"I agreed to give {working_item.name} to {requester.name}."
            requester_text = f"{owner.name} agreed to give me {working_item.name}."
        else:
            request.status = OwnershipRequestStatus.DECLINED
            response_type = EventType.OWNERSHIP_REQUEST_DECLINED
            response_text = f"I refused {requester.name}'s request for {working_item.name}."
            requester_text = f"{owner.name} refused my request for {working_item.name}."
        request.resolved_at = resolved_at
        request.response_note = note

        response_event = WorldEvent(
            world_id=world.world_id,
            event_type=response_type,
            occurred_at=resolved_at,
            actor_character_id=owner.character_id,
            location_id=owner.body.location_id,
            payload={
                "request_id": request.request_id,
                "object_id": request.object_id,
                "requester_character_id": requester.character_id,
                "decision": decision,
                "note": note,
            },
        )
        events = [response_event]
        if decision == "accept":
            events.append(WorldEvent(
                world_id=world.world_id,
                event_type=EventType.OBJECT_TRANSFERRED,
                occurred_at=resolved_at,
                actor_character_id=owner.character_id,
                location_id=owner.body.location_id,
                correlation_id=request.request_id,
                payload={
                    "object_id": request.object_id,
                    "from_character_id": owner.character_id,
                    "to_character_id": requester.character_id,
                    "ownership_request_id": request.request_id,
                },
            ))
        owner_memory = MemoryEntry(
            character_id=owner.character_id,
            source=MemorySource.EXPERIENCED,
            content=response_text,
            event_id=response_event.event_id,
            occurred_at=resolved_at,
            recorded_at=resolved_at,
            tags=["social", "ownership_request", f"object:{request.object_id}", f"decision:{decision}"],
        )
        requester_memory = MemoryEntry(
            character_id=requester.character_id,
            source=MemorySource.REPORTED,
            source_character_id=owner.character_id,
            content=requester_text,
            event_id=response_event.event_id,
            occurred_at=resolved_at,
            recorded_at=resolved_at,
            tags=["social", "ownership_request", f"object:{request.object_id}", f"decision:{decision}"],
        )
        working_owner.memory_ids.append(owner_memory.memory_id)
        working_requester.memory_ids.append(requester_memory.memory_id)
        memories = [owner_memory, requester_memory]

        if reaction_engine is not None:
            outcome = "accepted" if decision == "accept" else "declined"
            owner_reaction = reaction_engine.assess(
                working_owner, working_requester,
                event_id=response_event.event_id,
                request_id=request.request_id,
                outcome=outcome,
                object_name=working_item.name,
                memories=store.list_memories(owner.character_id) + [owner_memory],
            )
            requester_reaction = reaction_engine.assess(
                working_requester, working_owner,
                event_id=response_event.event_id,
                request_id=request.request_id,
                outcome=outcome,
                object_name=working_item.name,
                memories=store.list_memories(requester.character_id) + [requester_memory],
            )
            for subject, target, reaction in (
                (working_owner, working_requester, owner_reaction),
                (working_requester, working_owner, requester_reaction),
            ):
                reaction_event = WorldEvent(
                    world_id=world.world_id,
                    event_type=EventType.RELATIONSHIP_UPDATED,
                    occurred_at=resolved_at,
                    actor_character_id=subject.character_id,
                    location_id=subject.body.location_id,
                    correlation_id=request.request_id,
                    payload={
                        "target_character_id": target.character_id,
                        "request_id": request.request_id,
                        "outcome": outcome,
                        "familiarity_delta": reaction.familiarity_delta,
                        "trust_delta": reaction.trust_delta,
                        "affection_delta": reaction.affection_delta,
                        "respect_delta": reaction.respect_delta,
                    },
                )
                reaction_memory = MemoryEntry(
                    character_id=subject.character_id,
                    source=MemorySource.EXPERIENCED,
                    content=(
                        reaction.note
                        or f"My view of {target.name} was affected by how the ownership request ended."
                    ),
                    event_id=reaction_event.event_id,
                    occurred_at=resolved_at,
                    recorded_at=resolved_at,
                    tags=[
                        "social", "relationship_update", "ownership_request",
                        f"target:{target.character_id}", f"request:{request.request_id}",
                    ],
                )
                reaction_engine.apply(
                    subject, target.character_id, reaction,
                    event_id=reaction_event.event_id, occurred_at=resolved_at,
                )
                subject.memory_ids.append(reaction_memory.memory_id)
                memories.append(reaction_memory)
                events.append(reaction_event)

        store.commit_ownership_response(
            request,
            working_world,
            [working_owner, working_requester],
            memories,
            events,
        )
        world.objects = working_world.objects
        owner.memory_ids = working_owner.memory_ids
        requester.memory_ids = working_requester.memory_ids
        owner.relationships = working_owner.relationships
        requester.relationships = working_requester.relationships
        return request

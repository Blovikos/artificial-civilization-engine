"""Initial validated domain schemas for the ACE prototype.

These models describe data. They do not implement a complete psychology,
biology, or world simulation.
"""
from datetime import datetime, timezone
from enum import Enum
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def new_id() -> str:
    return str(uuid4())


class ACEModel(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_assignment=True)


class MemorySource(str, Enum):
    EXPERIENCED = "experienced"
    OBSERVED = "observed"
    REPORTED = "reported"
    INFERRED = "inferred"
    SYSTEM_RECORD = "system_record"


class GoalStatus(str, Enum):
    ACTIVE = "active"
    PAUSED = "paused"
    COMPLETED = "completed"
    ABANDONED = "abandoned"


class EventType(str, Enum):
    WORLD_CREATED = "world.created"
    WORLD_INTERVAL_ELAPSED = "world.interval_elapsed_v1"
    CHARACTER_CREATED = "character.created"
    OBSERVATION_RECORDED = "perception.observation_recorded"
    ACTION_PROPOSED = "action.proposed"
    ACTION_REJECTED = "action.rejected"
    ACTION_EXECUTED = "action.executed"
    MEMORY_RECORDED = "memory.recorded"
    GOAL_CREATED = "goal.created"
    GOAL_UPDATED = "goal.updated"
    GOAL_COMPLETED = "goal.completed"
    BELIEF_CREATED = "belief.created"
    BELIEF_UPDATED = "belief.updated"
    BELIEF_SUPERSEDED = "belief.superseded"
    MESSAGE_SENT = "social.message_sent"
    MESSAGE_DELIVERED = "social.message_delivered"
    LIFE_STAGE_CHANGED = "biology.life_stage_changed"
    PHYSICAL_DEVELOPMENT_UPDATED = "biology.physical_development_updated"
    PHYSICAL_ADAPTATION_UPDATED = "biology.physical_adaptation_updated"
    OBJECT_CLAIMED = "world.object_claimed"
    OBJECT_TRANSFERRED = "world.object_transferred"
    OWNERSHIP_REQUEST_CREATED = "social.ownership_request_created"
    OWNERSHIP_REQUEST_RECEIVED = "social.ownership_request_received"
    OWNERSHIP_REQUEST_ACCEPTED = "social.ownership_request_accepted"
    OWNERSHIP_REQUEST_DECLINED = "social.ownership_request_declined"
    RELATIONSHIP_UPDATED = "social.relationship_updated"
    SOCIAL_INTERACTION_RECORDED = "social.interaction_recorded"
    SOCIAL_CONFLICT_IDENTIFIED = "social.conflict_identified"
    SOCIAL_CONFLICT_UPDATED = "social.conflict_updated"
    SOCIAL_CONFLICT_RESOLVED = "social.conflict_resolved"
    SOCIAL_MOTIVATION_CREATED = "social.motivation_created"
    SOCIAL_MOTIVATION_UPDATED = "social.motivation_updated"
    SOCIAL_MOTIVATION_COMPLETED = "social.motivation_completed"
    SOCIAL_MOTIVATION_ABANDONED = "social.motivation_abandoned"
    ACTIVITY_COMPLETED = "activity.completed"
    ECONOMIC_ACCOUNT_CREATED = "economy.account_created"
    MARKET_OFFER_CREATED = "economy.market_offer_created"
    ECONOMIC_TRANSACTION_COMPLETED = "economy.transaction_completed"
    RESOURCE_STACK_CREATED = "inventory.stack_created"
    RESOURCE_STACK_CLAIMED = "inventory.stack_claimed"
    RESOURCE_STACK_TRANSFERRED = "inventory.stack_transferred"
    RESOURCE_OFFER_CREATED = "inventory.offer_created"
    RESOURCE_PURCHASE_COMPLETED = "inventory.purchase_completed"
    PRODUCTION_STARTED = "production.started"
    PRODUCTION_PROGRESS_UPDATED = "production.progress_updated"
    PRODUCTION_COMPLETED = "production.completed"
    PRODUCTION_CANCELLED = "production.cancelled"
    JOB_POSTED = "labor.job_posted"
    JOB_APPLICATION_SUBMITTED = "labor.application_submitted"
    JOB_APPLICATION_DECIDED = "labor.application_decided"
    EMPLOYMENT_STARTED = "labor.employment_started"
    EMPLOYMENT_TERMINATED = "labor.employment_terminated"
    JOB_VACANCY_REOPENED = "labor.job_vacancy_reopened"
    LABOR_ATTENDANCE_RECORDED = "labor.attendance_recorded"
    WORK_RECORDED = "labor.work_recorded"
    WAGE_PAID = "labor.wage_paid"
    WORK_SHIFT_SCHEDULED = "labor.shift_scheduled"
    WORK_SHIFT_STARTED = "labor.shift_started"
    WORK_SHIFT_MISSED = "labor.shift_missed"
    WORK_SHIFT_COMPLETED = "labor.shift_completed"
    WORK_SHIFT_CANCELLED = "labor.shift_cancelled"
    WORK_BREAK_RECORDED = "labor.break_recorded"
    ORGANIZATION_CREATED = "organization.created"
    ORGANIZATION_MEMBER_ADDED = "organization.member_added"
    ORGANIZATION_MEMBER_REMOVED = "organization.member_removed"
    ORGANIZATION_FACILITY_REGISTERED = "organization.facility_registered"
    ORGANIZATION_RESOURCE_ISSUED = "organization.resource_issued"
    ORGANIZATION_PRODUCTION_STARTED = "organization.production_started"
    ORGANIZATION_LABOR_CONTRIBUTED = "organization.labor_contributed"
    ORGANIZATION_PRODUCTION_COMPLETED = "organization.production_completed"
    ORGANIZATION_PRODUCTION_CANCELLED = "organization.production_cancelled"
    NATURAL_RESOURCE_REGENERATED = "natural_resource.regenerated"
    NATURAL_RESOURCE_HARVESTED = "natural_resource.harvested"
    ENTERPRISE_OFFER_POSTED = "enterprise.offer_posted"
    ENTERPRISE_OFFER_CANCELLED = "enterprise.offer_cancelled"
    ENTERPRISE_OFFER_REPRICED = "enterprise.offer_repriced"
    ENTERPRISE_SALE_COMPLETED = "enterprise.sale_completed"
    ENTERPRISE_EXPENSE_PAID = "enterprise.expense_paid"
    ENTERPRISE_STATUS_CHANGED = "enterprise.status_changed"
    ENTERPRISE_PRODUCTION_POLICY_CHANGED = "enterprise.production_policy_changed"
    ORGANIZATION_SHIPMENT_DISPATCHED = "organization.shipment_dispatched"
    ORGANIZATION_SHIPMENT_DELIVERED = "organization.shipment_delivered"
    FREIGHT_OFFERED = "freight.offered"
    FREIGHT_FUNDED = "freight.funded"
    FREIGHT_DISPATCHED = "freight.dispatched"
    FREIGHT_DELIVERED = "freight.delivered"
    FREIGHT_CANCELLED = "freight.cancelled"
    FREIGHT_DEFAULTED = "freight.defaulted"
    ENTERPRISE_LOAN_OFFERED = "enterprise.loan_offered"
    ENTERPRISE_LOAN_ACCEPTED = "enterprise.loan_accepted"
    ENTERPRISE_LOAN_REPAID = "enterprise.loan_repaid"
    ENTERPRISE_LOAN_DEFAULTED = "enterprise.loan_defaulted"
    ENTERPRISE_LOAN_CANCELLED = "enterprise.loan_cancelled"


class Location(ACEModel):
    location_id: str = Field(default_factory=new_id)
    name: str
    description: str = ""
    properties: dict[str, Any] = Field(default_factory=dict)


class WorldObject(ACEModel):
    object_id: str = Field(default_factory=new_id)
    name: str
    description: str = ""
    location_id: str
    owner_character_id: str | None = None
    properties: dict[str, Any] = Field(default_factory=dict)


class OwnershipRequestStatus(str, Enum):
    PENDING = "pending"
    ACCEPTED = "accepted"
    DECLINED = "declined"


class OwnershipRequest(ACEModel):
    """A co-located request for the current owner to voluntarily transfer an object."""

    request_id: str = Field(default_factory=new_id)
    world_id: str
    object_id: str
    requester_character_id: str
    owner_character_id: str
    status: OwnershipRequestStatus = OwnershipRequestStatus.PENDING
    created_at: datetime = Field(default_factory=utc_now)
    resolved_at: datetime | None = None
    response_note: str = ""


class SocialConflictStatus(str, Enum):
    ACTIVE = "active"
    RESOLVED = "resolved"
    ABANDONED = "abandoned"


class ConflictResolutionState(str, Enum):
    UNAWARE = "unaware"
    ONGOING = "ongoing"
    RESOLVED = "resolved"
    WITHDRAWN = "withdrawn"


class ConflictPerspective(ACEModel):
    """One participant's private, evolving interpretation of a shared conflict."""

    participant_character_id: str
    perceives_conflict: bool
    perceived_severity: float = Field(default=0.0, ge=0.0, le=1.0)
    tension: float = Field(default=0.0, ge=0.0, le=1.0)
    resolution_state: ConflictResolutionState = ConflictResolutionState.UNAWARE
    stance: str = Field(default="", max_length=500)
    private_note: str = Field(default="", max_length=500)

    @model_validator(mode="after")
    def validate_perception_state(self):
        if not self.perceives_conflict and self.tension != 0.0:
            raise ValueError("A participant who does not perceive conflict must have zero tension.")
        if self.perceives_conflict and self.resolution_state == ConflictResolutionState.UNAWARE:
            self.resolution_state = ConflictResolutionState.ONGOING
        return self


class SocialConflict(ACEModel):
    """A conflict episode identified by at least one participant."""

    conflict_id: str = Field(default_factory=new_id)
    world_id: str
    participant_ids: list[str] = Field(min_length=2)
    trigger_event_id: str
    interaction_id: str
    interaction_kind: str
    topic: str = Field(default="", max_length=300)
    status: SocialConflictStatus = SocialConflictStatus.ACTIVE
    perspectives: dict[str, ConflictPerspective]
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)
    resolved_at: datetime | None = None

    @model_validator(mode="after")
    def validate_participants_and_perspectives(self):
        if len(self.participant_ids) != len(set(self.participant_ids)):
            raise ValueError("Conflict participant IDs must be unique.")
        if set(self.perspectives) != set(self.participant_ids):
            raise ValueError("Conflict perspectives must match participants exactly.")
        for participant_id, perspective in self.perspectives.items():
            if perspective.participant_character_id != participant_id:
                raise ValueError("Conflict perspective key and participant ID must match.")
        return self

class WorldState(ACEModel):
    world_id: str = Field(default_factory=new_id)
    name: str
    simulation_time: datetime = Field(default_factory=utc_now)
    simulation_tick: int = Field(default=0, ge=0)
    tick_duration_seconds: int = Field(default=60, ge=1)
    locations: dict[str, Location] = Field(default_factory=dict)
    objects: dict[str, WorldObject] = Field(default_factory=dict)
    properties: dict[str, Any] = Field(default_factory=dict)
    schema_version: int = 1


class PhysicalDevelopmentProfile(ACEModel):
    """Individualized, configurable growth endpoints for the experimental model."""

    birth_height_cm: float = Field(default=50.0, gt=0, le=100)
    adult_height_cm: float = Field(default=170.0, gt=0, le=250)
    birth_weight_kg: float = Field(default=3.3, gt=0, le=20)
    adult_weight_kg: float = Field(default=65.0, gt=0, le=300)
    growth_end_age_days: float = Field(default=18 * 365, gt=0)

    @model_validator(mode="after")
    def validate_growth_endpoints(self):
        if self.adult_height_cm <= self.birth_height_cm:
            raise ValueError("adult_height_cm must exceed birth_height_cm.")
        if self.adult_weight_kg <= self.birth_weight_kg:
            raise ValueError("adult_weight_kg must exceed birth_weight_kg.")
        return self


class PhysicalConditionState(ACEModel):
    """Explicit body-composition, baseline-capacity, and exercise adaptation state."""

    skeletal_muscle_mass_kg: float = Field(gt=0, le=250)
    fat_mass_kg: float = Field(ge=0, le=300)
    strength_capacity: float = Field(default=0.5, ge=0.0, le=1.0)
    endurance_capacity: float = Field(default=0.5, ge=0.0, le=1.0)
    acute_fatigue: float = Field(default=0.0, ge=0.0, le=1.0)
    pending_strength_stimulus: float = Field(default=0.0, ge=0.0, le=1000.0)
    pending_endurance_stimulus: float = Field(default=0.0, ge=0.0, le=1000.0)


class BodyState(ACEModel):
    age_days: float = Field(default=18 * 365, ge=0)
    life_stage: str | None = None
    height_cm: float | None = Field(default=None, gt=0, le=300)
    weight_kg: float | None = Field(default=None, gt=0, le=500)
    physical_development: PhysicalDevelopmentProfile | None = None
    physical_condition: PhysicalConditionState | None = None
    health: float = Field(default=1.0, ge=0.0, le=1.0)
    energy: float = Field(default=1.0, ge=0.0, le=1.0)
    hunger: float = Field(default=0.0, ge=0.0, le=1.0)
    thirst: float = Field(default=0.0, ge=0.0, le=1.0)
    location_id: str

    @model_validator(mode="after")
    def validate_body_composition(self):
        if self.physical_condition is not None:
            if self.weight_kg is None:
                raise ValueError("weight_kg is required when physical_condition is set.")
            composition_mass = (
                self.physical_condition.skeletal_muscle_mass_kg
                + self.physical_condition.fat_mass_kg
            )
            if composition_mass > self.weight_kg + 1e-9:
                raise ValueError("Skeletal muscle and fat mass cannot exceed total body mass.")
        return self


class CognitiveState(ACEModel):
    attention: float = Field(default=0.5, ge=0.0, le=1.0)
    stress: float = Field(default=0.0, ge=0.0, le=1.0)
    current_emotion: str | None = None


class Belief(ACEModel):
    belief_id: str = Field(default_factory=new_id)
    statement: str
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)
    source_memory_ids: list[str] = Field(default_factory=list)
    formed_at: datetime = Field(default_factory=utc_now)
    last_updated_at: datetime = Field(default_factory=utc_now)
    evidence_count: int = Field(default=0, ge=0)
    # Structured proposition fields allow revision without parsing prose.
    subject_id: str | None = None
    predicate: str | None = None
    object_value: str | None = None
    is_current: bool = True
    superseded_by_belief_id: str | None = None


class Goal(ACEModel):
    goal_id: str = Field(default_factory=new_id)
    description: str
    status: GoalStatus = GoalStatus.ACTIVE
    priority: float = Field(default=0.5, ge=0.0, le=1.0)
    created_at: datetime = Field(default_factory=utc_now)
    target_conditions: dict[str, Any] = Field(default_factory=dict)
    category: str = "general"
    source: str = "self_generated"
    reason: str = ""
    updated_at: datetime = Field(default_factory=utc_now)


class Relationship(ACEModel):
    """One directional view: subject's perception of the target."""
    target_character_id: str
    familiarity: float = Field(default=0.0, ge=0.0, le=1.0)
    trust: float = Field(default=0.0, ge=0.0, le=1.0)
    affection: float = Field(default=0.0, ge=0.0, le=1.0)
    respect: float = Field(default=0.0, ge=0.0, le=1.0)
    notes: str = ""
    testimony_count: int = Field(default=0, ge=0)
    verified_testimonies: int = Field(default=0, ge=0)
    disproved_testimonies: int = Field(default=0, ge=0)
    evaluated_testimony_ids: list[str] = Field(default_factory=list)
    first_interaction_at: datetime | None = None
    last_interaction_at: datetime | None = None
    initiated_interaction_count: int = Field(default=0, ge=0)
    received_interaction_count: int = Field(default=0, ge=0)


class MemoryEntry(ACEModel):
    memory_id: str = Field(default_factory=new_id)
    character_id: str
    source: MemorySource
    content: str
    event_id: str | None = None
    source_character_id: str | None = None
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    occurred_at: datetime = Field(default_factory=utc_now)
    recorded_at: datetime = Field(default_factory=utc_now)
    tags: list[str] = Field(default_factory=list)


class SocialMotivationStatus(str, Enum):
    ACTIVE = "active"
    COMPLETED = "completed"
    ABANDONED = "abandoned"


class SocialMotivation(ACEModel):
    """A character's own evolving social intention, not a mandatory need."""

    motivation_id: str = Field(default_factory=new_id)
    kind: str = Field(min_length=1, max_length=64)
    target_character_id: str | None = None
    description: str = Field(min_length=1, max_length=500)
    reason: str = Field(default="", max_length=500)
    intensity: float = Field(default=0.5, ge=0.0, le=1.0)
    status: SocialMotivationStatus = SocialMotivationStatus.ACTIVE
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

class CharacterState(ACEModel):
    character_id: str = Field(default_factory=new_id)
    world_id: str
    name: str
    created_at: datetime = Field(default_factory=utc_now)
    body: BodyState
    cognition: CognitiveState = Field(default_factory=CognitiveState)
    beliefs: list[Belief] = Field(default_factory=list)
    goals: list[Goal] = Field(default_factory=list)
    social_motivations: list[SocialMotivation] = Field(default_factory=list)
    relationships: dict[str, Relationship] = Field(default_factory=dict)
    memory_ids: list[str] = Field(default_factory=list)
    # The inhabitant's learned map; it is intentionally separate from WorldState.
    known_location_ids: list[str] = Field(default_factory=list)
    known_exits: dict[str, list[str]] = Field(default_factory=dict)
    traits: dict[str, float] = Field(default_factory=dict)
    skills: dict[str, float] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_skills(self):
        if any(not key.strip() or not 0.0 <= value <= 1.0 for key, value in self.skills.items()):
            raise ValueError("Skill names must be non-empty and skill levels must be between 0 and 1.")
        return self


class WorldEvent(ACEModel):
    event_id: str = Field(default_factory=new_id)
    world_id: str
    event_type: EventType
    occurred_at: datetime = Field(default_factory=utc_now)
    actor_character_id: str | None = None
    location_id: str | None = None
    payload: dict[str, Any] = Field(default_factory=dict)
    correlation_id: str | None = None


class Observation(ACEModel):
    observation_id: str = Field(default_factory=new_id)
    world_id: str
    character_id: str
    location_id: str
    location_name: str
    location_description: str = ""
    visible_object_ids: list[str] = Field(default_factory=list)
    visible_object_descriptions: list[str] = Field(default_factory=list)
    # Ownership is exposed only for objects physically visible to this inhabitant.
    visible_object_owners: dict[str, str | None] = Field(default_factory=dict)
    visible_exit_ids: list[str] = Field(default_factory=list)
    observed_at: datetime = Field(default_factory=utc_now)


class SocialMessage(ACEModel):
    """A direct message delivered between inhabitants in the same location."""
    message_id: str = Field(default_factory=new_id)
    world_id: str
    sender_character_id: str
    recipient_character_id: str
    location_id: str
    content: str = Field(min_length=1, max_length=4000)
    sent_at: datetime = Field(default_factory=utc_now)
    delivered_at: datetime = Field(default_factory=utc_now)
    conversation_id: str | None = None
    turn_number: int | None = Field(default=None, ge=1)


class ConversationSession(ACEModel):
    conversation_id: str = Field(default_factory=new_id)
    world_id: str
    location_id: str
    participant_ids: list[str] = Field(min_length=2)
    started_at: datetime = Field(default_factory=utc_now)
    last_activity_at: datetime = Field(default_factory=utc_now)
    turn_count: int = Field(default=0, ge=0)
    is_active: bool = True


class ActionProposal(ACEModel):
    action_id: str = Field(default_factory=new_id)
    world_id: str
    actor_character_id: str
    action_type: str
    parameters: dict[str, Any] = Field(default_factory=dict)
    rationale: str = ""
    proposed_at: datetime = Field(default_factory=utc_now)


class ActionResult(ACEModel):
    action_id: str
    accepted: bool
    reason: str
    failure_code: str | None = None
    resulting_event_ids: list[str] = Field(default_factory=list)
    completed_at: datetime = Field(default_factory=utc_now)

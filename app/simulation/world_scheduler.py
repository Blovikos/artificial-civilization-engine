"""Deterministic world-level dispatch for inhabitant actions and social checks."""
from dataclasses import dataclass, field

from app.domain.models import CharacterState, WorldState
from app.simulation.engine import SimulationEngine, SimulationStep
from app.simulation.social_scheduler import SocialScheduleResult, SocialScheduler
from app.simulation.social_mobility import SocialMobilityResult, SocialMobilityScheduler
from app.simulation.daily_activities import DailyActivityResult, DailyActivityScheduler
from app.simulation.ownership_response import (
    OwnershipResponseScheduleResult,
    OwnershipResponseScheduler,
)
from app.simulation.production import ProductionEngine, ProductionOrder
from app.simulation.autonomous_labor import AutonomousLaborScheduler, LaborScheduleResult
from app.simulation.enterprise_scheduler import AutonomousEnterpriseScheduler, EnterpriseScheduleResult
from app.simulation.supply_chain import SupplyChainEngine
from app.domain.supply_chain import OrganizationShipment
from app.domain.freight import FreightAgreement
from app.simulation.freight import FreightEngine
from app.simulation.finance import EnterpriseFinanceEngine
from app.domain.finance import EnterpriseLoan


@dataclass(frozen=True)
class WorldTickResult:
    acting_character_id: str
    step: SimulationStep
    social_results: list[SocialScheduleResult]
    ownership_response_results: list[OwnershipResponseScheduleResult] = field(default_factory=list)
    social_mobility_results: list[SocialMobilityResult] = field(default_factory=list)
    daily_activity_results: list[DailyActivityResult] = field(default_factory=list)
    production_results: list[ProductionOrder] = field(default_factory=list)
    labor_results: list[LaborScheduleResult] = field(default_factory=list)
    enterprise_results: list[EnterpriseScheduleResult] = field(default_factory=list)
    shipment_results: list[OrganizationShipment] = field(default_factory=list)
    freight_results: list[FreightAgreement] = field(default_factory=list)
    loan_results: list[EnterpriseLoan] = field(default_factory=list)


class WorldSimulationScheduler:
    """Runs one inhabitant action per world tick in stable round-robin order."""

    def __init__(
        self,
        engine: SimulationEngine,
        social_scheduler: SocialScheduler | None = None,
        ownership_response_scheduler: OwnershipResponseScheduler | None = None,
        social_mobility_scheduler: SocialMobilityScheduler | None = None,
        daily_activity_scheduler: DailyActivityScheduler | None = None,
        production_engine: ProductionEngine | None = None,
        labor_scheduler: AutonomousLaborScheduler | None = None,
        enterprise_scheduler: AutonomousEnterpriseScheduler | None = None,
        supply_chain_engine: SupplyChainEngine | None = None,
        freight_engine: FreightEngine | None = None,
        finance_engine: EnterpriseFinanceEngine | None = None,
        quiet_interval_engine=None,
    ):
        self.engine = engine
        self.social_scheduler = social_scheduler
        self.ownership_response_scheduler = ownership_response_scheduler
        self.social_mobility_scheduler = social_mobility_scheduler
        self.daily_activity_scheduler = daily_activity_scheduler
        self.production_engine = production_engine
        self.labor_scheduler = labor_scheduler
        self.enterprise_scheduler = enterprise_scheduler
        self.supply_chain_engine = supply_chain_engine
        self.freight_engine = freight_engine
        self.finance_engine = finance_engine
        # Opt-in Research v3 only. Existing action dispatch remains unchanged.
        self.quiet_interval_engine = quiet_interval_engine
        if labor_scheduler is not None:
            labor_scheduler.simulation_engine = engine
            engine.employment_engine = labor_scheduler.employment
            engine.shift_engine = labor_scheduler.shift_engine
        self._next_character_id_by_world: dict[str, str | None] = {}
        self._loaded_world_ids: set[str] = set()

    def run_quiet_interval(self, request, world: WorldState, characters: list[CharacterState]):
        """Trusted scheduler dispatch after no eligible action and no event due.

        The injected Core coordinator rechecks that claim inside BEGIN IMMEDIATE.
        This cannot turn a resident's voluntary refusal into a rejected action.
        """
        if "core_resident_activity_lifecycle_v1" in world.properties:
            raise ValueError("B lifecycle cannot use legacy quiet interval coordinator.")
        if self.quiet_interval_engine is None:
            raise ValueError("Opt-in causal idle-time coordinator is not configured.")
        if self.quiet_interval_engine.engine.store is not self.engine.store:
            raise ValueError("Quiet interval and action dispatch must share one SQLiteStore.")
        return self.quiet_interval_engine.commit(request, world, characters)

    def run_due_events(self, world: WorldState, characters: list[CharacterState]):
        """Event-first zero-second recovery, also safe after SQLite restart."""
        if "core_resident_activity_lifecycle_v1" in world.properties:
            raise ValueError("B lifecycle cannot use legacy due-event coordinator.")
        if self.quiet_interval_engine is None:
            raise ValueError("Opt-in causal event coordinator is not configured.")
        if self.quiet_interval_engine.engine.store is not self.engine.store:
            raise ValueError("Due drain and action dispatch must share one SQLiteStore.")
        return self.quiet_interval_engine.drain_due_at_head(world, characters)

    def run_tick(self, world: WorldState, characters: list[CharacterState]) -> WorldTickResult:
        # Existing domain runners commit after the actor step in separate SQLite
        # transactions. Never attach them to opted-in v3; use the Core-owned
        # transactional domain-time adapter instead.
        if world.properties.get("research_v3_core_idle_v1") is True and any(
            service is not None for service in (
                self.social_scheduler, self.ownership_response_scheduler,
                self.social_mobility_scheduler, self.daily_activity_scheduler,
                self.production_engine, self.labor_scheduler,
                self.enterprise_scheduler, self.supply_chain_engine,
                self.freight_engine, self.finance_engine,
            )
        ):
            raise ValueError("Opt-in v3 forbids legacy post-commit domain schedulers.")
        if "core_resident_activity_lifecycle_v1" in world.properties:
            raise ValueError("B lifecycle requires exclusive Core dispatcher, not run_tick.")
        if not characters:
            raise ValueError("A world tick requires at least one character.")
        ids = [item.character_id for item in characters]
        if len(ids) != len(set(ids)):
            raise ValueError("World character IDs must be unique.")
        if any(item.world_id != world.world_id for item in characters):
            raise ValueError("All characters must belong to the supplied world.")
        ordered = sorted(characters, key=lambda item: item.character_id)
        if world.world_id not in self._loaded_world_ids:
            self._next_character_id_by_world[world.world_id] = self.engine.store.load_scheduler_cursor(world.world_id)
            self._loaded_world_ids.add(world.world_id)
        next_character_id = self._next_character_id_by_world[world.world_id]
        if next_character_id not in ids:
            actor = ordered[0]
        else:
            index = next(i for i, item in enumerate(ordered) if item.character_id == next_character_id)
            actor = ordered[index]
        next_cursor = ordered[(ordered.index(actor) + 1) % len(ordered)].character_id
        previous_simulation_time = world.simulation_time
        step = self.engine.step(
            world, actor, world_characters=characters,
            scheduler_next_character_id=next_cursor,
        )
        self._next_character_id_by_world[world.world_id] = next_cursor
        social = self.social_scheduler.run_cycle(characters, world.simulation_time) if self.social_scheduler else []
        ownership_responses = (
            self.ownership_response_scheduler.run_cycle(world, characters)
            if self.ownership_response_scheduler else []
        )
        mobility = (
            self.social_mobility_scheduler.run_cycle(world, characters)
            if self.social_mobility_scheduler else []
        )
        daily_activities = (
            self.daily_activity_scheduler.run_cycle(world, characters)
            if self.daily_activity_scheduler else []
        )
        labor_results = (
            self.labor_scheduler.run_cycle(world, characters)
            if self.labor_scheduler else []
        )
        production_results = []
        if self.production_engine is not None:
            elapsed_seconds = int((world.simulation_time - previous_simulation_time).total_seconds())
            if elapsed_seconds > 0:
                production_results = self.production_engine.advance_world(
                    world.world_id, elapsed_seconds, world.simulation_time,
                    f"world-tick:{world.simulation_tick}",
                )
        enterprise_results = (self.enterprise_scheduler.run_cycle(world, characters)
                              if self.enterprise_scheduler else [])
        shipment_results = (self.supply_chain_engine.advance_world(world.world_id, world.simulation_time)
                            if self.supply_chain_engine else [])
        freight_results = (self.freight_engine.advance_world(world.world_id, world.simulation_time)
                           if self.freight_engine else [])
        loan_results = (self.finance_engine.advance_world(world.world_id, world.simulation_time)
                        if self.finance_engine else [])
        return WorldTickResult(
            actor.character_id, step, social, ownership_responses, mobility,
            daily_activities, production_results, labor_results, enterprise_results,
            shipment_results, freight_results, loan_results
        )

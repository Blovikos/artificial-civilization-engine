"""Deterministic assessment of explicitly modeled physical capacities."""
from dataclasses import dataclass

from app.domain.models import BodyState


@dataclass(frozen=True)
class PhysicalCapabilityAssessment:
    skeletal_muscle_mass_kg: float
    fat_mass_kg: float
    strength_capacity: float
    endurance_capacity: float
    effective_strength: float
    effective_endurance: float


class PhysicalConditionEngine:
    """Assesses current capability without inventing missing body measurements.

    Capacity values are normalized model parameters, not measured Newtons,
    VO2 max, or validated human-performance predictions.
    """

    def assess(self, body: BodyState) -> PhysicalCapabilityAssessment | None:
        condition = body.physical_condition
        if condition is None:
            return None

        # Health and available energy constrain current performance. Hunger
        # and thirst add a modest acute penalty; they do not alter baseline
        # muscle/fat measurements or long-term capacity.
        acute_condition = max(
            0.0,
            1.0 - 0.5 * max(body.hunger, body.thirst),
        )
        health_factor = body.health
        energy_factor = 0.35 + 0.65 * body.energy
        current_factor = health_factor * energy_factor * acute_condition

        return PhysicalCapabilityAssessment(
            skeletal_muscle_mass_kg=condition.skeletal_muscle_mass_kg,
            fat_mass_kg=condition.fat_mass_kg,
            strength_capacity=condition.strength_capacity,
            endurance_capacity=condition.endurance_capacity,
            effective_strength=condition.strength_capacity * current_factor,
            effective_endurance=condition.endurance_capacity * current_factor,
        )

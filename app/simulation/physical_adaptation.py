"""Coarse, deterministic exercise load, fatigue, recovery, and adaptation.

The parameters are simulation tuning constants, not validated human physiology.
"""
from dataclasses import dataclass
from math import exp, isfinite, sqrt

from app.domain.models import BodyState


@dataclass(frozen=True)
class PhysicalAdaptationRates:
    fatigue_per_exertion_hour: float = 0.25
    fatigue_recovery_per_hour: float = 0.12
    stimulus_conversion_per_recovery_hour: float = 0.04
    strength_capacity_per_stimulus: float = 0.01
    endurance_capacity_per_stimulus: float = 0.012
    muscle_mass_kg_per_stimulus: float = 0.015


class PhysicalAdaptationEngine:
    """Tracks explicit exercise exposure and gradual recovery-linked adaptation."""

    def __init__(self, rates: PhysicalAdaptationRates | None = None):
        self.rates = rates or PhysicalAdaptationRates()
        for name, value in vars(self.rates).items():
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value) or value < 0:
                raise ValueError(f"{name} must be a non-negative number.")

    def advance(self, body: BodyState, duration_seconds: int) -> dict | None:
        """Recover fatigue and convert a fraction of pending training stimulus."""
        if isinstance(duration_seconds, bool) or not isinstance(duration_seconds, int) or duration_seconds < 0:
            raise ValueError("duration_seconds must be a non-negative integer.")
        condition = body.physical_condition
        if condition is None or duration_seconds == 0:
            return None

        hours = duration_seconds / 3600
        previous = {
            "skeletal_muscle_mass_kg": condition.skeletal_muscle_mass_kg,
            "strength_capacity": condition.strength_capacity,
            "endurance_capacity": condition.endurance_capacity,
        }
        condition.acute_fatigue *= exp(-self.rates.fatigue_recovery_per_hour * hours)

        recovery_fraction = (
            1.0 - exp(-self.rates.stimulus_conversion_per_recovery_hour * hours)
        ) * max(0.0, 1.0 - condition.acute_fatigue)
        strength_converted = condition.pending_strength_stimulus * recovery_fraction
        endurance_converted = condition.pending_endurance_stimulus * recovery_fraction
        condition.pending_strength_stimulus = max(
            0.0, condition.pending_strength_stimulus - strength_converted
        )
        condition.pending_endurance_stimulus = max(
            0.0, condition.pending_endurance_stimulus - endurance_converted
        )

        condition.strength_capacity = min(
            1.0,
            condition.strength_capacity
            + strength_converted * self.rates.strength_capacity_per_stimulus,
        )
        condition.endurance_capacity = min(
            1.0,
            condition.endurance_capacity
            + endurance_converted * self.rates.endurance_capacity_per_stimulus,
        )

        muscle_gain = strength_converted * self.rates.muscle_mass_kg_per_stimulus
        if body.weight_kg is not None:
            available_mass = max(
                0.0,
                body.weight_kg
                - condition.skeletal_muscle_mass_kg
                - condition.fat_mass_kg,
            )
            muscle_gain = min(muscle_gain, available_mass)
            condition.skeletal_muscle_mass_kg += muscle_gain

        changed = {
            key: {
                "before": previous[key],
                "after": getattr(condition, key),
            }
            for key in previous
            if round(previous[key], 5) != round(getattr(condition, key), 5)
        }
        if not changed:
            return None
        return {
            "adaptation": changed,
            "strength_stimulus_converted": strength_converted,
            "endurance_stimulus_converted": endurance_converted,
            "remaining_strength_stimulus": condition.pending_strength_stimulus,
            "remaining_endurance_stimulus": condition.pending_endurance_stimulus,
        }

    def record_labor(self, body: BodyState, intensity: float, duration_seconds: int) -> tuple[float, dict | None]:
        """Apply coarse occupational fatigue without treating labor as training."""
        if isinstance(intensity, bool) or not isinstance(intensity, (int, float)) or not 0 <= intensity <= 1:
            raise ValueError("Labor intensity must be between 0 and 1.")
        if isinstance(duration_seconds, bool) or not isinstance(duration_seconds, int) or duration_seconds < 1:
            raise ValueError("Labor duration must be a positive integer.")
        hours = duration_seconds / 3600
        energy_cost = min(0.5, float(intensity) * hours * 0.12)
        condition = body.physical_condition
        if condition is None or intensity == 0:
            return energy_cost, None
        previous = condition.acute_fatigue
        condition.acute_fatigue = min(
            1.0,
            condition.acute_fatigue
            + float(intensity) * sqrt(hours) * self.rates.fatigue_per_exertion_hour,
        )
        if round(previous, 6) == round(condition.acute_fatigue, 6):
            return energy_cost, None
        return energy_cost, {
            "labor_fatigue_before": previous,
            "labor_fatigue_after": condition.acute_fatigue,
            "intensity": float(intensity),
            "duration_seconds": duration_seconds,
        }

    def record_exercise(
        self,
        body: BodyState,
        exercise_type: str,
        intensity: float,
        duration_seconds: int,
    ) -> float:
        """Record a completed session and return its normalized energy cost."""
        condition = body.physical_condition
        if condition is None:
            raise ValueError("Physical condition is required to record exercise.")
        if exercise_type not in {"strength", "endurance"}:
            raise ValueError("exercise_type must be 'strength' or 'endurance'.")
        if isinstance(intensity, bool) or not isinstance(intensity, (int, float)) or not 0 < intensity <= 1:
            raise ValueError("intensity must be greater than 0 and at most 1.")
        if isinstance(duration_seconds, bool) or not isinstance(duration_seconds, int) or not 1 <= duration_seconds <= 6 * 3600:
            raise ValueError("duration_seconds must be an integer from 1 second to 6 hours.")

        hours = duration_seconds / 3600
        stimulus = float(intensity) * hours
        if exercise_type == "strength":
            condition.pending_strength_stimulus = min(
                1000.0, condition.pending_strength_stimulus + stimulus
            )
        else:
            condition.pending_endurance_stimulus = min(
                1000.0, condition.pending_endurance_stimulus + stimulus
            )

        fatigue_gain = (
            float(intensity)
            * sqrt(hours)
            * self.rates.fatigue_per_exertion_hour
        )
        condition.acute_fatigue = min(1.0, condition.acute_fatigue + fatigue_gain)
        return min(0.5, float(intensity) * hours * 0.15)

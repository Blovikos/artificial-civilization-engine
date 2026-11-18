"""Opt-in, partition-stable passive physical time (ACE Biology #181).

Not wired into the legacy SimulationEngine. Core #178 must select the contract
explicitly, persist the per-actor carry, and settle one shared interval in its
single authoritative writer. Coefficients are the unchanged legacy constants.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import exp, expm1
from typing import Literal, Mapping

from pydantic import BaseModel, Field

from app.domain.models import BodyState
from app.simulation.biology import BiologicalEngine
from app.simulation.needs import NeedsEngine, NeedsRates
from app.simulation.physical_adaptation import PhysicalAdaptationRates


PHYSICAL_TIME_CONTRACT_V1 = "biology.physical_time.v1"


class PhysicalTimeCarryV1(BaseModel):
    """Required additive actor-local checkpoint, stored only by opted-in worlds.

    Unrealized muscle mass is a finite *debt of already converted stimulus*,
    NOT extra food, mass, energy or unconverted training. It can materialize only
    as previously unavailable body-mass capacity becomes available.
    """

    contract_version: Literal["biology.physical_time.v1"] = PHYSICAL_TIME_CONTRACT_V1
    deferred_muscle_gain_kg: float = Field(default=0.0, ge=0.0, le=500.0, allow_inf_nan=False)


@dataclass(frozen=True)
class PhysicalTimeAdvanceV1:
    contract_version: str
    elapsed_seconds: int
    stage_change: tuple[str, str] | None
    development: dict | None
    adaptation: dict | None


def _progress(age: float, end: float) -> float:
    fraction = max(0.0, min(1.0, age / end))
    return fraction * fraction * (3.0 - 2.0 * fraction)


def _piecewise_growth_integral(
    age_days: float, duration_days: float, growth_end_days: float,
    hunger: float, thirst: float, health: float, needs: NeedsRates,
) -> float:
    """Exact integral of smoothstep age derivative times continuous nutrition.

    During an interval, hunger/thirst increase linearly and clamp at 1.
    Split at saturation, max(hunger, thirst) crossings, and growth end; on
    each segment the nutritional multiplier is linear in elapsed days.
    This is analytic integration, not endpoint sampling or timestep fitting.
    """
    if duration_days <= 0 or age_days >= growth_end_days or health <= 0:
        return 0.0
    end = min(duration_days, growth_end_days - age_days)
    rh = needs.hunger_per_hour * 24.0
    rt = needs.thirst_per_hour * 24.0
    knots = [0.0, end]
    for initial, rate in ((hunger, rh), (thirst, rt)):
        if rate > 0:
            t = (1.0 - initial) / rate
            if 0 < t < end:
                knots.append(t)
    if rh != rt:
        crossing = (thirst - hunger) / (rh - rt)
        if 0 < crossing < end:
            knots.append(crossing)

    # dp(age_days + x)/dx = A + B*x + C*x*x (before growth end).
    g = growth_end_days
    a = 6.0 * age_days / (g * g) - 6.0 * age_days * age_days / (g * g * g)
    b = 6.0 / (g * g) - 12.0 * age_days / (g * g * g)
    c = -6.0 / (g * g * g)
    area = 0.0
    knots = sorted(set(knots))
    for left, right in zip(knots, knots[1:]):
        mid = (left + right) / 2.0
        hm = min(1.0, hunger + rh * mid)
        tm = min(1.0, thirst + rt * mid)
        if hm >= tm:
            slope = rh if hunger + rh * mid < 1 else 0.0
            intercept = hm - slope * mid
        else:
            slope = rt if thirst + rt * mid < 1 else 0.0
            intercept = tm - slope * mid
        i = (
            a * (right - left)
            + b * (right**2 - left**2) / 2.0
            + c * (right**3 - left**3) / 3.0
        )
        j = (
            a * (right**2 - left**2) / 2.0
            + b * (right**3 - left**3) / 3.0
            + c * (right**4 - left**4) / 4.0
        )
        area += health * ((1.0 - 0.5 * intercept) * i - 0.5 * slope * j)
    return max(0.0, area)


class PhysicalTimeEngineV1:
    """Pure deterministic law on a caller-owned working body and carry.

    No virtual clock, persistence, resource provision, provider calls or
    actor decisions live here. Core must advance *all* residents once for
    each elapsed [t,u) and apply completed action effects only afterward.
    """

    def __init__(
        self,
        needs_rates: NeedsRates | None = None,
        adaptation_rates: PhysicalAdaptationRates | None = None,
    ):
        self.needs = NeedsEngine(needs_rates)
        self.biology = BiologicalEngine(self.needs)
        self.adaptation = adaptation_rates or PhysicalAdaptationRates()
        # Reuse legacy validation rather than permitting a new invalid profile.
        from app.simulation.physical_adaptation import PhysicalAdaptationEngine
        PhysicalAdaptationEngine(self.adaptation)

    def advance(
        self,
        body: BodyState,
        carry: PhysicalTimeCarryV1,
        duration_seconds: int,
        thresholds: Mapping[str, int | float] | None = None,
    ) -> PhysicalTimeAdvanceV1:
        if type(duration_seconds) is not int or duration_seconds < 0:
            raise ValueError("elapsed seconds must be a non-negative integer")
        if not isinstance(carry, PhysicalTimeCarryV1) or carry.contract_version != PHYSICAL_TIME_CONTRACT_V1:
            raise ValueError("explicit physical_time.v1 carry/migration is required")
        if body.physical_condition is None and carry.deferred_muscle_gain_kg:
            raise ValueError("deferred muscle gain requires physical condition")
        # Validate all thresholds before any state mutation.
        self.biology._validated_thresholds(thresholds)
        if duration_seconds == 0:
            return PhysicalTimeAdvanceV1(PHYSICAL_TIME_CONTRACT_V1, 0, None, None, None)

        age_before = body.age_days
        hunger_before, thirst_before = body.hunger, body.thirst
        stage = self.biology.advance(body, duration_seconds, thresholds)
        development = self._advance_development(
            body, age_before, hunger_before, thirst_before, duration_seconds
        )
        adaptation = self._advance_adaptation(body, carry, duration_seconds)
        return PhysicalTimeAdvanceV1(
            PHYSICAL_TIME_CONTRACT_V1, duration_seconds, stage, development, adaptation
        )

    def _advance_development(
        self, body: BodyState, age_before: float, h0: float, t0: float, seconds: int
    ) -> dict | None:
        profile = body.physical_development
        if profile is None:
            return None
        before_height, before_weight = body.height_cm, body.weight_kg
        start = _progress(age_before, profile.growth_end_age_days)
        end = _progress(body.age_days, profile.growth_end_age_days)
        if body.height_cm is None:
            body.height_cm = profile.birth_height_cm + (
                profile.adult_height_cm - profile.birth_height_cm
            ) * start
        if body.weight_kg is None:
            body.weight_kg = profile.birth_weight_kg + (
                profile.adult_weight_kg - profile.birth_weight_kg
            ) * start
        area = _piecewise_growth_integral(
            age_before, seconds / 86400.0, profile.growth_end_age_days,
            h0, t0, body.health, self.needs.rates
        )
        body.height_cm = min(
            profile.adult_height_cm, body.height_cm
            + (profile.adult_height_cm - profile.birth_height_cm) * area
        )
        body.weight_kg = min(
            profile.adult_weight_kg, body.weight_kg
            + (profile.adult_weight_kg - profile.birth_weight_kg) * area
        )
        if (
            before_height is not None and before_weight is not None
            and abs(body.height_cm - before_height) < 1e-12
            and abs(body.weight_kg - before_weight) < 1e-12
        ):
            return None
        delta_progress = end - start
        factor = (
            area / delta_progress if delta_progress > 0
            else body.health * (1.0 - 0.5 * max(body.hunger, body.thirst))
        )
        return {
            "height_before_cm": before_height,
            "height_after_cm": body.height_cm,
            "weight_before_kg": before_weight,
            "weight_after_kg": body.weight_kg,
            "growth_factor": factor,
            "integration": PHYSICAL_TIME_CONTRACT_V1,
        }

    def _advance_adaptation(
        self, body: BodyState, carry: PhysicalTimeCarryV1, seconds: int
    ) -> dict | None:
        condition = body.physical_condition
        if condition is None:
            return None
        before = {
            "skeletal_muscle_mass_kg": condition.skeletal_muscle_mass_kg,
            "strength_capacity": condition.strength_capacity,
            "endurance_capacity": condition.endurance_capacity,
            "acute_fatigue": condition.acute_fatigue,
        }
        hours = seconds / 3600.0
        a = self.adaptation.fatigue_recovery_per_hour
        b = self.adaptation.stimulus_conversion_per_recovery_hour
        f0 = condition.acute_fatigue
        condition.acute_fatigue = f0 * exp(-a * hours)
        # Exact solution: dP/dt = -b (1 - F0*exp(-a*t)) P.
        integrated_fatigue = f0 * (-expm1(-a * hours) / a if a else hours)
        survival = exp(-b * (hours - integrated_fatigue))
        strength_before = condition.pending_strength_stimulus
        endurance_before = condition.pending_endurance_stimulus
        condition.pending_strength_stimulus = strength_before * survival
        condition.pending_endurance_stimulus = endurance_before * survival
        strength_converted = strength_before - condition.pending_strength_stimulus
        endurance_converted = endurance_before - condition.pending_endurance_stimulus

        condition.strength_capacity = min(
            1.0, condition.strength_capacity
            + strength_converted * self.adaptation.strength_capacity_per_stimulus
        )
        condition.endurance_capacity = min(
            1.0, condition.endurance_capacity
            + endurance_converted * self.adaptation.endurance_capacity_per_stimulus
        )
        # Conversion is conserved even if body mass is temporarily unavailable.
        # Core persists carry atomically alongside the body in the opted-in world.
        eligible = (
            carry.deferred_muscle_gain_kg
            + strength_converted * self.adaptation.muscle_mass_kg_per_stimulus
        )
        available = max(
            0.0, (body.weight_kg or 0.0)
            - condition.skeletal_muscle_mass_kg - condition.fat_mass_kg
        )
        realized = min(eligible, available)
        condition.skeletal_muscle_mass_kg += realized
        carry.deferred_muscle_gain_kg = max(0.0, eligible - realized)

        changes = {
            key: {"before": before[key], "after": getattr(condition, key)}
            for key in ("skeletal_muscle_mass_kg", "strength_capacity", "endurance_capacity")
            if abs(getattr(condition, key) - before[key]) > 1e-12
        }
        if not changes and not strength_converted and not endurance_converted:
            return None
        return {
            "integration": PHYSICAL_TIME_CONTRACT_V1,
            "adaptation": changes,
            "strength_stimulus_converted": strength_converted,
            "endurance_stimulus_converted": endurance_converted,
            "remaining_strength_stimulus": condition.pending_strength_stimulus,
            "remaining_endurance_stimulus": condition.pending_endurance_stimulus,
            "deferred_muscle_gain_kg": carry.deferred_muscle_gain_kg,
            "acute_fatigue_before": f0,
            "acute_fatigue_after": condition.acute_fatigue,
        }

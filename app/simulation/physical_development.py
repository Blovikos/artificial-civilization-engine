"""Deterministic, opt-in physical growth from an individual's development profile."""
from dataclasses import dataclass

from app.domain.models import BodyState


@dataclass(frozen=True)
class PhysicalDevelopmentResult:
    height_before_cm: float | None
    height_after_cm: float
    weight_before_kg: float | None
    weight_after_kg: float
    growth_factor: float

    def to_payload(self) -> dict[str, float | None]:
        return {
            "height_before_cm": self.height_before_cm,
            "height_after_cm": self.height_after_cm,
            "weight_before_kg": self.weight_before_kg,
            "weight_after_kg": self.weight_after_kg,
            "growth_factor": self.growth_factor,
        }


class PhysicalDevelopmentEngine:
    """Applies a configurable age curve to bodies with an explicit growth profile.

    The curve and condition modifier are deliberately coarse experimental
    assumptions. They are not calibrated clinical growth standards.
    """

    @staticmethod
    def _progress(age_days: float, end_age_days: float) -> float:
        fraction = min(1.0, max(0.0, age_days / end_age_days))
        return fraction * fraction * (3.0 - 2.0 * fraction)

    def advance(
        self,
        body: BodyState,
        age_before_days: float,
    ) -> dict[str, float | None] | None:
        profile = body.physical_development
        if profile is None:
            return None
        if age_before_days < 0 or body.age_days < age_before_days:
            raise ValueError("Physical development requires non-decreasing non-negative age.")

        start = self._progress(age_before_days, profile.growth_end_age_days)
        end = self._progress(body.age_days, profile.growth_end_age_days)
        expected_start_height = profile.birth_height_cm + (profile.adult_height_cm - profile.birth_height_cm) * start
        expected_end_height = profile.birth_height_cm + (profile.adult_height_cm - profile.birth_height_cm) * end
        expected_start_weight = profile.birth_weight_kg + (profile.adult_weight_kg - profile.birth_weight_kg) * start
        expected_end_weight = profile.birth_weight_kg + (profile.adult_weight_kg - profile.birth_weight_kg) * end

        height_before = body.height_cm
        weight_before = body.weight_kg
        if body.height_cm is None:
            body.height_cm = expected_start_height
        if body.weight_kg is None:
            body.weight_kg = expected_start_weight

        # Poor current condition slows positive growth. This is a simple proxy,
        # not a diagnosis or a full nutritional energy model.
        nutrition_factor = max(0.1, 1.0 - 0.5 * max(body.hunger, body.thirst))
        growth_factor = min(1.0, max(0.0, body.health)) * nutrition_factor
        height_delta = max(0.0, expected_end_height - expected_start_height)
        weight_delta = max(0.0, expected_end_weight - expected_start_weight)
        body.height_cm = min(profile.adult_height_cm, body.height_cm + height_delta * growth_factor)
        body.weight_kg = min(profile.adult_weight_kg, body.weight_kg + weight_delta * growth_factor)

        changed = (
            height_before is None
            or weight_before is None
            or abs(body.height_cm - height_before) > 1e-12
            or abs(body.weight_kg - weight_before) > 1e-12
        )
        if not changed:
            return None
        return PhysicalDevelopmentResult(
            height_before_cm=height_before,
            height_after_cm=body.height_cm,
            weight_before_kg=weight_before,
            weight_after_kg=body.weight_kg,
            growth_factor=growth_factor,
        ).to_payload()

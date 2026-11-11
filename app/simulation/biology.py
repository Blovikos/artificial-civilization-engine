"""Deterministic biological progression based on virtual simulation time."""
from math import isfinite
from typing import Mapping

from app.domain.models import BodyState
from app.simulation.needs import NeedsEngine


DEFAULT_LIFE_STAGE_THRESHOLDS_DAYS: dict[str, float] = {
    "newborn": 0,
    "infant": 30,
    "toddler": 365,
    "child": 3 * 365,
    "adolescent": 13 * 365,
    "adult": 18 * 365,
    "middle_adult": 40 * 365,
    "older_adult": 65 * 365,
    "elder": 80 * 365,
}


class BiologicalEngine:
    """Advances basic bodily time and derives a configurable life stage.

    This is a coarse age-stage model, not a medical or developmental model.
    """

    def __init__(self, needs_engine: NeedsEngine | None = None):
        self.needs_engine = needs_engine or NeedsEngine()

    @staticmethod
    def _validated_thresholds(
        thresholds: Mapping[str, int | float] | None,
    ) -> list[tuple[str, float]]:
        source = DEFAULT_LIFE_STAGE_THRESHOLDS_DAYS if thresholds is None else thresholds
        if not isinstance(source, Mapping) or not source:
            raise ValueError("Life-stage thresholds must be a non-empty mapping.")

        normalized: list[tuple[str, float]] = []
        for stage, age_days in source.items():
            if not isinstance(stage, str) or not stage.strip():
                raise ValueError("Life-stage names must be non-empty strings.")
            if isinstance(age_days, bool) or not isinstance(age_days, (int, float)):
                raise ValueError("Life-stage thresholds must be finite non-negative numbers.")
            value = float(age_days)
            if not isfinite(value) or value < 0:
                raise ValueError("Life-stage thresholds must be finite non-negative numbers.")
            normalized.append((stage, value))

        normalized.sort(key=lambda item: item[1])
        if normalized[0][1] != 0:
            raise ValueError("The first life-stage threshold must start at age zero.")
        if len({age for _, age in normalized}) != len(normalized):
            raise ValueError("Life-stage thresholds must have distinct ages.")
        return normalized

    def stage_for_age(
        self,
        age_days: float,
        thresholds: Mapping[str, int | float] | None = None,
    ) -> str:
        if isinstance(age_days, bool) or not isinstance(age_days, (int, float)) or not isfinite(age_days) or age_days < 0:
            raise ValueError("age_days must be a finite non-negative number.")
        stages = self._validated_thresholds(thresholds)
        current = stages[0][0]
        for stage, minimum_age in stages:
            if age_days < minimum_age:
                break
            current = stage
        return current

    def advance(
        self,
        body: BodyState,
        duration_seconds: int,
        thresholds: Mapping[str, int | float] | None = None,
    ) -> tuple[str, str] | None:
        """Advance needs and age; return a stage transition if one occurred."""
        if isinstance(duration_seconds, bool) or not isinstance(duration_seconds, int) or duration_seconds < 0:
            raise ValueError("duration_seconds must be a non-negative integer.")

        self._validated_thresholds(thresholds)
        previous_stage = body.life_stage
        if previous_stage is None:
            previous_stage = self.stage_for_age(body.age_days, thresholds)
            body.life_stage = previous_stage
        self.needs_engine.advance(body, duration_seconds)
        body.age_days += duration_seconds / 86400
        current_stage = self.stage_for_age(body.age_days, thresholds)
        body.life_stage = current_stage

        if previous_stage is None or previous_stage == current_stage:
            return None
        return previous_stage, current_stage

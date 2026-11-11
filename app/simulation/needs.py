"""Deterministic time-based updates for basic physiological needs."""
from dataclasses import dataclass

from app.domain.models import BodyState


@dataclass(frozen=True)
class NeedsRates:
    """Change per simulated hour; values use normalized 0.0–1.0 scales."""

    hunger_per_hour: float = 0.03
    thirst_per_hour: float = 0.05
    energy_loss_per_hour: float = 0.02


class NeedsEngine:
    """Advances simple needs by elapsed simulation time, not step count."""

    def __init__(self, rates: NeedsRates | None = None):
        self.rates = rates or NeedsRates()
        for name, value in vars(self.rates).items():
            if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
                raise ValueError(f"{name} must be a non-negative number.")

    def advance(self, body: BodyState, duration_seconds: int) -> None:
        if isinstance(duration_seconds, bool) or not isinstance(duration_seconds, int) or duration_seconds < 0:
            raise ValueError("duration_seconds must be a non-negative integer.")
        elapsed_hours = duration_seconds / 3600
        body.hunger = min(1.0, max(0.0, body.hunger + self.rates.hunger_per_hour * elapsed_hours))
        body.thirst = min(1.0, max(0.0, body.thirst + self.rates.thirst_per_hour * elapsed_hours))
        body.energy = min(1.0, max(0.0, body.energy - self.rates.energy_loss_per_hour * elapsed_hours))

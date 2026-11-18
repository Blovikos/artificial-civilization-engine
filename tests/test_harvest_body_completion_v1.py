"""Biology #210 B harvest completion: actual END body, no second clock.

The SQLite probe below is a rollback fixture, NOT Core/Economy integration.
"""
import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from app.domain.models import BodyState, CharacterState, PhysicalConditionState
from app.simulation.harvest_body_completion_v1 import (
    HARVEST_BODY_COMPLETION_V1, complete_harvest_exertion,
)
from app.simulation.timed_harvest import TimedHarvestAuthorization
from app.simulation.timed_renewable_harvest import (
    HarvestPhysicalPolicy, RenewableResourceError,
)


START = datetime(2026, 11, 18, 6, 0, tzinfo=timezone.utc)
DURATION = 1800


def _actor():
    return CharacterState(
        character_id="a", world_id="w", name="A",
        body=BodyState(
            location_id="town", weight_kg=70.0, health=1.0, energy=0.99,
            hunger=0.4, thirst=0.5,
            physical_condition=PhysicalConditionState(
                skeletal_muscle_mass_kg=25.0, fat_mass_kg=15.0,
                acute_fatigue=0.0,
            ),
        ),
    )


def _policy():
    return HarvestPhysicalPolicy(
        seconds_per_unit=900, max_duration_seconds=14400,
        labor_intensity=0.5, minimum_health=0.3, minimum_energy=0.1,
        maximum_hunger=0.9, maximum_thirst=0.9,
        maximum_acute_fatigue=0.9,
    )


def _finish(actor, **overrides):
    args = {
        "signed_policy": _policy(),
        "authorization": TimedHarvestAuthorization(
            duration_seconds=DURATION, labor_intensity=0.5),
        "action_id": "actual-harvest",
        "started_at": START,
        "completed_at": START + timedelta(seconds=DURATION),
    }
    args.update(overrides)
    return complete_harvest_exertion(actor, **args)


def test_post_passive_exact_exertion_without_second_needs_advance():
    actor = _actor()
    initial_hunger, initial_thirst = actor.body.hunger, actor.body.thirst
    result = _finish(actor)
    assert result.contract_version == HARVEST_BODY_COMPLETION_V1
    assert result.duration_seconds == 1800
    assert result.energy_cost == pytest.approx(0.03)
    assert result.energy_before == pytest.approx(0.99)
    assert result.energy_after == pytest.approx(0.96)
    assert actor.body.energy == pytest.approx(0.96)
    assert actor.body.physical_condition.acute_fatigue == pytest.approx(
        0.5 * (0.5 ** 0.5) * 0.25,
    )
    assert result.acute_fatigue_after == actor.body.physical_condition.acute_fatigue
    assert actor.body.hunger == initial_hunger
    assert actor.body.thirst == initial_thirst
    assert actor.body.age_days == pytest.approx(18 * 365)


@pytest.mark.parametrize("change,value,expected", [
    ("health", 0.2, "health"),
    ("energy", 0.09, "energy"),
    ("hunger", 0.95, "hunger"),
    ("thirst", 0.95, "thirst"),
    ("fatigue", 0.95, "fatigued"),
    ("energy", 0.12, "energy"),  # enough pre-load, not after 0.03 load
    ("fatigue", 0.85, "fatigued"),  # enough pre-load, exceeds limit after load
    ("profile", None, "physical-condition"),
])
def test_real_end_body_threshold_denial_is_nonmutating(change, value, expected):
    actor = _actor()
    if change == "fatigue":
        actor.body.physical_condition.acute_fatigue = value
    elif change == "profile":
        actor.body.physical_condition = None
    else:
        setattr(actor.body, change, value)
    prior = actor.body.model_dump_json()
    with pytest.raises(RenewableResourceError, match=expected):
        _finish(actor)
    assert actor.body.model_dump_json() == prior


def test_unsigned_duration_intensity_or_time_denied_without_exertion():
    actor = _actor()
    prior = actor.body.model_dump_json()
    mismatches = (
        {"authorization": TimedHarvestAuthorization(
            duration_seconds=600, labor_intensity=0.5)},
        {"authorization": TimedHarvestAuthorization(
            duration_seconds=1800, labor_intensity=0.25)},
        {"completed_at": START + timedelta(seconds=DURATION - 1)},
        {"started_at": START.replace(tzinfo=None)},
        {"action_id": ""},
    )
    for change in mismatches:
        with pytest.raises(RenewableResourceError, match="Unsigned or mismatched"):
            _finish(actor, **change)
        assert actor.body.model_dump_json() == prior


def test_after_material_write_fault_rollback_discards_detached_end_body(tmp_path):
    """Fixture proves desired callback ordering; no claim of B owner wiring."""
    path = tmp_path / "harvest-fault.sqlite"
    db = sqlite3.connect(path)
    with db:
        db.execute("CREATE TABLE source (stock INTEGER NOT NULL)")
        db.execute("INSERT INTO source VALUES (5)")
    actor = _actor()
    prior_body = actor.body.model_dump_json()
    with pytest.raises(RuntimeError, match="injected"):
        with db:
            working = actor.model_copy(deep=True)
            db.execute("UPDATE source SET stock=stock-2")
            receipt = _finish(working)
            assert receipt.energy_cost == pytest.approx(0.03)
            raise RuntimeError("injected after material and body before commit")
    assert db.execute("SELECT stock FROM source").fetchone()[0] == 5
    assert actor.body.model_dump_json() == prior_body
    db.close()

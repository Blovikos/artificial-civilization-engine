"""Real shared-clock exposure must not become fictitious parallel time."""
from datetime import datetime, timedelta, timezone

import pytest

from app.experiments.care_clock_order_study import compare_care_clock
from app.experiments.care_clock_audit import CareClockAudit, rotated_care_order
from app.experiments.renewable_economy import renewable_trial


def test_rotation_is_fair_stable_and_never_adds_actor():
    actors = ["c", "a", "b"]
    assert [rotated_care_order(actors, day)[0] for day in range(6)] == [
        "a", "b", "c", "a", "b", "c"
    ]
    assert all(set(rotated_care_order(actors, n)) == set(actors) for n in range(6))
    assert rotated_care_order([], 3) == []
    with pytest.raises(ValueError):
        rotated_care_order(["a", "a"], 0)
    with pytest.raises(ValueError):
        rotated_care_order(["a"], True)


def test_real_interval_counts_shared_bystander_time_and_replay_once(tmp_path):
    from test_enterprise_operations import scenario
    store, world, now, people, economy, system, wallet, orgs, seller, buyer, sfac, bfac, goods, market = scenario(tmp_path)
    observer = CareClockAudit(store, world.world_id, {"customer", "seller"})
    before = observer.snapshot()
    start = now
    end = now + timedelta(seconds=7200)
    # This is a pure accounting unit test; no physiological change is asserted
    # without an actual SimulationEngine.step.
    observer.record(action_id="committed-once", stage="recovery", actor_id="customer",
                    started_at=start, completed_at=end, before=before, accepted=True)
    observer.record(action_id="committed-once", stage="recovery", actor_id="customer",
                    started_at=start, completed_at=end, before=before, accepted=True)
    result = observer.summary(ready_at_start=2, ready_after_recovery=2, ready_before_work=2)
    assert result["elapsed_care_seconds"] == 7200
    assert result["worker_exposure_seconds"] == 14400
    assert result["bystander_exposure_seconds"] == 7200
    assert result["real_care_actions_attempted"] == 1
    assert "customer" not in str(result) and "seller" not in str(result)
    with pytest.raises(ValueError):
        observer.record(action_id="negative", stage="recovery", actor_id="customer",
                        started_at=end, completed_at=start, before=before, accepted=True)


def test_short_real_clock_world_exposes_actual_authoritative_care(tmp_path):
    result = renewable_trial(
        output=tmp_path / "world", days=3, seed=77, adaptive=True,
        regeneration_per_day=1, individual_work_and_harvest=True,
        individual_households=True, coordinated_labor_market=True,
        individual_recovery=True, sequential_care=True,
        initial_fatigue=True, finite_community_food=True, community_meals_per_location=0,
        paid_morning_care=True, paid_food_world_time=True,
        afternoon_paid_meals=True, firm_cash_discipline=True,
        opening_flour_per_mill=6, opening_wallet_minor=95,
        adaptive_flour_price_minor=25, prework_flour_listing=True,
        keep_afternoon_flour_listing=True,
        care_clock_audit=True, recovery_order="rotating",
    )
    assert result["money_conserved"]
    assert all(b["reconciles"] for b in result["enterprise_cash_bridges"])
    assert result["care_clock_summary"]["overall"]["workers_observed"] == 9
    for day in result["daily"]:
        audit = day["care_clock"]
        assert audit["workers_observed"] == 3
        assert audit["worker_exposure_seconds"] == audit["elapsed_care_seconds"] * 3
        assert audit["elapsed_care_seconds"] == sum(audit["elapsed_by_stage_seconds"].values())
        assert "resident-" not in str(audit)


def test_invalid_configuration_rejected_before_world_created(tmp_path):
    for name, flags in (
        ("invalid-audit", {"care_clock_audit": True}),
        ("invalid-order", {"recovery_order": "rotating"}),
        ("invalid-bool", {"care_clock_audit": 1}),
    ):
        path = tmp_path / name
        with pytest.raises(ValueError):
            renewable_trial(output=path, **flags)
        assert not path.exists()
    with pytest.raises(ValueError):
        compare_care_clock(output=tmp_path/"bad", seeds=(77,77))

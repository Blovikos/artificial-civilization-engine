"""Causal food-access audit without exposing private individuals to firms."""
from types import SimpleNamespace
import pytest

from app.simulation.autonomous_households import HouseholdRequest
from app.simulation.economic_bottleneck_audit import (
    classify_food_access, summarize_access_days,
)


def request(cid, *, hunger=0.9, wallet=0, owned=0, offers=()):
    return HouseholdRequest.model_construct(
        character_id=cid, location_id="village", day=0,
        hunger=hunger, wallet_minor=wallet,
        owned_paid_flour=owned, opportunity="purchase", offers=list(offers),
    )


def offer(price=95, remaining=3, location="village"):
    return SimpleNamespace(location_id=location, resource_type="flour",
        unit="units", remaining_quantity=remaining, unit_price_minor=price)


def test_food_access_partitions_are_exclusive_and_are_aggregate_only():
    people=[
        request("unserved"),                                      # zero local offers
        request("poor",wallet=40,offers=[offer()]),                # priced out
        request("buyer",wallet=95,offers=[offer()]),               # can purchase
        request("stored",owned=2),                                # already owns
        request("satisfied",hunger=0.2),                           # no demand
        request("remote",offers=[offer(location="other")]),        # distant stock invisible
    ]
    result=classify_food_access(people)
    assert result["residents"]==6
    assert result["hungry"]==5
    assert result["hungry_without_paid_food"]==4
    assert result["no_local_offer"]==2
    assert result["offer_not_affordable"]==1
    assert result["offer_affordable"]==1
    assert result["hungry_with_paid_food"]==1
    assert result["has_paid_food"]==1
    assert result["not_currently_hungry"]==1
    assert "unserved" not in str(result)
    assert "poor" not in str(result)


def test_protected_cash_changes_only_affordability():
    people=[request("buyer",wallet=100,offers=[offer(price=95)])]
    assert classify_food_access(people)["offer_affordable"]==1
    reduced=classify_food_access(people,protected_cash_minor=10)
    assert reduced["offer_not_affordable"]==1
    assert reduced["no_local_offer"]==0


def test_invalid_options_or_duplicate_actor_rejected():
    first=request("one")
    for amount in [-1,True,1.2]:
        with pytest.raises(ValueError,match="cash"):
            classify_food_access([first],protected_cash_minor=amount)
    with pytest.raises(ValueError,match="unique"):
        classify_food_access([first,first])


def test_access_summary_distinguishes_sale_end_from_sleep_end():
    blank=classify_food_access([request("one",offers=[offer()])])
    summary=summarize_access_days([
        {"day":1,"household_access":blank,"work_completed":2,"paid_orders":1},
        {"day":2,"household_access":blank,"work_completed":0,"paid_orders":1},
        {"day":3,"household_access":blank,"work_completed":0,"paid_orders":0},
    ])
    assert summary["person_days_hungry_without_paid_food"]==3
    assert summary["person_days_offer_not_affordable"]==3
    assert summary["last_production_day"]==1
    assert summary["last_paid_purchase_day"]==2
    with pytest.raises(ValueError,match="day"):
        summarize_access_days([])


def test_live_zero_pantry_trial_reports_food_access_without_ids(tmp_path):
    from app.experiments.renewable_economy import renewable_trial
    report=renewable_trial(output=tmp_path/"audit",seed=77,days=12,
        adaptive=True,regeneration_per_day=1,
        individual_households=True,individual_work_and_harvest=True,
        individual_recovery=True,sequential_care=True,
        paid_morning_care=True,paid_food_world_time=True,
        finite_community_food=True,community_meals_per_location=0,
        initial_fatigue=True,coordinated_labor_market=True,
        workforce_departure_day=4)
    summary=report["household_access_summary"]
    assert len(report["daily"])==12
    assert summary["person_days_hungry_without_paid_food"]>=0
    assert sum(report["opening_public_provisions"].values())==0
    assert report["money_conserved"]
    assert all(item["household_access"]["residents"]>=0 for item in report["daily"])
    for day in report["daily"]:
        assert day["household_access"]["hungry_without_paid_food"]==(
            day["household_access"]["no_local_offer"]
            +day["household_access"]["offer_affordable"]
            +day["household_access"]["offer_not_affordable"])
        assert "resident-" not in str(day["household_access"])

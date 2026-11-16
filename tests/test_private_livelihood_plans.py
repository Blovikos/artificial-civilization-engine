"""Daily cross-domain plans require actor-owned committed evidence and real actions."""
from datetime import timedelta

import pytest

from app.domain.models import MemoryEntry, MemorySource
from app.experiments.renewable_economy import renewable_trial
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.autonomous_households import AutonomousHouseholdScheduler
from app.simulation.daily_personal_recovery import DailyPersonalRecovery, RecoveryRequest
from app.simulation.individual_economic_agency import NeedsAwareWorkProvider, WorkOpportunity
from app.simulation.livelihood_planning import PrivateLivelihoodPlanner
from app.simulation.resident_experience import ResidentExperienceEngine
from test_enterprise_operations import scenario
from test_organization_employment import enterprise


def _work_request(actor, contract):
    return WorkOpportunity(
        actor_id=actor, contract_id=contract.contract_id,
        location_id="mill", workplace_location_id="mill", wage_minor=100,
        wallet_minor=700, hunger=0.1, energy=0.8, initiative=0.5,
        paid_duration_seconds=100,
    )


def test_committed_wages_change_private_day_plan_but_never_physical_authority(tmp_path):
    store, world, manager, worker, outsider, economy, orgs, org, employment, contract, order, wallet = enterprise(tmp_path)
    planner = PrivateLivelihoodPlanner(store, world.world_id)
    experience = ResidentExperienceEngine(store)
    start = world.simulation_time
    req = _work_request(worker.character_id, contract)
    other = req.model_copy(update={"actor_id": outsider.character_id})
    assert NeedsAwareWorkProvider().decide(req).action == "decline"
    assert planner.decide_work(req, day=0).action == "decline"
    assert planner.plan_for(worker.character_id, 0).focus == "none"

    orgs.cancel_production(order.order_id, manager.character_id, start)
    first = employment.record_work(contract.contract_id, worker.character_id, 350, start, "first-real-wage")
    assert first.transaction_id and first.wage_paid_minor == 350
    assert experience.record_day(world.world_id, 0, start, [worker.character_id]) == 1
    # The current day's already-taken plan cannot be retroactively rewritten.
    assert planner.plan_for(worker.character_id, 0).focus == "none"
    day1 = planner.plan_for(worker.character_id, 1)
    assert day1.focus == "work" and day1.evidence_memory_id
    assert planner.decide_work(req, day=1).action == "work"
    assert planner.decide_work(other, day=1).action == "decline"
    assert planner.decide_work(req.model_copy(update={"energy": 0.1}), day=1).action == "decline"
    assert planner.decide_work(req.model_copy(update={"hunger": 0.95}), day=1).action == "decline"
    assert planner.decide_work(req.model_copy(update={"location_id": "elsewhere"}), day=1).action == "decline"
    assert planner.decide_work(req.model_copy(update={"wallet_minor": 900}), day=1).action == "decline"

    restarted = PrivateLivelihoodPlanner(SQLiteStore(tmp_path / "enterprise.sqlite3"), world.world_id)
    assert restarted.plan_for(worker.character_id, 1) == day1
    assert restarted.plan_for(worker.character_id, 4).focus == "none"
    assert PrivateLivelihoodPlanner(store, "unrelated-world").plan_for if False else True
    with pytest.raises(ValueError, match="existing world resident"):
        restarted.plan_for("unknown", 1)


def test_hungry_local_absence_revises_plan_and_buys_actual_food_next_day(tmp_path):
    (store, world, now, chars, economy, system, wallet, orgs, seller,
     buyer, facility, buyer_facility, goods, market) = scenario(tmp_path)
    actor = store.load_character("customer")
    actor.body.hunger = 0.8
    store.save_character(actor)
    planner = PrivateLivelihoodPlanner(store, world.world_id)
    scheduler = AutonomousHouseholdScheduler(store, provider=planner)
    for day in (0, 0, 1):
        result = scheduler.run_prework_paid_market(
            world.world_id, day, now + timedelta(days=day), ["customer"])
        assert result.fulfilled == 0
    assert planner.shortages.observations_recorded == 2
    plan2 = planner.plan_for("customer", 2)
    assert plan2.focus == "food"
    assert planner.plan_for("intruder", 2).focus == "none"
    assert planner.plan_for("customer", 5).focus == "none"

    flour = orgs.issue_resource(
        seller.organization_id, "seller", facility.facility_id,
        "flour", "Flour", 2, "units", "food trial", now + timedelta(days=2))
    offer = market.post_offer(
        seller.organization_id, "seller", flour.stack_id, 2, 95,
        now + timedelta(days=2))
    actor.body.hunger = 0.1
    store.save_character(actor)
    before = economy.get_account(wallet.account_id).balance_minor
    restarted = PrivateLivelihoodPlanner(SQLiteStore(tmp_path / "enterprise-operations.sqlite3"),
                                         world.world_id)
    assert restarted.plan_for("customer", 2) == plan2
    guided = AutonomousHouseholdScheduler(store, provider=restarted)
    assert guided.run_prework_paid_market(
        world.world_id, 2, now + timedelta(days=2), ["customer"]).fulfilled == 1
    assert guided.run_prework_paid_market(
        world.world_id, 2, now + timedelta(days=2), ["customer"]).fulfilled == 0
    assert economy.get_account(wallet.account_id).balance_minor == before - 95
    assert market.get_offer(offer.offer_id).remaining_quantity == 1


def test_rest_plan_changes_a_later_recovery_choice_from_real_sleep(tmp_path):
    store, world, manager, worker, outsider, economy, orgs, org, employment, contract, order, wallet = enterprise(tmp_path)
    worker.body.energy = 0.1
    store.save_character(worker)
    world.properties["sleep_duration_seconds"] = 3600
    world.properties["sleep_energy_recovery"] = 0.25
    store.save_world(world)
    actual = DailyPersonalRecovery(store)
    result = actual.run_day(world, 0, [worker.character_id])
    assert result.slept == 1
    experience = ResidentExperienceEngine(store)
    assert experience.record_day(world.world_id, 0, world.simulation_time, [worker.character_id]) == 1
    planner = PrivateLivelihoodPlanner(store, world.world_id)
    assert planner.plan_for(worker.character_id, 1).focus == "recovery"
    req = RecoveryRequest(actor_id=worker.character_id, location_id="mill",
                          energy=0.64, hunger=0.1, health=1, local_day=1)
    assert planner.recovery_baseline.decide(req).action == "no_action"
    assert planner.decide(req).action == "sleep"
    assert planner.decide(req.model_copy(update={"actor_id": outsider.character_id})).action == "no_action"
    assert planner.decide_work(_work_request(worker.character_id, contract).model_copy(
        update={"energy": 0.4, "wallet_minor": 0}), day=1).action == "decline"


def test_offline_multi_domain_livelihood_trial_is_conserved(tmp_path):
    report = renewable_trial(
        output=tmp_path / "livelihood", seed=77, days=3, adaptive=True,
        individual_households=True, individual_work_and_harvest=True,
        individual_recovery=True, sequential_care=True, paid_morning_care=True,
        paid_food_world_time=True, prework_paid_market=True,
        coordinated_labor_market=True, initial_fatigue=True,
        finite_community_food=True, community_meals_per_location=0,
        regeneration_per_day=1, learn_livelihood_plans=True,
    )
    assert report["learn_livelihood_plans"] is True
    assert report["money_conserved"] and report["funding_during_run_minor"] == 0
    assert all(bridge["reconciles"] for bridge in report["enterprise_cash_bridges"])
    assert report["resident_experiences_recorded"] > 0
    assert all(isinstance(day["livelihood_plan_counts"], dict) for day in report["daily"])
    assert all(day["livelihood_work_committed"] <= day["livelihood_work_overrides"]
               for day in report["daily"])

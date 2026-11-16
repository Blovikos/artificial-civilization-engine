"""Private longitudinal intentions must come only from durable own outcomes."""
import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from app.experiments.renewable_economy import renewable_trial
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.autonomous_households import (
    AutonomousHouseholdScheduler, HouseholdRequest, NeedsBasedHouseholdProvider,
)
from app.simulation.daily_personal_recovery import FatigueRecoveryProvider, RecoveryRequest
from app.simulation.individual_economic_agency import (
    HarvestOpportunity, NeedsAwareHarvestProvider,
    NeedsAwareWorkProvider, WorkOpportunity,
)
from app.simulation.llm_resident_provider import RouterAIResidentProvider
from app.simulation.resident_experience import FoodAccessExperience, ResidentExperienceEngine
from test_enterprise_operations import scenario


class _AwareDeterministicResident:
    def __init__(self):
        self.engine = None
        self.world_id = None
        self.observed = []
        self.calls = 0
        self.total_tokens = 0

    def attach_experience(self, engine, world_id):
        self.engine, self.world_id = engine, world_id

    def decide(self, req):
        cid = req.character_id if isinstance(req, HouseholdRequest) else req.actor_id
        context = self.engine.private_context(self.world_id, cid)
        self.observed.append((cid, context))
        return {
            WorkOpportunity: NeedsAwareWorkProvider,
            HarvestOpportunity: NeedsAwareHarvestProvider,
            HouseholdRequest: NeedsBasedHouseholdProvider,
            RecoveryRequest: FatigueRecoveryProvider,
        }[type(req)]().decide(req)


def _trial(tmp_path):
    resident = _AwareDeterministicResident()
    report = renewable_trial(
        output=tmp_path / "world", seed=77, days=2, adaptive=True,
        individual_households=True, individual_work_and_harvest=True,
        individual_recovery=True, sequential_care=True, paid_morning_care=True,
        paid_food_world_time=True, initial_fatigue=True,
        finite_community_food=True, community_meals_per_location=0,
        coordinated_labor_market=True, regeneration_per_day=1,
        resident_provider=resident,
    )
    return resident, report, SQLiteStore(tmp_path / "world" / "renewable.sqlite3")


def test_real_two_day_economy_recollects_only_own_completed_outcomes(tmp_path):
    resident, report, store = _trial(tmp_path)
    assert report["money_conserved"] and report["funding_during_run_minor"] == 0
    assert all(b["reconciles"] for b in report["enterprise_cash_bridges"])
    assert report["resident_experiences_recorded"] > 0
    assert any(item["recent_experiences"] for _, item in resident.observed)
    assert any(item["personal_intention"] for _, item in resident.observed)
    with store._connect() as c:
        world = c.execute("SELECT world_id FROM character_snapshots LIMIT 1").fetchone()["world_id"]
        names = [r["character_id"] for r in c.execute(
            "SELECT character_id FROM character_snapshots ORDER BY character_id"
        ).fetchall()]
        total = c.execute(
            "SELECT COUNT(*) AS n FROM character_memories WHERE memory_json LIKE '%ace:economy%'"
        ).fetchone()["n"]
    assert total == report["resident_experiences_recorded"]
    history = ResidentExperienceEngine(store)
    for actor_id in names:
        context = history.private_context(world, actor_id)
        assert len(context["recent_experiences"]) <= 4
        assert all("world_state" not in item for item in context["recent_experiences"])
    assert history.record_day(world, 1, datetime(2026, 1, 5, tzinfo=timezone.utc), names) == 0
    with store._connect() as c:
        count_after = c.execute(
            "SELECT COUNT(*) AS n FROM character_memories WHERE memory_json LIKE '%ace:economy%'"
        ).fetchone()["n"]
    assert count_after == total
    assert json.loads((tmp_path / "world" / "renewable-report.json").read_text(
        encoding="utf-8"))["resident_experiences_recorded"] == total


def test_private_model_prompt_contains_no_other_actor_history(tmp_path):
    resident, _, store = _trial(tmp_path)
    with store._connect() as c:
        row = c.execute(
            "SELECT world_id,character_id FROM character_snapshots "
            "ORDER BY character_id LIMIT 1"
        ).fetchone()
        world_id, actor_id = row["world_id"], row["character_id"]
    class Transport:
        calls = 0
        total_tokens = 0
        messages = None

        def _request(self, messages, *, reasoning_enabled=False):
            self.calls += 1
            self.messages = messages
            return SimpleNamespace(content='{"action":"no_action"}')

    transport = Transport()
    provider = RouterAIResidentProvider(transport=transport)
    provider.attach_experience(ResidentExperienceEngine(store), world_id)
    policy_request = HouseholdRequest(character_id=actor_id,
        location_id="north", day=9, hunger=0.4, wallet_minor=0,
        owned_paid_flour=0, offers=[])
    provider.decide(policy_request)
    sent = json.loads(transport.messages[1]["content"])
    assert sent["opportunity"] == "household"
    assert sent["own_observation"]["character_id"] == actor_id
    assert sent["personal_history"] == ResidentExperienceEngine(store).private_context(world_id, actor_id)
    assert "private_wallets" not in json.dumps(sent)
    assert "world_state" not in json.dumps(sent)
    assert len(transport.messages) == 2
    assert provider.calls == 1


def test_unknown_actor_memory_reads_and_checkpoint_do_not_create_evidence(tmp_path):
    _, _, store = _trial(tmp_path)
    with store._connect() as c:
        world_id = c.execute("SELECT world_id FROM character_snapshots LIMIT 1").fetchone()["world_id"]
    history=ResidentExperienceEngine(store)
    with pytest.raises(ValueError, match="known world actor"):
        history.private_context(world_id, "unknown-resident")
    with pytest.raises(ValueError, match="real world actor"):
        history.record_day(world_id, 20, datetime.now(timezone.utc), ["unknown-resident"])
    with pytest.raises(ValueError, match="Duplicate"):
        history.record_day(world_id, 20, datetime.now(timezone.utc), ["same", "same"])


def test_personal_shortages_change_a_later_real_purchase_and_expire(tmp_path):
    store, world, now, _, economy, _, wallet, orgs, seller, _, facility, _, _, market = scenario(tmp_path)
    actor = store.load_character("customer")
    actor.body.hunger = 0.8
    store.save_character(actor)

    experience = FoodAccessExperience(store)
    scheduler = AutonomousHouseholdScheduler(store, food_access_experience=experience)
    for day in (0, 0, 1):
        outcome = scheduler.run_prework_paid_market(
            world.world_id, day, now + timedelta(days=day), ["customer"],
        )
        assert outcome.fulfilled == 0
    assert experience.observations_recorded == 2

    reloaded = FoodAccessExperience(store)
    location = actor.body.location_id
    assert reloaded.expects_shortage(world.world_id, "customer", location, 2)
    assert not reloaded.expects_shortage(world.world_id, "seller", location, 2)
    assert not reloaded.expects_shortage("different-world", "customer", location, 2)
    assert not reloaded.expects_shortage(world.world_id, "customer", "elsewhere", 2)
    assert not reloaded.expects_shortage(world.world_id, "customer", location, 4)

    then = now + timedelta(days=2)
    flour = orgs.issue_resource(
        seller.organization_id, "seller", facility.facility_id,
        "flour", "Flour", 2, "units", "food access fixture", then,
    )
    offer = market.post_offer(seller.organization_id, "seller", flour.stack_id, 2, 95, then)
    actor.body.hunger = 0.1
    store.save_character(actor)
    reactive = AutonomousHouseholdScheduler(store)
    assert reactive.run_prework_paid_market(world.world_id, 2, then, ["customer"]).fulfilled == 0

    opening_cash = economy.get_account(wallet.account_id).balance_minor
    guided = AutonomousHouseholdScheduler(store, food_access_experience=reloaded)
    assert guided.run_prework_paid_market(world.world_id, 2, then, ["customer"]).fulfilled == 1
    assert reloaded.anticipatory_purchases == 1
    assert guided.run_day(world.world_id, 2, then, ["customer"], retain_paid_food=True).fulfilled == 0
    assert economy.get_account(wallet.account_id).balance_minor == opening_cash - 95
    assert market.get_offer(offer.offer_id).remaining_quantity == 1

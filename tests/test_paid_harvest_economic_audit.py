"""Issue #131: only fee differs, and only Core-committed receipts count.

Small offline fixtures, not Research v3 outcome worlds. Production/retail is
observed rather than presumed from potential capacity.
"""
import json
from datetime import datetime, timezone

import pytest

from app.experiments.paid_harvest_economic_audit import (
    compare_fee_arms, committed_economic_stages,
)
from app.experiments.renewable_economy import renewable_trial
from app.simulation.enterprise import EnterpriseEngine
from app.simulation.household_market import HouseholdDemandMarket
from app.simulation.economy import EconomicEngine
from app.simulation.needs import NeedsEngine
from app.persistence.sqlite_store import SQLiteStore
from app.domain.models import BodyState, CharacterState, WorldState
from app.simulation.renewable_resources import RenewableResourceEngine
from test_paid_timed_harvest_integration import paid_case, _proposal, _run


def _study(tmp_path, fee, invitations=12, regeneration=0):
    return renewable_trial(
        output=tmp_path, seed=77, days=2,
        adaptive=True, regeneration_per_day=regeneration,
        individual_households=True, individual_work_and_harvest=True,
        harvest_reserve_batches=4, coordinated_labor_market=True,
        firm_cash_discipline=True, individual_recovery=True,
        sequential_care=True, paid_morning_care=True,
        paid_food_world_time=True, finite_community_food=True,
        community_meals_per_location=0, food_capacity_profile="dense-meals",
        opening_wallet_minor=100, opening_flour_per_mill=0,
        study_food_invites=invitations, timed_harvest_fee_minor=fee,
    )


@pytest.mark.parametrize("invitations", [6, 12])
def test_only_fee_changes_before_first_offer_and_observer_is_reproducible(
        tmp_path, invitations):
    p0 = _study(tmp_path / "p0", 0, invitations)
    p20 = _study(tmp_path / "p20", 20, invitations)
    a = p0["pre_offer_matching"]
    b = p20["pre_offer_matching"]
    assert compare_fee_arms(a, b)["matched"]
    assert a["schema"] == "ace.paired_harvest_pre_offer.v3"
    assert a["matching"]["scenario_policy"]["paired_market_public_order"]["schema"] == (
        "ace.paired_public_offer_order.v1"
    )
    assert a["matching"]["pre_treatment_offer_opportunities"] == []
    assert compare_fee_arms(a, b)["future_equal_price_offer_tie_break_parity_verified"]
    assert not compare_fee_arms(a, b)["future_opportunity_stock_or_purchase_parity_claimed"]
    assert a["matching"]["world_state"]["properties"]["paid_flour_hunger_relief"] == 0.85
    assert a["matching"]["scenario_policy"]["providers"]["resident"]["configuration"] == "built-in"
    assert all("private_control_sha256" in actor for actor in a["matching"]["residents"])
    assert all("beliefs" not in actor and "memory_ids" not in actor
               for actor in a["matching"]["residents"])
    assert all(row["need_updates"] == 12
               for report in (p0, p20) for row in report["daily"])
    assert len(a["matching"]["residents"]) == 12
    assert len(a["matching"]["jobs"]) == 6
    assert len(a["matching"]["invited_buyers"]) == invitations
    assert len(a["raw_references"]) == 6
    assert all(j["contract"]["status"] == "active" for j in a["matching"]["jobs"])
    assert all(j["source"]["opening"] == 6 for j in a["matching"]["jobs"])
    assert all(j["source"]["available"] == 6 for j in a["matching"]["jobs"])
    assert all(j["treasury_minor"] == 2300 for j in a["matching"]["jobs"])
    assert all(p["wallet_minor"] == 100 for p in a["matching"]["residents"])
    assert json.loads((tmp_path / "p0" / "paid-harvest-pre-offer.json").read_text()) == a
    for report in (p0, p20):
        stages = report["harvest_committed_economic_stages"]
        assert stages["schema"] == "ace.paid_harvest_committed_stages.v1"
        assert stages["committed_harvests"] == len(stages["harvest_receipts"])
        assert stages["completed_production_orders"] == len(stages["production_receipts"])
        assert stages["paid_personal_flour_purchases"] == len(stages["purchase_receipts"])
        assert stages["bought_and_consumed_flour_meals"] == len(stages["meal_receipts"])
        assert stages["harvest_wage_minor"] == (
            sum(r["fee_minor"] for r in stages["harvest_receipts"])
        )
    assert all(r["fee_minor"] == 0
               for r in p0["harvest_committed_economic_stages"]["harvest_receipts"])
    assert all(r["fee_minor"] == 20
               for r in p20["harvest_committed_economic_stages"]["harvest_receipts"])


def test_matcher_rejects_any_extra_experimental_difference(tmp_path):
    p0 = _study(tmp_path / "p0", 0)
    p20 = _study(tmp_path / "p20", 20)
    a = p0["pre_offer_matching"]
    b = json.loads(json.dumps(p20["pre_offer_matching"]))
    b["matching"]["jobs"][0]["treasury_minor"] -= 1
    with pytest.raises(AssertionError, match="beyond harvest fee"):
        compare_fee_arms(a, b)
    b = json.loads(json.dumps(p20["pre_offer_matching"]))
    b["matching"]["invited_buyers"] = b["matching"]["invited_buyers"][:-1]
    with pytest.raises(AssertionError, match="beyond harvest fee"):
        compare_fee_arms(a, b)
    for field, value in (
        ("traits", {"other_trait": 0.6}),
        ("skills", {"trade": 0.0}),
    ):
        b = json.loads(json.dumps(p20["pre_offer_matching"]))
        b["matching"]["residents"][0][field] = value
        with pytest.raises(AssertionError, match="beyond harvest fee"):
            compare_fee_arms(a, b)
    b = json.loads(json.dumps(p20["pre_offer_matching"]))
    b["matching"]["scenario_policy"]["afternoon_purchase_order"] = "worker-first"
    with pytest.raises(AssertionError, match="beyond harvest fee"):
        compare_fee_arms(a, b)


def test_qa132_world_hunger_relief_tampering_is_detected_before_offers(
        tmp_path, monkeypatch):
    from app.experiments import renewable_economy
    p0 = _study(tmp_path / "p0", 0)
    original = renewable_economy.matched_pre_offer_manifest

    def changed_policy(store, world, *args, **kwargs):
        world.properties["paid_flour_hunger_relief"] = 0.10
        store.save_world(world)
        return original(store, world, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(renewable_economy, "matched_pre_offer_manifest", changed_policy)
        p20 = _study(tmp_path / "p20", 20)
    assert p0["pre_offer_matching"]["matching_sha256"] != (
        p20["pre_offer_matching"]["matching_sha256"]
    )
    with pytest.raises(AssertionError, match="beyond harvest fee"):
        compare_fee_arms(p0["pre_offer_matching"], p20["pre_offer_matching"])


def test_qa132_all_twelve_bodies_age_without_household_invitation(tmp_path):
    """H6 and H12 notice selectors must NOT affect ordinary unmet daily hunger."""
    observed = []
    for invitations in (6, 12):
        store = SQLiteStore(tmp_path / f"h{invitations}.sqlite3")
        store.initialize()
        world = WorldState(
            world_id="fixture", name="Paired daily needs",
            simulation_time=datetime(2035, 1, 1, tzinfo=timezone.utc),
            tick_duration_seconds=7200,
        )
        store.save_world(world)
        economy = EconomicEngine(store)
        household = HouseholdDemandMarket(store)
        ids = tuple(f"resident-{i:03d}" for i in range(12))
        for cid in ids:
            store.save_character(CharacterState(
                world_id=world.world_id, character_id=cid,
                name=cid, body=BodyState(location_id="north"),
            ))
            economy.create_wallet(world.world_id, cid, "RUB")
        for cid in ids[:invitations]:
            household.post_notice(
                world_id=world.world_id, buyer_id=cid,
                location_id="north", resource_type="flour", max_price_minor=125,
            )
        before = tuple(store.load_character(cid).body.hunger for cid in ids)
        with pytest.raises(ValueError, match="complete persisted"):
            household.advance_buyer_needs(
                world.world_id, 0, world.simulation_time, resident_ids=ids[:6],
            )
        assert all(store.load_character(cid).body.hunger == before[i]
                   for i, cid in enumerate(ids))
        assert household.advance_buyer_needs(
            world.world_id, 0, world.simulation_time, resident_ids=ids,
        ) == 12
        after = tuple(store.load_character(cid).body.hunger for cid in ids)
        assert household.advance_buyer_needs(
            world.world_id, 0, world.simulation_time, resident_ids=ids,
        ) == 0
        assert after == pytest.approx(tuple(
            min(1.0, h + 24 * NeedsEngine().rates.hunger_per_hour)
            for h in before
        ))
        with store._connect() as c:
            assert c.execute(
                "SELECT COUNT(*) AS n FROM household_daily_needs WHERE world_id=?",
                (world.world_id,),
            ).fetchone()["n"] == 12
        observed.append(after)
    assert observed[0] == observed[1]


@pytest.mark.parametrize("fee", [0, 20])
@pytest.mark.parametrize("quantity", [1, 2])
def test_actual_q1_q2_worker_consent_material_and_optional_signed_wage(
        tmp_path, fee, quantity):
    (store, world, people, _, seller, facility, natural, source,
     economy, compensation, contract, offer) = paid_case(tmp_path, fee=fee)
    HouseholdDemandMarket(store)
    EnterpriseEngine(store)
    action = _proposal(world, source, seller, facility, quantity=quantity)
    before = economy.get_account(seller.treasury_account_id).balance_minor
    result = _run(store, world, people, action, compensation)
    assert result.result.accepted
    observed = committed_economic_stages(store, world.world_id)
    assert observed["offers_persisted"] == 1
    assert observed["accepted_agreements"] == 1
    assert observed["committed_harvests"] == 1
    assert observed["committed_grain_units"] == quantity
    assert observed["harvest_wage_minor"] == fee
    assert observed["harvest_receipts"][0]["worker_id"] == "buyer"
    assert observed["harvest_receipts"][0]["agreement_id"] == offer.agreement_id
    assert economy.get_account(seller.treasury_account_id).balance_minor == before - fee
    assert economy.get_character_wallet(world.world_id, "buyer", "RUB").balance_minor == fee
    again = committed_economic_stages(store, world.world_id)
    assert again == observed  # read only and replay-safe


@pytest.mark.parametrize("fee", [0, 20])
def test_q6_is_real_bounded_source_and_action_not_theoretical_capacity(tmp_path, fee):
    (store, world, people, _, seller, facility, natural, old,
     economy, compensation, contract, _) = paid_case(tmp_path, fee=fee)
    source = natural.create_source(
        world.world_id, "town", "grain", "kg",
        capacity=6, initial_quantity=6, regeneration_per_day=0,
    )
    natural.advance_day(source.source_id, 0, world.simulation_time)
    offer = compensation.offer(
        organization_id=seller.organization_id, source_id=source.source_id,
        facility_id=facility.facility_id, manager_id="seller", worker_id="buyer",
        employment_contract_id=contract.contract_id, fee_minor=fee,
        occurred_at=world.simulation_time,
    )
    compensation.accept(offer.agreement_id, "buyer", world.simulation_time)
    HouseholdDemandMarket(store)
    EnterpriseEngine(store)
    result = _run(store, world, people, _proposal(
        world, source, seller, facility, quantity=6, action_id="real-q6",
    ), compensation)
    assert result.result.accepted
    observed = committed_economic_stages(store, world.world_id)
    assert observed["committed_grain_units"] == 6
    assert observed["harvest_wage_minor"] == fee
    assert natural.get_source(source.source_id).available_quantity == 0


def test_absent_worker_consent_and_zero_or_19_minor_do_not_create_payroll(tmp_path):
    for funds, consent in ((19, True), (0, True), (100, False)):
        case = tmp_path / f"funds-{funds}-consent-{consent}"
        (store, world, people, _, seller, facility, natural, source,
         economy, compensation, _, _) = paid_case(
            case, fee=20, funding=funds, consent=consent,
        )
        HouseholdDemandMarket(store)
        EnterpriseEngine(store)
        outcome = _run(store, world, people,
                       _proposal(world, source, seller, facility), compensation)
        assert not outcome.result.accepted
        stages = committed_economic_stages(store, world.world_id)
        assert stages["committed_harvests"] == 0
        assert stages["harvest_wage_minor"] == 0
        assert stages["committed_grain_units"] == 0
        assert natural.get_source(source.source_id).available_quantity == 5


def test_observer_fails_closed_on_forged_wage_journal(tmp_path):
    (store, world, people, _, seller, facility, _, source,
     _, compensation, _, _) = paid_case(tmp_path, fee=20)
    HouseholdDemandMarket(store)
    EnterpriseEngine(store)
    assert _run(store, world, people,
                _proposal(world, source, seller, facility), compensation).result.accepted
    with store._connect() as c:
        c.execute("""UPDATE economic_ledger_entries SET amount_minor=19
                     WHERE amount_minor=-20""")
    with pytest.raises(AssertionError, match="reconcile|employer -20"):
        committed_economic_stages(store, world.world_id)


def test_unavailable_source_and_separate_manager_worker_choice_are_not_core_denials(tmp_path):
    from types import SimpleNamespace
    from app.experiments.paid_timed_harvest import VoluntaryPaidHarvestScheduler
    from app.simulation.individual_economic_agency import HarvestChoice

    (store, world, people, _, seller, facility, natural, source,
     economy, compensation, contract, _) = paid_case(tmp_path, fee=20)
    job = SimpleNamespace(
        manager_id="seller", worker_id="buyer",
        organization_id=seller.organization_id, facility_id=facility.facility_id,
        contract_id=contract.contract_id,
    )

    class Decisions:
        def __init__(self, actor_to_decline):
            self.actor_to_decline = actor_to_decline

        def decide(self, request):
            return HarvestChoice(quantity=0 if request.actor_id == self.actor_to_decline
                                 else min(1, request.available_quantity))

    empty = natural.create_source(
        world.world_id, "town", "grain", "kg",
        capacity=6, initial_quantity=0, regeneration_per_day=0,
    )
    natural.advance_day(empty.source_id, 0, world.simulation_time)
    result = VoluntaryPaidHarvestScheduler(
        store, fee_minor=20, provider=Decisions("none"),
    ).run(world, job, empty.source_id, 0)
    assert result.source_unavailable
    assert not result.manager_declined
    assert not result.worker_declined
    assert not result.domain_rejected
    assert not result.offered

    for declining, expected in (("seller", "manager_declined"),
                                ("buyer", "worker_declined")):
        result = VoluntaryPaidHarvestScheduler(
            store, fee_minor=20, provider=Decisions(declining),
        ).run(world, job, source.source_id, 0)
        assert getattr(result, expected)
        assert result.offered == (declining == "buyer")
        assert not result.worker_accepted
        assert not result.domain_rejected
    assert natural.get_source(source.source_id).available_quantity == 5
    assert economy.get_character_wallet(world.world_id, "buyer", "RUB").balance_minor == 0


@pytest.mark.parametrize("energy,hunger,available", [
    (1.0, 0.0, 6),
    (0.1, 0.0, 6),
    (1.0, 0.96, 6),
    (1.0, 0.0, 0),
])
def test_default_harvest_policy_is_not_directly_fee_sensitive(
        energy, hunger, available):
    """Prospective causal caveat: fee is offered but not consulted by policy."""
    from app.experiments.paid_timed_harvest import ContractedHarvestOpportunity
    from app.simulation.individual_economic_agency import NeedsAwareHarvestProvider
    provider = NeedsAwareHarvestProvider()
    base = dict(
        actor_id="resident-006", source_id="local-source",
        location_id="north", facility_id="north-facility",
        organization_id="north-firm", resource_type="grain",
        available_quantity=available, own_local_quantity=0,
        desired_local_quantity=24, hunger=hunger, energy=energy,
        initiative=0.8, service_contract_id="contract",
    )
    p0 = ContractedHarvestOpportunity(**base, offered_fee_minor=0)
    p20 = ContractedHarvestOpportunity(**base, offered_fee_minor=20)
    assert provider.decide(p0) == provider.decide(p20)


def test_p0_authorized_with_zero_treasury_without_phantom_cash(tmp_path):
    (store, world, people, _, seller, facility, natural, source,
     economy, compensation, contract, _) = paid_case(
        tmp_path, fee=0, funding=0,
    )
    HouseholdDemandMarket(store)
    EnterpriseEngine(store)
    prior = economy.get_account(seller.treasury_account_id).balance_minor
    result = _run(store, world, people,
                  _proposal(world, source, seller, facility), compensation)
    assert result.result.accepted
    assert natural.get_source(source.source_id).available_quantity == 3
    stages = committed_economic_stages(store, world.world_id)
    assert stages["committed_grain_units"] == 2
    assert stages["harvest_wage_minor"] == 0
    assert stages["harvest_receipts"][0]["transaction_id"] is None
    assert economy.get_account(seller.treasury_account_id).balance_minor == prior

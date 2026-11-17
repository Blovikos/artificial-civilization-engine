"""Economist #98: worker consent, ledger, finite ownership and Core replay/rollback.

Do not count manager service or a mere work offer as harvest labor. These use
a genuine Biology finite source, Core shared clock and existing employment.
"""
from datetime import timedelta
import json

import pytest

from app.domain.models import ActionProposal, BodyState, CharacterState, PhysicalConditionState
from app.domain.organization import OrganizationRole
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.economy import EconomicEngine
from app.simulation.employment import EmploymentEngine
from app.simulation.engine import SimulationEngine
from app.simulation.harvest_compensation import (
    HarvestCompensationEngine, HarvestServiceError,
)
from app.simulation.organizations import OrganizationEngine
from app.simulation.timed_renewable_harvest import TimedRenewableHarvestAuthority
from test_timed_renewable_harvest import _case


def paid_case(tmp_path, *, fee=20, consent=True, funding=100):
    store, world, people, orgs, seller, _, sfac, _, natural, source = _case(tmp_path)
    econ = EconomicEngine(store)
    system = next(
        a for a in _accounts(store) if a["account_type"] == "system"
    )
    econ.create_wallet(world.world_id, "buyer", "RUB")
    econ._transfer(
        world.world_id, system["account_id"], seller.treasury_account_id,
        funding, "paid-harvest-test-capital", "experiment-funding",
        world.simulation_time,
    ) if funding else None
    worker = next(person for person in people if person.character_id == "buyer")
    worker.body.weight_kg = 70.0
    worker.body.physical_condition = PhysicalConditionState(
        skeletal_muscle_mass_kg=25.0, fat_mass_kg=15.0,
        strength_capacity=0.5, endurance_capacity=0.5,
    )
    store.save_character(worker)
    orgs.add_member(
        seller.organization_id, "seller", "buyer", OrganizationRole.WORKER,
        world.simulation_time,
    )
    labor = EmploymentEngine(store, econ)
    job = labor.post_job(
        world, "seller", seller.treasury_account_id, "Harvest service worker",
        3600, "RUB", employer_organization_id=seller.organization_id,
        workplace_location_id="town",
    )
    application = labor.apply(
        world.world_id, "buyer", job.job_id, world.simulation_time,
    )
    contract = labor.decide_application(
        application.application_id, "seller", True, world.simulation_time,
    )
    compensation = HarvestCompensationEngine(store)
    offered = compensation.offer(
        organization_id=seller.organization_id,
        source_id=source.source_id, facility_id=sfac.facility_id,
        manager_id="seller", worker_id="buyer",
        employment_contract_id=contract.contract_id,
        fee_minor=fee, occurred_at=world.simulation_time,
    )
    if consent:
        compensation.accept(offered.agreement_id, "buyer", world.simulation_time)
    return (store, world, people, orgs, seller, sfac, natural, source,
            econ, compensation, contract, offered)


def _accounts(store):
    with store._connect() as c:
        return c.execute(
            "SELECT * FROM economic_accounts ORDER BY account_id",
        ).fetchall()


def _proposal(world, source, seller, fac, *, action_id="paid-harvest-1", **changes):
    params = dict(
        source_id=source.source_id,
        organization_id=seller.organization_id,
        facility_id=fac.facility_id,
        local_day=0, quantity=2,
    )
    params.update(changes)
    return ActionProposal(
        action_id=action_id, world_id=world.world_id,
        actor_character_id="buyer", action_type="harvest_renewable",
        parameters=params,
    )


def _run(store, world, people, proposal, compensation, *, authority=None):
    return SimulationEngine(
        store, timed_harvest_authority=authority or
        TimedRenewableHarvestAuthority(compensation=compensation),
    ).step(world, next(p for p in people if p.character_id == "buyer"),
           proposal=proposal, world_characters=people)


def _counts(store):
    with store._connect() as c:
        return {
            name: c.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]
            for name in (
                "renewable_harvests", "timed_harvest_actions_v1",
                "harvest_service_payments_v1", "economic_transactions",
                "economic_ledger_entries", "organization_resources",
            )
        }


def test_worker_consent_commits_paid_real_grain_all_bodies_and_balanced_cash(tmp_path):
    (store, world, people, orgs, seller, fac, natural, source,
     econ, compensation, contract, offered) = paid_case(tmp_path)
    before = _counts(store)
    start = world.simulation_time
    prior_energy = [p.body.energy for p in people]
    treasury = econ.get_account(seller.treasury_account_id).balance_minor
    wallet = econ.get_character_wallet(world.world_id, "buyer", "RUB")
    assert wallet.balance_minor == 0
    result = _run(store, world, people,
                  _proposal(world, source, seller, fac), compensation)
    assert result.result.accepted
    assert world.simulation_time == start + timedelta(seconds=1800)
    assert world.simulation_tick == 1
    assert all(p.body.energy < old for p, old in zip(people, prior_energy))
    assert people[1].body.physical_condition.acute_fatigue > 0
    assert natural.audit_source(source.source_id)["harvested_quantity"] == 2
    assert natural.audit_source(source.source_id)["closing_quantity"] == 3
    assert sum(s.quantity for s in orgs.list_resources(seller.organization_id)) == 22
    assert econ.get_account(seller.treasury_account_id).balance_minor == treasury-20
    assert econ.get_character_wallet(world.world_id, "buyer", "RUB").balance_minor == 20
    after = _counts(store)
    for table in ("renewable_harvests", "timed_harvest_actions_v1",
                  "harvest_service_payments_v1", "economic_transactions"):
        assert after[table] == before[table]+1
    assert after["economic_ledger_entries"] == before["economic_ledger_entries"]+2
    with store._connect() as c:
        receipt = json.loads(c.execute(
            "SELECT receipt_json FROM harvest_service_payments_v1",
        ).fetchone()[0])
        tx = c.execute(
            """SELECT t.transaction_json FROM economic_transactions t
               WHERE t.transaction_id=?""",
            (receipt["transaction_id"],),
        ).fetchone()
        assert tx is not None
        payment = json.loads(tx["transaction_json"])
        assert (receipt["agreement_id"], receipt["amount_minor"],
                receipt["worker_id"], receipt["organization_id"]) == (
            offered.agreement_id, 20, "buyer", seller.organization_id,
        )
        assert (payment["debit_account_id"], payment["credit_account_id"]) == (
            seller.treasury_account_id, wallet.account_id,
        )
        assert receipt["employment_contract_id"] == contract.contract_id
        assert receipt["employer_account_id"] == seller.treasury_account_id
        assert receipt["worker_account_id"] == wallet.account_id
        assert receipt["currency"] == "RUB"
        assert receipt["harvest_event_id"]
        entries = c.execute(
            """SELECT entry_id,account_id,amount_minor FROM economic_ledger_entries
               WHERE transaction_id=?""", (receipt["transaction_id"],),
        ).fetchall()
        assert {r["entry_id"] for r in entries} == {
            receipt["debit_entry_id"], receipt["credit_entry_id"],
        }
        assert {(r["account_id"],r["amount_minor"]) for r in entries} == {
            (seller.treasury_account_id,-20), (wallet.account_id,20),
        }
        assert c.execute(
            "SELECT SUM(amount_minor) FROM economic_ledger_entries WHERE transaction_id=?",
            (receipt["transaction_id"],),
        ).fetchone()[0] == 0
        assert c.execute(
            "SELECT COUNT(*) FROM economic_ledger_entries WHERE transaction_id=?",
            (receipt["transaction_id"],),
        ).fetchone()[0] == 2
    assert all(store.load_character(p.character_id).body == p.body for p in people)


@pytest.mark.parametrize("fee", [0, 20])
def test_replay_after_restart_and_duplicate_day_do_not_pay_or_harvest_twice(
        tmp_path, fee):
    (store, world, people, orgs, seller, fac, natural, source,
     econ, compensation, _, _) = paid_case(tmp_path, fee=fee)
    proposal = _proposal(world, source, seller, fac)
    first = _run(store, world, people, proposal, compensation)
    assert first.result.accepted
    counts = _counts(store)
    last_time = world.simulation_time
    fresh = SQLiteStore(store.database_path)
    fresh.initialize()
    fresh_compensation = HarvestCompensationEngine(fresh)
    fresh_world = fresh.load_world(world.world_id)
    fresh_people = [fresh.load_character(p.character_id) for p in people]
    replay = _run(fresh, fresh_world, fresh_people, proposal, fresh_compensation)
    assert replay.result == first.result
    assert replay.events == []
    assert _counts(fresh) == counts
    assert fresh_world.simulation_time == last_time
    assert econ.get_character_wallet(world.world_id, "buyer", "RUB").balance_minor == fee
    with pytest.raises(ValueError, match="changed"):
        _run(fresh, fresh_world, fresh_people,
             _proposal(fresh_world, source, seller, fac, quantity=1),
             fresh_compensation)
    other = _run(fresh, fresh_world, fresh_people,
                 _proposal(fresh_world, source, seller, fac,
                           action_id="another-action-same-source"), fresh_compensation)
    assert not other.result.accepted
    assert _counts(fresh)["harvest_service_payments_v1"] == 1
    assert natural.audit_source(source.source_id)["closing_quantity"] == 3


def test_unpaid_worker_service_has_receipt_not_a_phantom_wage(tmp_path):
    (store, world, people, _, seller, fac, natural, source,
     econ, compensation, _, _) = paid_case(tmp_path, fee=0)
    before = _counts(store)
    result = _run(store, world, people,
                  _proposal(world, source, seller, fac), compensation)
    assert result.result.accepted
    assert _counts(store)["harvest_service_payments_v1"] == 1
    assert _counts(store)["economic_transactions"] == before["economic_transactions"]
    assert econ.get_character_wallet(world.world_id, "buyer", "RUB").balance_minor == 0
    with store._connect() as c:
        row = c.execute(
            "SELECT amount_minor,transaction_id FROM harvest_service_payments_v1",
        ).fetchone()
        assert row["amount_minor"] == 0 and row["transaction_id"] is None


def test_offer_and_manager_power_do_not_substitute_for_worker_consent(tmp_path):
    (store, world, people, _, seller, fac, natural, source,
     econ, compensation, contract, offered) = paid_case(tmp_path, consent=False)
    with pytest.raises(HarvestServiceError, match="Only the offered worker"):
        compensation.accept(offered.agreement_id, "seller", world.simulation_time)
    with pytest.raises(HarvestServiceError, match="Manager cannot"):
        compensation.offer(
            organization_id=seller.organization_id, source_id=source.source_id,
            facility_id=fac.facility_id, manager_id="seller", worker_id="seller",
            employment_contract_id=contract.contract_id, fee_minor=20,
            occurred_at=world.simulation_time,
        )
    before = _counts(store)
    denied = _run(store, world, people,
                  _proposal(world, source, seller, fac), compensation)
    assert not denied.result.accepted
    assert _counts(store)["renewable_harvests"] == before["renewable_harvests"]
    assert _counts(store)["harvest_service_payments_v1"] == 0
    assert econ.get_character_wallet(world.world_id, "buyer", "RUB").balance_minor == 0
    # A rejected attempt does not consume the opportunity to provide voluntary
    # consent for a NEW action ID, but cannot retroactively pay the old attempt.
    compensation.accept(offered.agreement_id, "buyer", world.simulation_time)
    accepted = _run(
        store, world, people,
        _proposal(world, source, seller, fac, action_id="accepted-after-refusal"),
        compensation,
    )
    assert accepted.result.accepted
    assert _counts(store)["harvest_service_payments_v1"] == 1


def test_no_treasury_liquidity_no_worker_wage_or_resource(tmp_path):
    (store, world, people, _, seller, fac, natural, source,
     econ, compensation, _, _) = paid_case(tmp_path, funding=0)
    before = _counts(store)
    result = _run(store, world, people,
                  _proposal(world, source, seller, fac), compensation)
    assert not result.result.accepted
    assert _counts(store)["renewable_harvests"] == before["renewable_harvests"]
    assert _counts(store)["harvest_service_payments_v1"] == 0
    assert natural.audit_source(source.source_id)["closing_quantity"] == 5


def test_fault_after_cash_material_writes_rolls_everything_back(tmp_path):
    (store, world, people, _, seller, fac, natural, source,
     econ, compensation, _, _) = paid_case(tmp_path)
    for index in range(8):
        resident = CharacterState(
            character_id=f"econ-rollback-{index}", world_id=world.world_id,
            name=f"Resident {index}", body=BodyState(location_id="town"),
        )
        store.save_character(resident)
        people.append(resident)
    assert len(people) == 12
    before = _counts(store)
    world_prior = world.model_dump_json()
    bodies_before = [p.body.model_dump_json() for p in people]
    treasury = econ.get_account(seller.treasury_account_id).balance_minor

    class AfterWageFailure(TimedRenewableHarvestAuthority):
        def settle(self, *args):
            super().settle(*args)
            raise RuntimeError("fault injected after payroll and material")

    with pytest.raises(RuntimeError, match="fault injected"):
        _run(store, world, people,
             _proposal(world, source, seller, fac),
             compensation,
             authority=AfterWageFailure(compensation=compensation))
    assert world.model_dump_json() == world_prior
    assert [p.body.model_dump_json() for p in people] == bodies_before
    assert _counts(store) == before
    assert natural.audit_source(source.source_id)["closing_quantity"] == 5
    assert econ.get_account(seller.treasury_account_id).balance_minor == treasury
    assert store.get_action_result("paid-harvest-1") is None


def _transfer_counts(store):
    # A failed action still records a replay-safe rejected attempt and generic
    # rejection tick. It must NOT create a second material or payroll receipt.
    return {name: value for name, value in _counts(store).items()
            if name != "timed_harvest_actions_v1"}


@pytest.mark.parametrize("fee", [0, 20])
def test_forged_harvest_day_cannot_reopen_paid_service_or_owned_stack(tmp_path, fee):
    """QA P2 regression: SQL day changes, immutable harvest receipt stays day zero."""
    (store, world, people, _, seller, fac, natural, source,
     econ, compensation, contract, offer) = paid_case(tmp_path, fee=fee)
    first = _run(store, world, people,
                 _proposal(world, source, seller, fac), compensation)
    assert first.result.accepted
    with store._connect() as c:
        c.execute(
            """UPDATE renewable_harvests SET day=999
               WHERE source_id=? AND organization_id=? AND day=0""",
            (source.source_id, seller.organization_id),
        )
        row = c.execute(
            """SELECT day,harvest_json FROM renewable_harvests
               WHERE source_id=? AND organization_id=?""",
            (source.source_id, seller.organization_id),
        ).fetchone()
        assert row["day"] == 999
        assert json.loads(row["harvest_json"])["day"] == 0
    counts = _transfer_counts(store)
    remaining = natural.get_source(source.source_id).available_quantity
    treasury = econ.get_account(seller.treasury_account_id).balance_minor
    wallet = econ.get_character_wallet(world.world_id, "buyer", "RUB").balance_minor
    second = _run(store, world, people,
                  _proposal(world, source, seller, fac,
                            action_id="forged-sql-harvest-day"), compensation)
    assert not second.result.accepted
    assert _transfer_counts(store) == counts
    assert natural.get_source(source.source_id).available_quantity == remaining
    assert econ.get_account(seller.treasury_account_id).balance_minor == treasury
    assert econ.get_character_wallet(world.world_id, "buyer", "RUB").balance_minor == wallet


def test_past_wage_ledger_tampering_prevents_new_service_reuse(tmp_path):
    (store, world, people, _, seller, fac, natural, source,
     econ, compensation, contract, offer) = paid_case(tmp_path)
    assert _run(store, world, people,
                _proposal(world, source, seller, fac), compensation).result.accepted
    with store._connect() as c:
        c.execute(
            """UPDATE economic_ledger_entries SET amount_minor=0
               WHERE transaction_id=(
                 SELECT transaction_id FROM harvest_service_payments_v1 LIMIT 1)
               AND amount_minor=-20"""
        )
    before = _transfer_counts(store)
    second = _run(store, world, people,
                  _proposal(world, source, seller, fac,
                            action_id="bad-history-new-action"), compensation)
    assert not second.result.accepted
    assert _transfer_counts(store) == before
    assert natural.get_source(source.source_id).available_quantity == 3


@pytest.mark.parametrize("funding", [0, 19])
def test_underfunded_twenty_minor_service_cannot_create_wage_or_inventory(
        tmp_path, funding):
    (store, world, people, _, seller, fac, natural, source,
     econ, compensation, _, _) = paid_case(tmp_path, funding=funding)
    before = _transfer_counts(store)
    declined = _run(store, world, people,
                    _proposal(world, source, seller, fac), compensation)
    assert not declined.result.accepted
    assert _transfer_counts(store) == before
    assert natural.get_source(source.source_id).available_quantity == 5
    assert econ.get_character_wallet(world.world_id, "buyer", "RUB").balance_minor == 0


def test_other_organization_cannot_claim_worker_service_or_original_stack(tmp_path):
    (store, world, people, orgs, seller, fac, natural, source,
     econ, compensation, contract, offer) = paid_case(tmp_path)
    rival = orgs.create_organization(
        world.world_id, "seller", "Second independent company",
        "RUB", occurred_at=world.simulation_time,
    )
    rival_facility = orgs.register_facility(
        rival.organization_id, "seller", "town", "Rival plot",
        "mill", occurred_at=world.simulation_time,
    )
    counts = _transfer_counts(store)
    treasury = econ.get_account(seller.treasury_account_id).balance_minor
    result = _run(
        store, world, people,
        _proposal(world, source, seller, fac, action_id="wrong-employer",
                  organization_id=rival.organization_id,
                  facility_id=rival_facility.facility_id),
        compensation,
    )
    assert not result.result.accepted
    assert _transfer_counts(store) == counts
    assert natural.get_source(source.source_id).available_quantity == 5
    assert econ.get_account(seller.treasury_account_id).balance_minor == treasury
    assert econ.get_character_wallet(world.world_id, "buyer", "RUB").balance_minor == 0


def test_active_contract_and_co_location_revocation_fail_closed(tmp_path):
    (store, world, people, _, seller, fac, natural, source,
     econ, compensation, contract, _) = paid_case(tmp_path)
    labor = EmploymentEngine(store, econ)
    labor.terminate(contract.contract_id, "buyer", world.simulation_time)
    prior = _counts(store)
    result = _run(store, world, people,
                  _proposal(world, source, seller, fac), compensation)
    assert not result.result.accepted
    assert _counts(store)["renewable_harvests"] == prior["renewable_harvests"]

    store2, world2, people2, _, seller2, fac2, nature2, source2, _, pay2, _, _ = (
        paid_case(tmp_path / "far")
    )
    remote = next(p for p in people2 if p.character_id == "buyer")
    remote.body.location_id = "elsewhere"
    store2.save_character(remote)
    denied = _run(
        store2, world2, people2,
        _proposal(world2, source2, seller2, fac2),
        pay2,
    )
    assert not denied.result.accepted
    assert nature2.audit_source(source2.source_id)["closing_quantity"] == 5


@pytest.mark.parametrize("invites", [6, 12])
def test_six_firm_optional_economic_chain_has_twelve_real_bodies_and_owned_receipts(
        tmp_path, invites):
    from app.experiments.renewable_economy import renewable_trial
    from test_twelve_resident_food_market import study_options

    output = tmp_path / "world"
    report = renewable_trial(
        output=output, **(study_options(invites) | {
            "timed_harvest_fee_minor": 20, "harvest_reserve_batches": 4,
        }),
    )
    assert report["resident_population"] == 12
    assert report["invited_paid_food_buyers"] == invites
    assert report["timed_harvest_research_status"].startswith("engineering_only")
    assert report["money_conserved"]
    assert all(d["observed_residents"] == 12 for d in report["daily"])
    total_harvest_actions = sum(d["timed_harvest_actions"] for d in report["daily"])
    assert sum(d["harvest_wages_paid_minor"] for d in report["daily"]) == (
        20 * total_harvest_actions
    )
    with SQLiteStore(output / "renewable.sqlite3")._connect() as c:
        committed = c.execute(
            "SELECT COUNT(*) FROM harvest_service_payments_v1",
        ).fetchone()[0]
        assert committed == total_harvest_actions
        assert c.execute("SELECT COUNT(*) FROM employment_contracts").fetchone()[0] == 6
        assert c.execute("SELECT COUNT(*) FROM character_snapshots").fetchone()[0] == 12
        assert c.execute(
            "SELECT COUNT(*) FROM household_demand_notices",
        ).fetchone()[0] == invites
        for tx in c.execute(
            """SELECT transaction_id,SUM(amount_minor) AS net
               FROM economic_ledger_entries GROUP BY transaction_id"""
        ):
            assert tx["net"] == 0


def test_real_harvest_stack_funds_workshop_output_local_sale_and_paid_meal(tmp_path):
    """Full chain, with initial grain sold to ANOTHER company before harvest.

    Production must consume the newly harvested company-owned source stack,
    not a free opening grant. Every subsequent sale/eating step has its own
    authoritative receipt and every minor unit has a balanced journal.
    """
    from app.domain.organization import (
        Organization, OrganizationProductionStatus,
    )
    from app.domain.production import ProductionRecipe, ResourceRequirement
    from app.simulation.enterprise import EnterpriseEngine
    from app.simulation.autonomous_households import AutonomousHouseholdScheduler
    from app.simulation.household_market import HouseholdDemandMarket

    (store, world, people, orgs, seller, fac, natural, source,
     econ, compensation, contract, _) = paid_case(tmp_path, funding=100)
    customer = next(p for p in people if p.character_id == "customer")
    customer.body.hunger = 0.75
    store.save_character(customer)
    total_money_before = sum(a["balance_minor"] for a in _accounts(store))
    market = EnterpriseEngine(store)

    # The firm has 20 units of legacy stock from the shared test fixture.
    # Sell ALL of it through a real purchased enterprise offer so subsequent
    # production is impossible without a new time-bearing harvest.
    with store._connect() as c:
        other_org = Organization.model_validate_json(c.execute(
            "SELECT organization_json FROM organizations WHERE organization_id<>?",
            (seller.organization_id,),
        ).fetchone()["organization_json"])
        other_facility = c.execute(
            "SELECT facility_id FROM organization_facilities WHERE organization_id=?",
            (other_org.organization_id,),
        ).fetchone()["facility_id"]
    old_grain = next(s for s in orgs.list_resources(seller.organization_id)
                     if s.resource_type == "grain")
    offered = market.post_offer(
        seller.organization_id, "seller", old_grain.stack_id, 20, 1,
        world.simulation_time,
    )
    market.purchase(
        offered.offer_id, "buyer", 20, world.simulation_time,
        "move-opening-grain-to-different-org",
        other_org.organization_id, other_facility,
    )
    assert not [s for s in orgs.list_resources(seller.organization_id)
                if s.resource_type == "grain"]

    step = _run(store, world, people,
                _proposal(world, source, seller, fac), compensation)
    assert step.result.accepted
    with store._connect() as c:
        harvest = json.loads(c.execute(
            "SELECT receipt_json FROM timed_harvest_actions_v1",
        ).fetchone()["receipt_json"])
    grain = next(s for s in orgs.list_resources(seller.organization_id)
                 if s.resource_type == "grain")
    assert grain.stack_id == harvest["resulting_stack_id"]
    assert grain.quantity == 2 and grain.inventory_cost_minor is None

    # A real accepted production shift pays the worker again for additional
    # confirmed work (100 seconds) and converts exactly two harvested kg.
    recipe = ProductionRecipe(
        recipe_id="harvested-grain-only", name="Mill verified harvested grain",
        inputs=[ResourceRequirement(resource_type="grain", quantity=2, unit="kg")],
        output_resource_type="flour", output_name="Flour",
        output_quantity=1, output_unit="units", duration_seconds=100,
        required_facility_type="mill",
    )
    order = orgs.start_production(
        seller.organization_id, "seller", fac.facility_id, recipe,
        required_labor_seconds=100,
        idempotency_key="actual-harvested-grain-workshop", occurred_at=world.simulation_time,
    )
    worker = next(p for p in people if p.character_id == "buyer")
    production = SimulationEngine(
        store, employment_engine=EmploymentEngine(store, econ),
    ).step(
        world, worker,
        proposal=ActionProposal(
            action_id="work-from-real-harvest", world_id=world.world_id,
            actor_character_id="buyer", action_type="work",
            parameters={
                "contract_id": contract.contract_id, "duration_seconds": 100,
                "production_order_id": order.order_id,
            },
        ),
        world_characters=people,
    )
    assert production.result.accepted
    assert orgs.get_order(order.order_id).status == OrganizationProductionStatus.COMPLETED
    assert not [s for s in orgs.list_resources(seller.organization_id)
                if s.resource_type == "grain"]
    flour = next(s for s in orgs.list_resources(seller.organization_id)
                 if s.resource_type == "flour")
    assert flour.quantity == 1 and flour.unit == "units"

    # The local household voluntarily pays from its own funded wallet;
    # the market credits this same producing firm's actual treasury.
    before_customer_cash = econ.get_character_wallet(
        world.world_id, "customer", "RUB",
    ).balance_minor
    listing = market.post_offer(
        seller.organization_id, "seller", flour.stack_id, 1, 30,
        world.simulation_time,
    )
    purchase = market.purchase(
        listing.offer_id, "customer", 1,
        world.simulation_time, "real-harvested-flour-sale",
    )
    assert purchase.amount_minor == 30
    assert econ.get_character_wallet(
        world.world_id, "customer", "RUB",
    ).balance_minor == before_customer_cash-30
    household = AutonomousHouseholdScheduler(store)
    assert household._request(world.world_id, "customer", 0).owned_paid_flour == 1
    hunger_before = store.load_character("customer").body.hunger
    consumed = household.run_morning_paid_meals(
        world.world_id, 0, world.simulation_time, ["customer"], world=world,
    )
    assert consumed == 1
    assert HouseholdDemandMarket(store).consumed_by_type(world.world_id)["flour:units"] == 1
    assert store.load_character("customer").body.hunger < hunger_before
    assert natural.audit_source(source.source_id)["harvested_quantity"] == 2
    assert natural.audit_source(source.source_id)["closing_quantity"] == 3
    assert sum(a["balance_minor"] for a in _accounts(store)) == total_money_before
    with store._connect() as c:
        # enterprise_purchases persists the purchase receipt as JSON, not
        # a denormalized received_stack_id column.
        assert sum(
            json.loads(row["purchase_json"])["received_stack_id"]
            == purchase.received_stack_id
            for row in c.execute("SELECT purchase_json FROM enterprise_purchases")
        ) == 1
        assert c.execute(
            "SELECT COUNT(*) FROM household_food_consumption WHERE buyer_character_id='customer'",
        ).fetchone()[0] == 1
        assert all(row["net"] == 0 and row["n"] == 2 for row in c.execute(
            """SELECT transaction_id,SUM(amount_minor) net,COUNT(*) n
               FROM economic_ledger_entries GROUP BY transaction_id"""
        ))

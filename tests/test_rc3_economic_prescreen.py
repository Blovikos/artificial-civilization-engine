"""#160 / Research RC3: independent five-arm opening and real economy negatives.

All five fixtures STOP at the immutable pre-offer snapshot. No 30-day
simulation, no 80-world cohort, no policy change to improve outcomes.
"""
from copy import deepcopy
from dataclasses import replace
import json

import pytest

from app.experiments.rc3_economic_prescreen import (
    ARMS, PAIRS, _hash, compare_rc3_opening_arms,
)
from app.experiments.rc3_economic_receipts import audited_rc3_economic_joins
from app.experiments.paired_market_opportunities import (
    PairedMarketOrder, compare_pre_treatment_books,
)
from app.experiments.paid_harvest_economic_audit import committed_economic_stages
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.economy import EconomicEngine
from app.simulation.enterprise import EnterpriseEngine
from app.simulation.household_market import HouseholdDemandMarket
from app.simulation.individual_economic_agency import HarvestChoice
from app.simulation.organizations import OrganizationEngine
from test_paid_timed_harvest_integration import paid_case, _proposal, _run
from test_paired_market_opportunities import _offer
from test_six_firm_transactional_time import _six_firms
from test_v3_economic_slots import _reach


@pytest.fixture(scope="module")
def five_openings(tmp_path_factory):
    root = tmp_path_factory.mktemp("rc3-five-openings")
    manifests, fixtures = {}, {}
    for arm, (fee, invites, regeneration) in ARMS.items():
        fixture = _six_firms(root / arm, fee=fee, h=invites, regeneration=regeneration)
        fixtures[arm] = fixture
        manifests[arm] = json.loads(
            (root / arm / "paid-harvest-pre-offer.json").read_text(encoding="utf-8")
        )
        with fixture.store._connect() as c:
            for table in (
                "harvest_service_agreements_v1", "harvest_service_payments_v1",
                "renewable_harvests", "enterprise_purchases",
            ):
                if table == "renewable_harvests":
                    count = c.execute("SELECT COUNT(*) AS n FROM renewable_harvests").fetchone()["n"]
                else:
                    count = c.execute(
                        f"SELECT COUNT(*) AS n FROM {table} WHERE world_id=?",
                        (fixture.world.world_id,),
                    ).fetchone()["n"]
                assert count == 0
    return manifests, fixtures


def _changed(original, arm, mutate):
    manifests = deepcopy(original)
    matching = manifests[arm]["matching"]
    mutate(matching)
    # Recompute digest: differences must be caught even with a valid hash.
    manifests[arm]["matching_sha256"] = _hash(matching)
    return manifests


def test_five_independent_rc3_pre_offer_scenarios_freeze_exact_single_factors(five_openings):
    manifests, fixtures = five_openings
    audit = compare_rc3_opening_arms(manifests)
    assert audit["matched"] and audit["pair_count"] == 5
    assert {(x["left"], x["right"], x["only_allowed_difference"]) for x in audit["pairs"]} == set(PAIRS)
    assert all(x["opening_listings"] == 0 for x in audit["pairs"])
    assert fixtures["V3-U6"].invited_buyers < fixtures["V3-U12"].invited_buyers
    assert fixtures["V3-P12-R0"].harvest_fee_minor == 20
    assert all(len(f.residents) == 12 and len(f.jobs) == 6 for f in fixtures.values())
    # Each fixture is built in a new SQLite DB; UUID handles are intentionally different.
    assert (manifests["V3-U12"]["raw_references"]
            != manifests["V3-P12"]["raw_references"])
    assert not any("secret" in json.dumps(x).lower()
                   for x in audit["pairs"])


@pytest.mark.parametrize("arm,mutation,diagnostic", [
    ("V3-P12", "body", r"matching\.residents\[11\]\.body\.hunger"),
    ("V3-P12", "traits", r"matching\.residents\[11\]\.traits"),
    ("V3-P12", "nutrition", r"matching\.world_state\.properties\.paid_flour_hunger_relief"),
    ("V3-P12", "provider", r"matching\.scenario_policy\.providers\.resident\.configuration"),
    ("V3-P12", "retail_price", r"matching\.scenario_policy\.adaptive_initial_price_minor"),
    ("V3-P12-R0", "inventory", r"matching\.jobs\[0\]\.inventory"),
    ("V3-U6", "existing_notice", r"matching\.notices\[0\]\.max_price_minor"),
    ("V3-P6", "worker_role", r"ledger, employment or finite opening stock"),
    ("V3-P12-R0", "opening_source", r"ledger, employment or finite opening stock"),
    ("V3-U12", "opening_cash", r"ledger, employment or finite opening stock"),
])
def test_rc3_non_treatment_mutations_rejected_before_outcomes(
        five_openings, arm, mutation, diagnostic):
    original, _ = five_openings
    def change(m):
        if mutation == "body":
            m["residents"][11]["body"]["hunger"] = 0.77
        elif mutation == "traits":
            m["residents"][11]["traits"]["initiative"] = 0.123
        elif mutation == "nutrition":
            m["world_state"]["properties"]["paid_flour_hunger_relief"] = 0.12
        elif mutation == "provider":
            m["scenario_policy"]["providers"]["resident"]["configuration"] = "tampered"
        elif mutation == "retail_price":
            m["scenario_policy"]["adaptive_initial_price_minor"] = 94
        elif mutation == "inventory":
            m["jobs"][0]["inventory"].append({
                "locality": "north", "resource": "flour", "unit": "units",
                "quantity": 99, "known_cost_minor": None,
            })
        elif mutation == "existing_notice":
            m["notices"][0]["max_price_minor"] = 120
        elif mutation == "worker_role":
            worker = m["jobs"][0]["worker"]
            m["jobs"][0]["roles"][worker] = "manager"
        elif mutation == "opening_source":
            m["jobs"][0]["source"]["available"] = 5
        elif mutation == "opening_cash":
            m["jobs"][0]["treasury_minor"] = 2299
    with pytest.raises(AssertionError, match=diagnostic):
        compare_rc3_opening_arms(_changed(original, arm, change))


def test_rc3_rejects_damaged_manifest_and_wrong_arm_grid(five_openings):
    original, _ = five_openings
    with pytest.raises(AssertionError, match="exactly the five"):
        compare_rc3_opening_arms({k: v for k, v in original.items() if k != "V3-U6"})
    bad = deepcopy(original)
    bad["V3-P12"]["matching"]["residents"][11]["body"]["hunger"] = 0.55
    with pytest.raises(AssertionError, match="untrusted pre-offer manifest digest"):
        compare_rc3_opening_arms(bad)
    bad = deepcopy(original)
    bad["V3-P6"]["treatment_fee_minor"] = 0
    with pytest.raises(AssertionError, match="unexpected offered fee"):
        compare_rc3_opening_arms(bad)


def test_uuid_reversed_equal_price_sellers_have_same_local_public_priority():
    left = PairedMarketOrder({"raw-zzz": "resident-000", "raw-aaa": "resident-003"})
    right = PairedMarketOrder({"other-aaa": "resident-000", "other-zzz": "resident-003"})
    a = [_offer("raw-aaa", "aaa", price=95), _offer("raw-zzz", "zzz", price=95)]
    b = [_offer("other-aaa", "zzz", price=95), _offer("other-zzz", "aaa", price=95)]
    assert [x.offer_id for x in left.sort_offers(a)] == ["zzz", "aaa"]
    assert [x.offer_id for x in right.sort_offers(b)] == ["zzz", "aaa"]
    assert compare_pre_treatment_books(left, a, right, b)["matched"]


@pytest.mark.parametrize("fee,funds,accepted", [
    (0, 0, True), (20, 0, False), (20, 19, False), (20, 20, True),
])
def test_authorized_worker_q1_zero_or_balanced_funded_wage_without_free_grain(
        tmp_path, fee, funds, accepted):
    (store, world, people, _, seller, facility, nature, source,
     economy, compensation, _, _) = paid_case(
        tmp_path, fee=fee, funding=funds,
    )
    HouseholdDemandMarket(store)
    EnterpriseEngine(store)
    before = economy.get_account(seller.treasury_account_id).balance_minor
    result = _run(store, world, people,
                  _proposal(world, source, seller, facility, quantity=1),
                  compensation)
    assert result.result.accepted is accepted
    stages = committed_economic_stages(store, world.world_id)
    assert stages["committed_harvests"] == int(accepted)
    assert stages["committed_grain_units"] == int(accepted)
    assert stages["harvest_wage_minor"] == (fee if accepted else 0)
    assert nature.get_source(source.source_id).available_quantity == 5 - int(accepted)
    assert economy.get_account(seller.treasury_account_id).balance_minor == (
        before - (fee if accepted else 0)
    )
    if accepted:
        assert (stages["harvest_receipts"][0]["transaction_id"] is None) == (fee == 0)


def test_rc3_committed_harvest_finite_source_firm_stack_and_wage_reopen(tmp_path):
    f = _six_firms(tmp_path / "one-real-harvest", fee=20, h=12, regeneration=0)
    runner = f.dispatcher()
    _reach(runner, "harvest")
    runner.economic.harvest_policy.provider = type("Consent", (), {
        "decide": lambda self, req: HarvestChoice(quantity=1, reason="Independent q1 choice")
    })()
    outcome = runner.step()
    assert outcome.status == "committed"
    verified = audited_rc3_economic_joins(f.store, f.world.world_id)
    assert len(verified["finite_harvest_joins"]) == 1
    receipt = verified["finite_harvest_joins"][0]
    assert receipt["quantity"] == 1 and receipt["fee_minor"] == 20
    assert receipt["wage_transaction_id"] is not None
    assert verified["wages_minor"] == 20
    assert sum(x["harvested_quantity"] for x in verified["source_conservation"]) == 1
    reopened = SQLiteStore(f.store.database_path)
    assert audited_rc3_economic_joins(reopened, f.world.world_id) == verified


def test_rc3_paid_and_eaten_requires_own_purchase_timed_eat_and_event(tmp_path):
    f = _six_firms(tmp_path / "one-real-meal", fee=0, h=6, regeneration=0)
    job = sorted(f.jobs, key=lambda x: x.manager_id)[0]
    # Explicit test-only endowed retail stock; DO NOT call this endogenous production.
    OrganizationEngine(f.store).issue_resource(
        job.organization_id, job.manager_id, job.facility_id,
        "flour", "Auditable test-only flour", 6, "units",
        "rc3_test_only_explicit_initial_endowment", f.world.simulation_time,
    )
    hungry = f.store.load_character("resident-000")
    hungry.body.hunger = 0.6
    f.store.save_character(hungry)
    runner = f.dispatcher()
    _reach(runner, "prework_market")
    for _ in range(12):
        runner.step()  # Six listing proposals, then six independent buyer decisions.
    outcome = runner.step()  # First actual consumption action, 1800 seconds.
    assert outcome.operation == "eat" and outcome.status == "committed"
    verified = audited_rc3_economic_joins(f.store, f.world.world_id)
    meals = verified["paid_and_eaten_joins"]
    assert len(meals) == 1 and meals[0]["resident_slot"] == "resident-000"
    assert meals[0]["payment_transaction_id"] and meals[0]["eat_event_id"]
    assert meals[0]["duration_seconds"] == 1800
    assert verified["personal_purchase_joins"]
    reopened = SQLiteStore(f.store.database_path)
    assert audited_rc3_economic_joins(reopened, f.world.world_id) == verified
    with reopened._connect() as c:
        c.execute(
            """INSERT INTO household_food_consumption VALUES (?,?,?,?,?)""",
            (f.world.world_id, "resident-000", 1, "flour", 1),
        )
    with pytest.raises(AssertionError, match="Unattested food consumption|Paid flour meals exceed"):
        audited_rc3_economic_joins(reopened, f.world.world_id)

def test_rc3_production_count_needs_real_paid_work_and_output(tmp_path):
    from app.simulation.individual_economic_agency import WorkChoice

    f = _six_firms(tmp_path / "real-production", fee=0, h=12, regeneration=0)
    runner = f.dispatcher()
    _reach(runner, "work")
    runner.economic.work_policy = type("IndependentWorkConsent", (), {
        "decide": lambda self, request: WorkChoice(
            action="work", reason="Independent worker accepts actual paid shift",
        ),
    })()
    before = audited_rc3_economic_joins(f.store, f.world.world_id)
    assert before["production_receipts"] == []
    result = runner.step()
    assert result.operation == "work" and result.status == "committed"
    assert result.action_id is not None
    audited = audited_rc3_economic_joins(f.store, f.world.world_id)
    assert len(audited["production_receipts"]) == 1
    product = audited["production_receipts"][0]
    assert product["output_type"] == "flour"
    assert product["output_quantity"] > 0
    with f.store._connect() as c:
        labor = c.execute(
            "SELECT COUNT(*) AS n FROM organization_labor_contributions WHERE order_id=?",
            (product["order_id"],),
        ).fetchone()["n"]
        work = c.execute(
            "SELECT COUNT(*) AS n FROM production_payroll_attributions WHERE order_id=?",
            (product["order_id"],),
        ).fetchone()["n"]
        output = c.execute(
            "SELECT 1 FROM organization_resources WHERE stack_id=? AND organization_id=?",
            (product["output_stack_id"], product["organization_id"]),
        ).fetchone()
    assert labor >= 1 and work >= 1 and output is not None
    restarted = SQLiteStore(f.store.database_path)
    assert audited_rc3_economic_joins(restarted, f.world.world_id) == audited


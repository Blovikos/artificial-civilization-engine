"""Issue #138: real local price ties cannot use incidental offer UUIDs."""
import json

import pytest

from app.domain.enterprise import EnterpriseOffer, EnterprisePurchase
from app.experiments.civilization import ExperimentConfig, audit, initialize
from app.experiments.paired_market_opportunities import (
    POLICY_VERSION, PairedMarketOrder, compare_pre_treatment_books,
)
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.autonomous_households import (
    FoodReservePlanningProvider, HouseholdRequest, NeedsBasedHouseholdProvider,
)
from app.simulation.economy import EconomicEngine
from app.simulation.enterprise import EnterpriseEngine
from app.simulation.household_market import HouseholdDemandMarket
from app.simulation.organizations import OrganizationEngine


def _offer(org, token, *, price=95, available=2, key=None):
    return EnterpriseOffer(
        offer_id=token, world_id="paired-seed-77",
        seller_organization_id=org, stack_id="stack-" + token,
        location_id="north", resource_type="flour", name="Flour",
        unit="units", quantity=2, remaining_quantity=available,
        unit_price_minor=price, currency="RUB",
        idempotency_key=key or "enterprise-decision:adaptive:0:" + org,
    )


def test_equal_price_opportunity_priority_ignores_independent_shuffled_uuids():
    left = PairedMarketOrder({"random-org-0": "resident-000",
                              "random-org-3": "resident-003"})
    right = PairedMarketOrder({"different-org-0": "resident-000",
                               "different-org-3": "resident-003"})
    a = [_offer("random-org-0", "z-last"), _offer("random-org-3", "a-first")]
    b = [_offer("different-org-3", "z-first"), _offer("different-org-0", "a-last")]
    assert [x.offer_id for x in sorted(a, key=lambda x: (x.unit_price_minor, x.offer_id))] == [
        "a-first", "z-last",
    ]
    assert [x.offer_id for x in left.sort_offers(a)] == ["z-last", "a-first"]
    assert [x.offer_id for x in right.sort_offers(b)] == ["a-last", "z-first"]
    comparison = compare_pre_treatment_books(left, a, right, b)
    assert comparison["matched"]
    assert comparison["schema"] == POLICY_VERSION
    assert comparison["same_price_seller_priority"] == ["resident-000", "resident-003"]
    assert left.opportunity_sha256(a) == right.opportunity_sha256(b)
    serialized = json.dumps(left.opportunity_book(a))
    assert "random-org" not in serialized
    assert "z-last" not in serialized
    assert "stack-z" not in serialized


def test_both_private_builtin_food_policies_choose_same_public_seller_not_uuid():
    order = PairedMarketOrder({"A": "resident-000", "B": "resident-003"})
    offers = [_offer("B", "a"), _offer("A", "z")]
    request = HouseholdRequest(
        character_id="resident-006", location_id="north", day=0,
        hunger=0.9, wallet_minor=95, owned_paid_flour=0, offers=offers,
    )
    for provider in (NeedsBasedHouseholdProvider(offer_order=order.sort_offers),
                     FoodReservePlanningProvider(offer_order=order.sort_offers)):
        assert provider.decide(request).offer_id == "z"
    # Price still dominates seller: this policy does not override affordability.
    cheaper = _offer("B", "new", price=90)
    changed = request.model_copy(update={"offers": [offers[1], cheaper]})
    assert NeedsBasedHouseholdProvider(order.sort_offers).decide(changed).offer_id == "new"


def test_ambiguous_or_unknown_opportunities_fail_closed_before_purchase():
    rank = PairedMarketOrder({"A": "resident-000"})
    with pytest.raises(AssertionError, match="undeclared"):
        rank.sort_offers([_offer("B", "unknown")])
    with pytest.raises(AssertionError, match="Ambiguous equal-price"):
        rank.sort_offers([_offer("A", "x"), _offer("A", "y")])
    with pytest.raises(ValueError, match="unique"):
        PairedMarketOrder({"A": "resident-000", "B": "resident-000"})
    with pytest.raises(AssertionError, match="pre-treatment market"):
        compare_pre_treatment_books(
            rank, [_offer("A", "a")], rank, [_offer("A", "b", available=1)],
        )
    with pytest.raises(AssertionError, match="pre-treatment market"):
        compare_pre_treatment_books(
            rank, [_offer("A", "a")], rank, [_offer("A", "b", price=96)],
        )


def test_firm_own_offer_and_stock_priority_cannot_use_random_ids():
    one = PairedMarketOrder({"org-alpha": "resident-000"})
    local = [
        _offer("org-alpha", "z", key="listing:day:1:org-alpha"),
        _offer("org-alpha", "a", key="listing:day:0:org-alpha"),
    ]
    views = [
        {"offer_id": o.offer_id, "resource_type": "flour",
         "remaining_quantity": 2, "unit_price_minor": 95}
        for o in local
    ]
    assert [x["offer_id"] for x in one.sort_owned_offer_views(views, local)] == ["a", "z"]
    # Reversing arbitrary offer handles must not reverse initiative priority.
    permuted = [o.model_copy(update={
        "offer_id": ("z" if o.offer_id == "a" else "a"),
    }) for o in local]
    new_views = [{**row, "offer_id": ("z" if row["offer_id"] == "a" else "a")}
                 for row in views]
    assert [one.key(o)[2] for o in one.sort_offers(local)] == [
        one.key(o)[2] for o in one.sort_offers(permuted)
    ]
    assert [x["offer_id"] for x in one.sort_owned_offer_views(
        new_views, permuted,
    )] == ["z", "a"]
    stock_a = {"stack_id": "z", "resource_type": "flour", "unit": "units",
               "quantity": 3, "reserved_quantity": 0, "available_quantity": 3}
    stock_b = {"stack_id": "a", "resource_type": "flour", "unit": "units",
               "quantity": 2, "reserved_quantity": 0, "available_quantity": 2}
    assert [x["quantity"] for x in one.sort_own_stock_views(
        [stock_a, stock_b],
    )] == [2, 3]
    with pytest.raises(AssertionError, match="Ambiguous equal firm stock"):
        one.sort_own_stock_views([stock_a, {**stock_a, "stack_id": "other"}])


@pytest.mark.parametrize("seed", [77, 88])
def test_real_local_equal_price_purchase_balances_restarts_and_replays(tmp_path, seed):
    """Two separately seeded, independent SQLite worlds retain a real seller tie.

    This exercises the existing purchase authority, stock reservation and
    ledger; no synthetic purchase or direct wallet mutation.
    """
    books = []
    for arm in ("p0", "p20"):
        path = tmp_path / f"{arm}-{seed}.sqlite3"
        store = SQLiteStore(path)
        store.initialize()
        world, people, firms, _ = initialize(
            ExperimentConfig(seed=seed, residents=12, enterprises=6,
                             days=2, ticks_per_day=12, all_grain_enterprises=True),
            store,
        )
        organization = OrganizationEngine(store)
        market = EnterpriseEngine(store)
        economy = EconomicEngine(store)
        buyer = people[6].character_id  # north, same as firms 0 and 3
        wallet = economy.create_wallet(world.world_id, buyer, "RUB")
        economy._transfer(
            world.world_id, firms[0].treasury_account_id, wallet.account_id,
            200, "paired-opening:" + buyer, "scenario_opening_wallet_allocation",
            world.simulation_time,
        )
        sellers = {}
        for index in (0, 3):
            firm = firms[index]
            sellers[firm.organization_id] = people[index].character_id
            with store._connect() as c:
                facility = c.execute(
                    "SELECT facility_id FROM organization_facilities WHERE organization_id=?",
                    (firm.organization_id,),
                ).fetchone()["facility_id"]
            stack = organization.issue_resource(
                firm.organization_id, people[index].character_id, facility,
                "flour", "Flour", 2, "units", "explicit paired fixture", world.simulation_time,
            )
            market.post_offer(
                firm.organization_id, people[index].character_id,
                stack.stack_id, 2, 95, world.simulation_time,
                idempotency_key="paired-tie:" + firm.organization_id,
            )
        priority = PairedMarketOrder(sellers)
        order = priority.sort_offers
        offers = market.list_offers(world.world_id, "north")
        books.append((priority, offers))
        expected = order(offers)[0]
        assert priority.key(expected)[1] == "resident-000"

        demand = HouseholdDemandMarket(store, offer_order=order)
        demand.post_notice(
            world_id=world.world_id, buyer_id=buyer, location_id="north",
            resource_type="flour", max_price_minor=95,
        )
        outcome = demand.fill_day(world.world_id, 0, world.simulation_time)
        assert outcome.fulfilled == 1 and outcome.units == 1
        assert outcome.spent_minor == 95
        with store._connect() as c:
            purchase = EnterprisePurchase.model_validate_json(c.execute(
                "SELECT purchase_json FROM enterprise_purchases WHERE world_id=?",
                (world.world_id,),
            ).fetchone()["purchase_json"])
        assert purchase.offer_id == expected.offer_id
        assert purchase.buyer_character_id == buyer
        assert economy.get_character_wallet(world.world_id, buyer, "RUB").balance_minor == 105
        checked = audit(store, world.world_id)
        assert checked["enterprise_purchases"] == 1

        reopened = SQLiteStore(path)
        reopened.initialize()
        again = HouseholdDemandMarket(reopened, offer_order=order).fill_day(
            world.world_id, 0, world.simulation_time,
        )
        assert again.fulfilled == 0 and again.spent_minor == 0
        assert audit(reopened, world.world_id)["enterprise_purchases"] == 1
        assert EconomicEngine(reopened).get_character_wallet(
            world.world_id, buyer, "RUB",
        ).balance_minor == 105

    assert compare_pre_treatment_books(books[0][0], books[0][1],
                                       books[1][0], books[1][1])["matched"]

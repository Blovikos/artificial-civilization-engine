"""Paid prework food may affect shifts but never fabricate wallets or food."""
import json
import sqlite3

import pytest

from app.experiments.opening_flour_study import compare_opening_flour
from app.experiments.prework_paid_food_study import compare_prework_food
from app.experiments.renewable_economy import renewable_trial
from app.simulation.autonomous_households import (
    AutonomousHouseholdScheduler, FoodReservePlanningProvider,
)
from test_enterprise_operations import scenario


def _market(tmp_path):
    data=scenario(tmp_path)
    (store,world,now,people,economy,system,wallet,orgs,seller,buyer,
     sfac,bfac,goods,market)=data
    flour=orgs.issue_resource(
        seller.organization_id,"seller",sfac.facility_id,
        "flour","Real milled food",3,"units","existing-local-stock",now)
    offer=market.post_offer(seller.organization_id,"seller",flour.stack_id,
                            3,95,now)
    customer=store.load_character("customer")
    customer.body.hunger=0.8
    store.save_character(customer)
    return data,offer


def test_morning_purchase_only_spends_once_and_consumes_through_real_world_time(tmp_path):
    data,offer=_market(tmp_path)
    (store,world,now,people,economy,system,wallet,orgs,seller,buyer,
     sfac,bfac,goods,market)=data
    agent=AutonomousHouseholdScheduler(store)
    cash_before=economy.get_account(wallet.account_id).balance_minor
    treasury_before=economy.get_account(seller.treasury_account_id).balance_minor
    early=agent.run_prework_paid_market(world.world_id,0,world.simulation_time,["customer"])
    assert early.fulfilled==early.units==1
    assert early.spent_minor==95
    assert market.get_offer(offer.offer_id).remaining_quantity==2
    assert economy.get_account(wallet.account_id).balance_minor==cash_before-95
    assert economy.get_account(seller.treasury_account_id).balance_minor==treasury_before+95

    # A second morning attempt and ordinary evening shopping share exactly one
    # paid acquisition checkpoint; no charge, stock debit or second purchase.
    assert agent.run_prework_paid_market(world.world_id,0,world.simulation_time,
                                         ["customer"]).fulfilled==0
    late=agent.run_day(world.world_id,0,world.simulation_time,["customer"],
                       retain_paid_food=True)
    assert late.fulfilled==0
    assert market.get_offer(offer.offer_id).remaining_quantity==2
    before=world.simulation_time
    assert agent.run_morning_paid_meals(world.world_id,0,world.simulation_time,
        ["customer"],world=world)==1
    assert world.simulation_time>before
    assert store.load_character("customer").body.hunger<0.8
    assert agent.run_morning_paid_meals(world.world_id,0,world.simulation_time,
        ["customer"],world=world)==0
    with store._connect() as c:
        from app.domain.enterprise import EnterprisePurchase
        purchases=[
            EnterprisePurchase.model_validate_json(row["purchase_json"])
            for row in c.execute("""SELECT purchase_json FROM enterprise_purchases
                WHERE world_id=?""",(world.world_id,)).fetchall()
        ]
    assert sum(x.buyer_character_id=="customer" for x in purchases)==1


def test_crash_replay_after_real_purchase_restores_checkpoint_without_second_payment(tmp_path):
    data,offer=_market(tmp_path)
    store,world,now,people,economy,system,wallet,orgs,seller,buyer,sfac,bfac,goods,market=data
    market.purchase(offer.offer_id,"customer",1,now,
                    f"household-choice:{world.world_id}:customer:0")
    after=economy.get_account(wallet.account_id).balance_minor
    scheduler=AutonomousHouseholdScheduler(store)
    assert scheduler.run_prework_paid_market(world.world_id,0,now,["customer"]).fulfilled==0
    assert scheduler.run_day(world.world_id,0,now,["customer"],retain_paid_food=True).fulfilled==0
    assert economy.get_account(wallet.account_id).balance_minor==after
    with store._connect() as c:
        outcome=c.execute("""SELECT status,offer_id FROM household_choice_outcomes
            WHERE world_id=? AND character_id=? AND local_day=?""",
            (world.world_id,"customer",0)).fetchone()
    assert outcome["status"]=="bought"
    assert outcome["offer_id"]==offer.offer_id


def test_refusal_or_nonexistent_offer_does_not_remove_later_market_opportunity(tmp_path):
    data,offer=_market(tmp_path)
    store,world,now,people,economy,system,wallet,orgs,seller,buyer,sfac,bfac,goods,market=data
    class Decline:
        def decide(self,request):
            from app.simulation.autonomous_households import HouseholdChoice
            return HouseholdChoice(action="no_action")
    early=AutonomousHouseholdScheduler(store,provider=Decline())
    outcomes = []
    assert early.run_prework_paid_market(
        world.world_id, 0, now, ["customer"], observe=outcomes.append,
    ).fulfilled == 0
    assert outcomes == ["provider_did_not_buy"]
    assert market.get_offer(offer.offer_id).remaining_quantity==3
    # The independent later choice retains normal authority.
    later=AutonomousHouseholdScheduler(store)
    assert later.run_day(world.world_id,0,now,["customer"],retain_paid_food=True).fulfilled==1
    with pytest.raises(ValueError,match="duplicate"):
        early.run_prework_paid_market(world.world_id,0,now,["customer","customer"])


def test_real_matched_two_day_market_preserves_cash_material_and_no_free_food(tmp_path):
    out=tmp_path/"paired"
    result=compare_prework_food(output=out,seed=77,days=2,initial_fatigue=True)
    assert result["new_money_minor"]==result["free_public_food_units"]==0
    assert not result["afternoon_only"]["prework_paid_orders"]
    for label in ("afternoon_only","prework_market"):
        arm=result[label]
        raw=json.loads((out/arm["raw_report"]).read_text(encoding="utf-8"))
        assert raw["money_conserved"]
        assert raw["funding_during_run_minor"]==0
        assert all(x["reconciles"] for x in raw["enterprise_cash_bridges"])
        assert arm["paid_orders"]==sum(d["paid_orders"] for d in raw["daily"])
        assert arm["prework_paid_orders"]==sum(
            d["prework_paid_orders"] for d in raw["daily"])
        assert raw["prework_paid_market"]==(label=="prework_market")
        assert len(arm["daily_flour_supply"])==2
        assert set(arm["flour_supply_by_phase"])=={
            "before_prework","after_listing","after_household_market"}
        for d in arm["daily_flour_supply"]:
            assert d["before_prework_stock"]>=d["before_prework_offered"]
            assert d["after_listing_stock"]>=d["after_listing_offered"]
            assert d["after_listing_stock"]>=d["after_listing_unlisted"]
            assert d["after_household_stock"]>=d["after_household_offered"]
        timing=result["timing_evidence"][label]
        assert timing["days_with_no_prework_offer_but_later_listing"]==sum(
            d["before_prework_offered"]==0 and d["after_listing_offered"]>0
            for d in arm["daily_flour_supply"])
        assert timing["days_with_stock_but_no_listing_after_work"]==sum(
            d["after_listing_stock"]>0 and d["after_listing_offered"]==0
            for d in arm["daily_flour_supply"])
        for day in raw["daily"]:
            assert 0<=day["prework_paid_orders"]<=day["paid_orders"]
    assert json.loads((out/"prework-paid-food-comparison.json").read_text(
        encoding="utf-8"))==result


@pytest.mark.parametrize("kwargs",[
    {"days":1},{"days":91},{"days":True},{"seed":True},
    {"initial_fatigue":1},
])
def test_invalid_matched_early_market_is_side_effect_free(tmp_path,kwargs):
    path=tmp_path/"invalid"
    with pytest.raises(ValueError):
        compare_prework_food(output=path,**kwargs)
    assert not path.exists()


def test_prework_requires_authoritative_timed_morning_care(tmp_path):
    path=tmp_path/"invalid"
    with pytest.raises(ValueError,match="Prework paid market"):
        renewable_trial(output=path,days=2,prework_paid_market=True)
    assert not path.exists()


def test_opening_flour_is_finite_local_retail_stock_in_a_matched_study(tmp_path):
    out = tmp_path / "opening-flour"
    study = compare_opening_flour(output=out, days=2, flour_per_mill=6)
    assert study["new_money_minor"] == study["free_public_food_units"] == 0
    for timing in ("afternoon_only", "prework_market"):
        assert study["arms"]["empty"][timing]["opening_flour_units"] == 0
        assert study["arms"]["stocked"][timing]["opening_flour_units"] == 12
        empty = study["arms"]["empty"][timing]
        stocked = study["arms"]["stocked"][timing]
        assert study["stocked_minus_empty"][timing]["paid_orders"] == (
            stocked["paid_orders"] - empty["paid_orders"]
        )
        raw = json.loads(
            (out / "stocked" / timing / "renewable-report.json").read_text(encoding="utf-8")
        )
        assert raw["money_conserved"]
        assert raw["funding_during_run_minor"] == 0
        assert not any(raw["closing_public_provisions"].values())
        assert raw["daily"][0]["flour_supply_phases"]["before_prework"]["active_offer_units"] == 0
        assert raw["daily"][0]["flour_supply_phases"]["after_listing"]["active_offer_units"] > 0
        assert raw["closing_materials"].get("flour:units", 0) == (
            12 + raw["production_delta_by_type"].get("flour:units", 0)
            - raw["consumed_by_type"].get("flour:units", 0)
        )

    with pytest.raises(FileExistsError):
        compare_opening_flour(output=out, days=2)


def test_invalid_opening_flour_cannot_create_an_experiment(tmp_path):
    out = tmp_path / "invalid"
    with pytest.raises(ValueError, match="Opening flour"):
        renewable_trial(output=out, days=2, opening_flour_per_mill=1)
    with pytest.raises(ValueError, match="stock arm"):
        compare_opening_flour(output=out, days=2, flour_per_mill=True)
    assert not out.exists()


def test_prework_audit_distinguishes_price_from_absent_stock(tmp_path):
    data, offer = _market(tmp_path)
    store, world, now, people, economy, system, wallet, orgs, seller, buyer, sfac, bfac, goods, market = data
    assert economy.get_account(wallet.account_id).balance_minor >= offer.unit_price_minor
    agent = AutonomousHouseholdScheduler(store)
    outcomes = []
    market.reprice_offer(offer.offer_id, "seller",
                         economy.get_account(wallet.account_id).balance_minor + 1, now)
    assert agent.run_prework_paid_market(
        world.world_id, 0, now, ["customer"], observe=outcomes.append,
    ).fulfilled == 0
    assert outcomes == ["positive_balance_below_price"]

    market.cancel_offer(offer.offer_id, "seller", now)
    assert agent.run_prework_paid_market(
        world.world_id, 0, now, ["customer"], observe=outcomes.append,
    ).fulfilled == 0
    assert outcomes[-1] == "no_local_flour_offer"


def test_stocked_price_study_reconciles_all_morning_outcomes(tmp_path):
    output = tmp_path / "stocked-prices"
    study = compare_opening_flour(output=output, days=2, lower_price_minor=25)
    for label in ("empty", "stocked", "stocked_lower_price"):
        arm = study["arms"][label]["prework_market"]
        assert sum(arm["prework_market_outcomes"].values()) == 12
        assert arm["prework_market_outcomes"].get("bought", 0) == arm["prework_paid_orders"]
        assert study["arms"][label]["afternoon_only"]["prework_market_outcomes"] is None
    raw = json.loads(
        (output / "stocked_lower_price" / "prework_market" / "renewable-report.json")
        .read_text(encoding="utf-8")
    )
    assert raw["adaptive_flour_price_minor"] == 25
    assert raw["adaptive_initial_price_minor"] == 95
    stocked = study["arms"]["stocked"]["prework_market"]
    lower = study["arms"]["stocked_lower_price"]["prework_market"]
    assert lower["opening_flour_units"] == stocked["opening_flour_units"] == 12
    assert study["lower_price_minus_standard"]["prework_market"]["paid_orders"] == (
        lower["paid_orders"] - stocked["paid_orders"]
    )


def test_postpayroll_window_uses_the_same_daily_market_checkpoint(tmp_path):
    output = tmp_path / "postpayroll"
    study = compare_opening_flour(
        output=output, days=3, lower_price_minor=25, include_postpayroll=True,
    )
    for label in ("stocked", "stocked_lower_price"):
        arm = study["postpayroll_comparisons"][label]
        assert sum(arm["outcomes"].values()) == 18
        raw = json.loads(
            (output / label / "postpayroll_market" / "renewable-report.json")
            .read_text(encoding="utf-8")
        )
        assert raw["money_conserved"]
        assert raw["postpayroll_paid_market"] and not raw["prework_paid_market"]
        assert raw["funding_during_run_minor"] == 0
        assert not any(raw["closing_public_provisions"].values())
        assert raw["daily"][0]["postpayroll_flour_supply"]["active_offer_units"] == 0
        assert all(
            d["postpayroll_paid_orders"] <= d["paid_orders"] <= 6
            and d["postpayroll_paid_orders"] == d["postpayroll_market_outcomes"].get("bought", 0)
            for d in raw["daily"]
        )
    assert study["arms"]["stocked"]["prework_market"]["prework_market_outcomes"]["empty_wallet"] > 0


def test_postpayroll_requires_a_single_early_window(tmp_path):
    with pytest.raises(ValueError, match="Post-payroll market"):
        renewable_trial(
            output=tmp_path / "invalid", days=2, postpayroll_paid_market=True,
        )
    assert not (tmp_path / "invalid").exists()


def test_opening_wallets_move_existing_firm_cash_before_the_study(tmp_path):
    import sqlite3

    out = tmp_path / "opening-wallets"
    study = compare_opening_flour(output=out, days=2, opening_wallet_minor=95)
    for timing in ("afternoon_only", "prework_market"):
        baseline = study["arms"]["stocked"][timing]
        funded = study["arms"]["stocked_opening_wallets"][timing]
        assert baseline["opening_wallet_transfer_minor"] == 0
        assert funded["opening_wallet_transfer_minor"] == 570
        assert funded["opening_flour_units"] == baseline["opening_flour_units"] == 12
        assert study["opening_wallet_minus_standard"]["stocked"][timing]["paid_orders"] == (
            funded["paid_orders"] - baseline["paid_orders"]
        )
        arm = out / "stocked_opening_wallets" / timing
        raw = json.loads((arm / "renewable-report.json").read_text(encoding="utf-8"))
        assert raw["money_conserved"] and raw["funding_during_run_minor"] == 0
        with sqlite3.connect(arm / "renewable.sqlite3") as connection:
            rows = connection.execute(
                """SELECT debit.account_type, credit.account_type,
                          json_extract(t.transaction_json, '$.amount_minor')
                   FROM economic_transactions t
                   JOIN economic_accounts debit
                     ON debit.account_id = json_extract(t.transaction_json, '$.debit_account_id')
                   JOIN economic_accounts credit
                     ON credit.account_id = json_extract(t.transaction_json, '$.credit_account_id')
                   WHERE json_extract(t.transaction_json, '$.kind')
                         = 'scenario_opening_wallet_allocation'"""
            ).fetchall()
        assert len(rows) == 6
        assert {credit for _, credit, _ in rows} == {"character"}
        assert all(debit != "system" and amount == 95 for debit, _, amount in rows)


def test_invalid_opening_wallet_allocation_has_no_side_effects(tmp_path):
    out = tmp_path / "invalid"
    with pytest.raises(ValueError, match="Opening wallet allocation"):
        renewable_trial(output=out, days=2, opening_wallet_minor=95)
    with pytest.raises(ValueError, match="Opening wallet allocation"):
        compare_opening_flour(output=out, days=2, opening_wallet_minor=True)
    assert not out.exists()


def test_early_listing_moves_manager_decision_and_food_into_the_same_morning(tmp_path):
    output = tmp_path / "early-listing"
    study = compare_opening_flour(
        output=output, days=2, opening_wallet_minor=95, compare_early_listing=True,
    )
    early = "stocked_opening_wallets_early_listing"
    raw = json.loads(
        (output / early / "prework_market" / "renewable-report.json")
        .read_text(encoding="utf-8")
    )
    first = raw["daily"][0]
    assert first["opening_carried_paid_flour_units"] == 0
    assert first["prework_offer_decisions"] == 2
    assert first["flour_supply_phases"]["before_prework"]["active_offer_units"] == 6
    assert first["prework_paid_orders"] > 0
    assert first["paid_morning_meals"] == first["prework_paid_orders"]
    assert first["flour_eaten"] == first["paid_morning_meals"]
    assert first["paid_orders"] <= 6
    assert raw["money_conserved"] and raw["funding_during_run_minor"] == 0
    assert not any(raw["closing_public_provisions"].values())
    assert study["early_listing_minus_standard"]["stocked_opening_wallets"][
        "prework_market"
    ]["prework_paid_orders"] > 0

    afternoon = json.loads(
        (output / early / "afternoon_only" / "renewable-report.json")
        .read_text(encoding="utf-8")
    )
    assert afternoon["daily"][0]["closing_carried_paid_flour_units"] > 0
    assert afternoon["daily"][1]["opening_carried_paid_flour_units"] == (
        afternoon["daily"][0]["closing_carried_paid_flour_units"]
    )


def test_invalid_early_listing_settings_leave_no_experiment(tmp_path):
    out = tmp_path / "invalid"
    with pytest.raises(ValueError, match="Prework flour listing"):
        renewable_trial(output=out, days=2, prework_flour_listing=True)
    with pytest.raises(ValueError, match="Early listing comparison"):
        compare_opening_flour(output=out, days=2, compare_early_listing=True)
    assert not out.exists()


def test_two_listing_windows_preserve_morning_sales_and_consider_after_work_stock(tmp_path):
    output = tmp_path / "two-windows"
    study = compare_opening_flour(
        output=output, days=3, opening_wallet_minor=95, compare_early_listing=True,
        compare_two_listing_windows=True,
    )
    both = "stocked_opening_wallets_two_windows"
    early = "stocked_opening_wallets_early_listing"
    morning = study["arms"][both]["prework_market"]
    early_only = study["arms"][early]["prework_market"]
    assert morning["prework_paid_orders"] > 0
    assert morning["prework_offer_decisions"] > 0
    assert morning["afternoon_flour_offer_decisions"] > 0
    assert early_only["afternoon_flour_offer_decisions"] == 0
    assert study["two_windows_minus_early_only"][early]["prework_market"]["paid_orders"] == (
        morning["paid_orders"] - early_only["paid_orders"]
    )
    raw = json.loads(
        (output / both / "prework_market" / "renewable-report.json").read_text(encoding="utf-8")
    )
    assert raw["money_conserved"] and raw["funding_during_run_minor"] == 0
    assert all(day["paid_orders"] <= 6 for day in raw["daily"])


def test_afternoon_fresh_flour_listings_use_committed_production(tmp_path):
    output = tmp_path / "fresh-only"
    report = renewable_trial(
        output=output, days=4, seed=77, adaptive=True, initial_fatigue=True,
        regeneration_per_day=1, individual_work_and_harvest=True,
        individual_households=True, individual_recovery=True, sequential_care=True,
        paid_morning_care=True, paid_food_world_time=True, prework_paid_market=True,
        finite_community_food=True, community_meals_per_location=0,
        coordinated_labor_market=True, firm_cash_discipline=True,
        opening_flour_per_mill=6, opening_wallet_minor=95,
        prework_flour_listing=True, keep_afternoon_flour_listing=True,
        afternoon_fresh_flour_only=True,
    )
    afternoon_decisions = sum(day["afternoon_flour_offer_decisions"] for day in report["daily"])
    assert afternoon_decisions > 0
    assert report["daily"][0]["prework_paid_orders"] > 0
    assert report["money_conserved"]
    with sqlite3.connect(output / "renewable.sqlite3") as connection:
        rows = connection.execute(
            """SELECT p.output_stack_id
               FROM enterprise_offers o
               LEFT JOIN organization_production_costs p ON p.output_stack_id = o.stack_id
               WHERE o.idempotency_key LIKE 'enterprise-decision:adaptive:%'
                 AND json_extract(o.offer_json, '$.resource_type') = 'flour'"""
        ).fetchall()
    assert len(rows) == afternoon_decisions
    assert all(output_stack_id is not None for (output_stack_id,) in rows)


def test_two_listing_windows_cannot_run_without_morning_listing(tmp_path):
    output = tmp_path / "invalid"
    with pytest.raises(ValueError, match="requires prework flour listing"):
        renewable_trial(output=output, days=2, keep_afternoon_flour_listing=True)
    assert not output.exists()


def test_prework_reserve_can_buy_while_sated_and_carry_food_to_later_mornings(tmp_path):
    data, offer = _market(tmp_path)
    store, world, now, _, economy, _, wallet, *_rest, market = data
    customer = store.load_character("customer")
    customer.body.hunger = 0.1
    store.save_character(customer)
    buyer = ["customer"]

    reactive = AutonomousHouseholdScheduler(store)
    assert reactive.run_prework_paid_market(world.world_id, 0, now, buyer).fulfilled == 0
    planner = AutonomousHouseholdScheduler(store, provider=FoodReservePlanningProvider(2))
    opening_cash = economy.get_account(wallet.account_id).balance_minor
    for day in (0, 1):
        result = planner.run_prework_paid_market(world.world_id, day, now, buyer)
        assert result.fulfilled == 1
        assert planner.run_day(world.world_id, day, now, buyer, retain_paid_food=True).fulfilled == 0
    outcomes = []
    assert planner.run_prework_paid_market(
        world.world_id, 2, now, buyer, observe=outcomes.append,
    ).fulfilled == 0
    assert outcomes == ["food_reserve_full"]
    assert economy.get_account(wallet.account_id).balance_minor == opening_cash - 190
    assert market.get_offer(offer.offer_id).remaining_quantity == 1
    market.cancel_offer(offer.offer_id, "seller", now)

    customer = store.load_character("customer")
    customer.body.hunger = 0.8
    store.save_character(customer)
    assert planner.run_morning_paid_meals(world.world_id, 2, now, buyer, world=world) == 1
    assert planner._request(world.world_id, "customer", 2).owned_paid_flour == 1

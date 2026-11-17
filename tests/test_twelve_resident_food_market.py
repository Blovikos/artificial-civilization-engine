"""Pre-Biology six-firm economics fixture; no claim of paid/timed harvest.

Real market/ledger/ownership receipts are checked without requiring successful
meals or work. Harvest in this driver remains instant and unpaid until #97.
"""
import json
import sqlite3

import pytest

from app.experiments.renewable_economy import renewable_trial


def study_options(invites: int) -> dict:
    return dict(
        seed=77, days=2, adaptive=True,
        individual_households=True, individual_work_and_harvest=True,
        coordinated_labor_market=True, firm_cash_discipline=True,
        individual_recovery=True, sequential_care=True,
        paid_morning_care=True, paid_food_world_time=True,
        finite_community_food=True, community_meals_per_location=0,
        food_capacity_profile="dense-meals", regeneration_per_day=6,
        opening_wallet_minor=100, study_food_invites=invites,
    )


@pytest.mark.parametrize("invites", [6, 12])
def test_real_six_firm_paid_food_invitation_fixture(tmp_path, invites):
    output = tmp_path / f"h{invites}"
    report = renewable_trial(output=output, **study_options(invites))
    assert report["study_food_invites"] == invites
    assert report["invited_paid_food_buyers"] == invites
    assert report["resident_population"] == 12
    assert report["opening_wallet_transfer_minor"] == 1200
    assert report["money_conserved"]
    assert len(report["sources"]) == 6
    assert all(s["resource_type"] == "grain" and s["opening_quantity"] == 6
               and s["capacity"] == 12 for s in report["sources"])
    assert report["food_livelihood_bounds"]["daily_consumers"] == 12
    assert report["food_livelihood_bounds"]["daily_flour_work_capacity"] == 12
    assert report["food_livelihood_bounds"]["invited_paid_food_buyers"] == invites
    assert all(day["observed_residents"] == 12
               and day["invited_food_buyers"] == invites
               and 0 <= day["severe_hunger_residents_12"] <= 12
               and 0 <= day["paid_eaters_12"] <= invites
               for day in report["daily"])
    # Real money and receipt conservation still apply even if nobody buys.
    with sqlite3.connect(output / "renewable.sqlite3") as connection:
        connection.row_factory = sqlite3.Row
        def count(table):
            return connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        assert count("organizations") == 6
        assert count("employment_contracts") == 6
        assert count("renewable_sources") == 6
        assert count("character_snapshots") == 12
        accounts = connection.execute(
            "SELECT account_type, owner_id, balance_minor FROM economic_accounts"
        ).fetchall()
        wallets = [a for a in accounts if a["account_type"] == "character"]
        assert len(wallets) == 12
        assert {a["owner_id"] for a in wallets} == {
            f"resident-{i:03d}" for i in range(12)
        }
        assert sum(a["balance_minor"] for a in accounts
                   if a["account_type"] != "system") == 15000
        assert sum(a["balance_minor"] for a in accounts) == 0
        assert all(a["balance_minor"] >= 0 for a in accounts
                   if a["account_type"] != "system")
        transfers = [json.loads(row[0]) for row in connection.execute(
            "SELECT transaction_json FROM economic_transactions"
        )]
        capital = [t for t in transfers if t["kind"] == "experiment-funding"]
        opening = [t for t in transfers
                   if t["kind"] == "scenario_opening_wallet_allocation"]
        assert len(capital) == 6
        assert sum(t["amount_minor"] for t in capital) == 15000
        assert len(opening) == 12
        assert sum(t["amount_minor"] for t in opening) == 1200
        notices = connection.execute(
            "SELECT buyer_character_id FROM household_demand_notices"
        ).fetchall()
        assert len(notices) == invites
        assert len({r["buyer_character_id"] for r in notices}) == invites
        if invites == 6:
            # One pair per settlement: other workers/managers keep jobs, wallets,
            # biological progression and ability to decline actions.
            assert {r["buyer_character_id"] for r in notices} == {
                "resident-000", "resident-001", "resident-002",
                "resident-006", "resident-007", "resident-008",
            }
        assert count("household_food_consumption") >= 0
        for tx in connection.execute(
            "SELECT transaction_id, SUM(amount_minor) AS total, COUNT(*) AS n "
            "FROM economic_ledger_entries GROUP BY transaction_id"
        ):
            assert tx["total"] == 0 and tx["n"] == 2


@pytest.mark.parametrize("invalid", [0, 7, 13, True, 6.0])
def test_invalid_study_invitation_count_fails_before_creating_world(tmp_path, invalid):
    output = tmp_path / "invalid"
    with pytest.raises(ValueError):
        renewable_trial(output=output, **study_options(invalid))
    assert not output.exists()


def test_study_requires_explicit_funded_no_public_food_fixture(tmp_path):
    for change in (
        {"opening_wallet_minor": 0},
        {"community_meals_per_location": 1},
        {"food_capacity_profile": "baseline"},
        {"regeneration_per_day": 2},
    ):
        options = study_options(12) | change
        with pytest.raises(ValueError):
            renewable_trial(output=tmp_path / "bad", **options)
        assert not (tmp_path / "bad").exists()

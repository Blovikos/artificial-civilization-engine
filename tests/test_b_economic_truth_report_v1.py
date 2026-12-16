"""Economist #226: negative provenance and truthful-read tests.

The hand-supplied certificate in _assemble tests is ONLY an internal unit
fixture. Public API obtains it exclusively from Core; it cannot be injected.
"""
from copy import deepcopy
from datetime import timedelta
from types import ModuleType
import sys
from pathlib import Path
import json
import sqlite3

import pytest

from app.persistence.sqlite_store import SQLiteStore
from app.simulation.resident_activity_lifecycle import ActivityBoundaryV1
from app.simulation.resident_livelihood_dispatcher_v1 import ExplicitOfflineLivelihoodFixtureV1
from app.experiments.b_economic_truth_report_v1 import (
    BEconomicReportUnverified, _assemble, _financial,
    certify_b_economic_report_v1, CONTRACT, CORE_V1, BIOLOGY_V2,
)
from test_resident_livelihood_dispatcher_v1 import upgraded, sourced_funded_world

SHA = "5821af0df5ba777dcdb73435dfb1cd0687131611"
SCENARIO = {"family": "B", "version": "livelihood_b_v1",
            "seed": 77, "days": 30, "initial_condition": "rested"}


def _witness(start, world_id, resident_ids, days=30):
    return {
        "contract_version": CORE_V1, "world_id": world_id,
        "source_writer": "signed_livelihood_b_v1",
        "horizon_contract": "signed_b_30_v1" if days == 30 else "livelihood_b_horizon_90_v1",
        "exclusive_horizon_utc": (start + timedelta(days=days)).isoformat(),
        "biology_contract": "biology.physical_time.v1",
        "from_utc": start.isoformat(),
        "head_utc": (start + timedelta(days=days)).isoformat(),
        "virtual_days_elapsed": days, "boundary_count": days,
        "physical_person_seconds": len(resident_ids) * days * 86400,
        "charged_seconds_per_resident": {
            rid: days * 86400 for rid in resident_ids},
        "complete_day_end_checkpoints": [
            (start + timedelta(days=i)).isoformat()
            for i in range(1, days + 1)],
        "measurement_status": "engineering_only_not_historical_survival",
    }


def _effect(witness):
    # Synthetic PRIVATE unit-only effect dictionary. It is not Core v2 proof
    # and is never injectable through certify_b_economic_report_v1.
    return {
        "contract_version": BIOLOGY_V2, "world_id": witness["world_id"],
        "profile_sha256": "f" * 64,
        "from_utc": witness["from_utc"], "head_utc": witness["head_utc"],
        "charged_seconds_per_resident": dict(witness["charged_seconds_per_resident"]),
        "complete_day_end_checkpoints": list(witness["complete_day_end_checkpoints"]),
        "verified_day_end_resident_records": 12 * witness["virtual_days_elapsed"],
        "boundary_count": witness["boundary_count"],
        "measurement_status": "engineering_effects_certified_owner_qa_pending",
        "scientific_claim": False,
    }


@pytest.fixture(scope="module")
def completed_world(tmp_path_factory):
    folder = tmp_path_factory.mktemp("report_b30")
    existing, _, _ = sourced_funded_world(folder, capital=100, competition=True)
    data, core, dispatcher = upgraded(folder, preinstalled_data=existing)
    store, world, people = data[:3]
    # WARNING: synthetic *internal unit* witness at midnight. Real Core B
    # enrollment starts 06:00 in this fixture, so the public API must REJECT
    # it as a full physical-time certificate. Only receipt joins are tested.
    start = world.simulation_time.replace(hour=0)
    worker = people[1]
    status = dispatcher.invite(
        world, people, worker.character_id,
        ExplicitOfflineLivelihoodFixtureV1(preference=("work",)))
    assert status["status"] == "active"
    # One real paid 100s work, then separate paid 300s local buy.
    # The purchased personal stack is deliberately NOT eaten.
    first = ActivityBoundaryV1(
        world.world_id, "economist226:real-work", world.simulation_time,
        world.simulation_tick, world.simulation_time + timedelta(seconds=1000))
    assert core.advance_to_next_boundary(first, world, people)["elapsed_seconds"] == 100
    purchase = dispatcher.invite(
        world, people, worker.character_id,
        ExplicitOfflineLivelihoodFixtureV1(preference=("buy",)))
    assert purchase["status"] == "active"
    second = ActivityBoundaryV1(
        world.world_id, "economist226:real-buy", world.simulation_time,
        world.simulation_tick, world.simulation_time + timedelta(seconds=1000))
    assert core.advance_to_next_boundary(second, world, people)["elapsed_seconds"] == 300
    # This tests SQL receipt joins. No research series or Core-certified D30
    # physical denominator is inferred from the synthetic unit witness.
    end = start + timedelta(days=30)
    ticks = 0
    while world.simulation_time < end:
        req = ActivityBoundaryV1(
            world.world_id, "economist226:" + str(world.simulation_tick),
            world.simulation_time, world.simulation_tick, end)
        result = core.advance_to_next_boundary(req, world, people)
        assert result["elapsed_seconds"] > 0
        ticks += 1
        assert ticks < 1000
    return store.database_path, world.world_id, _witness(
        start, world.world_id, [p.character_id for p in people])


def _copy(tmp_path, fixture):
    path, world_id, witness = fixture
    clone = tmp_path / "clone.sqlite"
    # Fixture source is closed after real Core writes have returned.
    import shutil
    shutil.copyfile(path, clone)
    c = sqlite3.connect(clone)
    c.row_factory = sqlite3.Row
    # Parametrized witness-corruption tests must not poison other tests.
    return c, world_id, deepcopy(witness)


def test_report_is_read_only_and_separates_wage_from_genuine_eating(completed_world, tmp_path):
    c, wid, witness = _copy(tmp_path, completed_world)
    try:
        c.execute("PRAGMA query_only=ON")
        c.execute("BEGIN")
        snapshot = c.execute("SELECT hex(quote(state_json)) FROM world_snapshots WHERE world_id=?",
                             (wid,)).fetchone()[0]
        report = _assemble(c, wid, witness, _effect(witness), SHA, SCENARIO)
        assert report["schema_version"] == CONTRACT
        assert report["population"]["day_end_samples_denominator"] == 360
        assert report["population"]["actual_full_interval_person_seconds"] == 12 * 30 * 86400
        assert report["totals"]["completed_work_actions"] == 1
        assert report["totals"]["completed_work_seconds"] == 100
        assert report["totals"]["paid_work_wages_minor"] > 0
        assert report["totals"]["genuine_eaten_flour_units"] == 0
        assert report["totals"]["completed_paid_purchases"] == 1
        assert report["totals"]["purchased_flour_units"] == 1
        assert report["totals"]["paid_and_eaten_person_days"] == 0
        assert report["materials"]["current_received_personal_flour_units"] == 1
        assert report["last_work_day"] == 1
        assert report["last_ten_days"] == report["daily"][-10:]
        assert report["materials"]["production_input_consumption_status"].startswith("unverified")
        assert len(report["no_economic_activity_days"]) >= 28
        assert c.execute("SELECT hex(quote(state_json)) FROM world_snapshots WHERE world_id=?",
                         (wid,)).fetchone()[0] == snapshot
    finally:
        c.close()


@pytest.mark.parametrize("mutation", [
    lambda w: w.update({"physical_person_seconds": 11 * 30 * 86400}),
    lambda w: w["charged_seconds_per_resident"].pop(next(iter(w["charged_seconds_per_resident"]))),
    lambda w: w["complete_day_end_checkpoints"].pop(9),
    lambda w: w["complete_day_end_checkpoints"].__setitem__(4, w["complete_day_end_checkpoints"][3]),
    lambda w: w.update({"world_id": "foreign"}),
    lambda w: w.update({"source_writer": "legacy_3_firm"}),
])
def test_incomplete_duplicate_or_foreign_core_coverage_blocks(
    completed_world, tmp_path, mutation
):
    c, wid, witness = _copy(tmp_path, completed_world)
    try:
        mutation(witness)
        with pytest.raises(BEconomicReportUnverified):
            _assemble(c, wid, witness, _effect(witness), SHA, SCENARIO)
    finally:
        c.close()


def test_missing_day_body_and_wrong_population_block(completed_world, tmp_path):
    c, wid, witness = _copy(tmp_path, completed_world)
    try:
        c.execute("""DELETE FROM core_activity_day_snapshots_v1
                     WHERE rowid=(SELECT MIN(rowid) FROM core_activity_day_snapshots_v1)""")
        with pytest.raises(BEconomicReportUnverified):
            _assemble(c, wid, witness, _effect(witness), SHA, SCENARIO)
    finally:
        c.close()


@pytest.mark.parametrize("mutation", [
    "unbalanced", "forged_posting", "account_mismatch", "foreign_world",
])
def test_cash_double_entry_and_owner_mismatch_fail_closed(completed_world, tmp_path, mutation):
    c, wid, witness = _copy(tmp_path, completed_world)
    try:
        if mutation == "unbalanced":
            c.execute("""DELETE FROM economic_ledger_entries WHERE entry_id=(
                         SELECT entry_id FROM economic_ledger_entries LIMIT 1)""")
        elif mutation == "forged_posting":
            c.execute("""UPDATE economic_ledger_entries SET amount_minor=amount_minor+1
                         WHERE rowid=(SELECT MIN(rowid) FROM economic_ledger_entries)""")
        elif mutation == "account_mismatch":
            c.execute("""UPDATE economic_accounts SET balance_minor=balance_minor+1
                         WHERE rowid=(SELECT MIN(rowid) FROM economic_accounts)""")
        else:
            c.execute("""UPDATE economic_ledger_entries SET world_id='other'
                         WHERE rowid=(SELECT MIN(rowid) FROM economic_ledger_entries)""")
        with pytest.raises(BEconomicReportUnverified):
            _financial(c, wid, _start(witness), _end(witness))
    finally:
        c.close()


def _start(witness):
    from datetime import datetime
    return datetime.fromisoformat(witness["from_utc"])


def _end(witness):
    from datetime import datetime
    return datetime.fromisoformat(witness["head_utc"])


@pytest.mark.parametrize("mutation", [
    "paid_minor", "zero_paid_minor", "work_record", "terminal_receipt", "double_receipt",
])
def test_work_payroll_requires_signed_matching_action(completed_world, tmp_path, mutation):
    c, wid, witness = _copy(tmp_path, completed_world)
    try:
        if mutation == "paid_minor":
            r = c.execute("SELECT action_id,receipt_json FROM core_activity_paid_receipts_v1").fetchone()
            doc = json.loads(r["receipt_json"])
            doc["paid_minor"] += 1
            c.execute("UPDATE core_activity_paid_receipts_v1 SET receipt_json=? WHERE action_id=?",
                      (json.dumps(doc), r["action_id"]))
        elif mutation == "zero_paid_minor":
            r = c.execute("SELECT action_id,receipt_json FROM core_activity_paid_receipts_v1").fetchone()
            doc = json.loads(r["receipt_json"])
            doc["paid_minor"] = 0
            c.execute("UPDATE core_activity_paid_receipts_v1 SET receipt_json=? WHERE action_id=?",
                      (json.dumps(doc), r["action_id"]))
        elif mutation == "work_record":
            c.execute("UPDATE work_records SET contract_id='forged' WHERE rowid=(SELECT MIN(rowid) FROM work_records)")
        elif mutation == "terminal_receipt":
            r = c.execute("SELECT action_id,terminal_receipt FROM core_activity_actions_v1 WHERE kind='work'").fetchone()
            doc = json.loads(r["terminal_receipt"])
            doc["domain_receipt_ids"] = []
            c.execute("UPDATE core_activity_actions_v1 SET terminal_receipt=? WHERE action_id=?",
                      (json.dumps(doc), r["action_id"]))
        else:
            # Duplicate a same-world work settlement with a distinct action ID.
            r = c.execute("SELECT * FROM core_activity_paid_receipts_v1").fetchone()
            c.execute("INSERT INTO core_activity_paid_receipts_v1 VALUES(?,?,?,?)",
                      ("forged-action", wid, "economy:paid-work:forged-action", r["receipt_json"]))
        with pytest.raises(BEconomicReportUnverified):
            _assemble(c, wid, witness, _effect(witness), SHA, SCENARIO)
    finally:
        c.close()



@pytest.mark.parametrize("tamper", [
    "purchase_json_stack", "purchase_json_buyer", "immutable_buy_receipt", "signed_buy_intent",
    "purchase_ledger", "owner_bundle", "delivered_owner",
])
def test_paid_b_purchase_original_receipt_and_stock_fail_closed(
    completed_world, tmp_path, tamper
):
    c, wid, witness = _copy(tmp_path, completed_world)
    try:
        if tamper == "purchase_json_stack":
            r = c.execute("SELECT purchase_id,purchase_json FROM enterprise_purchases").fetchone()
            p = json.loads(r["purchase_json"])
            p["received_stack_id"] = "unpaid-foreign-stack"
            c.execute("UPDATE enterprise_purchases SET purchase_json=? WHERE purchase_id=?",
                      (json.dumps(p), r["purchase_id"]))
        elif tamper == "purchase_json_buyer":
            r = c.execute("SELECT purchase_id,purchase_json FROM enterprise_purchases").fetchone()
            purchase = json.loads(r["purchase_json"])
            purchase["buyer_character_id"] = "other-buyer"
            c.execute("UPDATE enterprise_purchases SET purchase_json=? WHERE purchase_id=?",
                      (json.dumps(purchase), r["purchase_id"]))
        elif tamper == "immutable_buy_receipt":
            r = c.execute(
                "SELECT action_id,receipt_json FROM economy_b_purchase_receipts_v1").fetchone()
            doc = json.loads(r["receipt_json"])
            doc["received_stack_id"] = "forged"
            c.execute("UPDATE economy_b_purchase_receipts_v1 SET receipt_json=? WHERE action_id=?",
                      (json.dumps(doc), r["action_id"]))
        elif tamper == "signed_buy_intent":
            c.execute("UPDATE economy_b_purchase_intents_v1 SET started_at='1990-01-01T00:00:00+00:00'")
        elif tamper == "purchase_ledger":
            c.execute("""DELETE FROM economic_ledger_entries WHERE transaction_id=(
                SELECT transaction_id FROM economic_transactions
                WHERE json_extract(transaction_json,'$.kind')='enterprise_sale' LIMIT 1)""")
        elif tamper == "owner_bundle":
            r = c.execute("""SELECT action_id,receipt_json FROM
                core_activity_livelihood_receipts_v1 WHERE
                json_extract(receipt_json,'$.kind')='buy'""").fetchone()
            doc = json.loads(r["receipt_json"])
            doc["economy"]["amount_minor"] += 1
            c.execute("UPDATE core_activity_livelihood_receipts_v1 SET receipt_json=? WHERE action_id=?",
                      (json.dumps(doc), r["action_id"]))
        else:
            c.execute("""UPDATE resource_stacks SET owner_character_id='outsider'
                WHERE stack_id=(SELECT json_extract(receipt_json,'$.received_stack_id')
                FROM economy_b_purchase_receipts_v1 LIMIT 1)""")
        with pytest.raises(BEconomicReportUnverified):
            _assemble(c, wid, witness, _effect(witness), SHA, SCENARIO)
    finally:
        c.close()



@pytest.mark.parametrize("tamper", ["body_hunger", "body_identity", "employment_actor", "completed_output_event"])
def test_body_wage_contract_and_actual_output_corruption_fail_closed(
    completed_world, tmp_path, tamper
):
    c, wid, witness = _copy(tmp_path, completed_world)
    try:
        if tamper == "body_hunger":
            row = c.execute("""SELECT rowid,state_json FROM core_activity_day_snapshots_v1
                               WHERE world_id=? LIMIT 1""", (wid,)).fetchone()
            state = json.loads(row["state_json"])
            state["body"]["hunger"] = 0 if state["body"]["hunger"] > 0.5 else 1
            c.execute("UPDATE core_activity_day_snapshots_v1 SET state_json=? WHERE rowid=?",
                      (json.dumps(state), row["rowid"]))
        elif tamper == "body_identity":
            row = c.execute("""SELECT rowid,actor_id,state_json FROM
                core_activity_day_snapshots_v1 WHERE world_id=? LIMIT 1""", (wid,)).fetchone()
            other = c.execute("""SELECT actor_id FROM core_activity_day_snapshots_v1
                WHERE world_id=? AND actor_id<>? LIMIT 1""", (wid, row["actor_id"])).fetchone()[0]
            state = json.loads(row["state_json"])
            state["character_id"] = other  # valid population member, wrong SQL actor
            c.execute("UPDATE core_activity_day_snapshots_v1 SET state_json=? WHERE rowid=?",
                      (json.dumps(state), row["rowid"]))
        elif tamper == "employment_actor":
            c.execute("""UPDATE employment_contracts SET worker_character_id='other'
                         WHERE rowid=(SELECT MIN(rowid) FROM employment_contracts)""")
        else:
            c.execute("""DELETE FROM world_events WHERE world_id=? AND
                         event_type='organization.production_completed'""", (wid,))
        with pytest.raises(BEconomicReportUnverified):
            _assemble(c, wid, witness, _effect(witness), SHA, SCENARIO)
    finally:
        c.close()


def test_no_rebranding_legacy_or_rc3_and_no_unsupported_90d(completed_world, tmp_path):
    c, wid, witness = _copy(tmp_path, completed_world)
    try:
        for patch in ({"family": "RC3"}, {"version": "legacy_3firm"},
                      {"days": 90}, {"initial_condition": "unknown"}):
            with pytest.raises(BEconomicReportUnverified):
                _assemble(c, wid, witness, _effect(witness), SHA, {**SCENARIO, **patch})
        with pytest.raises(BEconomicReportUnverified):
            _assemble(c, wid, witness, _effect(witness), "not-a-SHA", SCENARIO)
    finally:
        c.close()
    store = SQLiteStore(completed_world[0])
    with pytest.raises(BEconomicReportUnverified):
        certify_b_economic_report_v1(store, wid, source_sha=SHA,
                                     scenario={**SCENARIO, "days": 90})
    # Core #229 staged outside owner main: never substitute arbitrary fixture
    # evidence via public API, even if observer unit seam can test a witness.
    with pytest.raises(BEconomicReportUnverified):
        certify_b_economic_report_v1(store, wid, source_sha=SHA,
                                     scenario=SCENARIO)


@pytest.mark.parametrize("tamper", [
    "missing_v2", "old_v1_only", "foreign_world", "untrusted_status",
    "scientific_claim", "other_rates_profile", "missing_resident", "short_interval",
    "missing_midnight", "wrong_body_count", "different_boundary_count", "wrong_head",
])
def test_physical_effect_v2_is_independent_required_certificate(
    completed_world, tmp_path, tamper
):
    c, wid, coverage = _copy(tmp_path, completed_world)
    try:
        effect = _effect(coverage)
        if tamper == "missing_v2":
            effect = None
        elif tamper == "old_v1_only":
            effect["contract_version"] = CORE_V1
        elif tamper == "foreign_world":
            effect["world_id"] = "foreign"
        elif tamper == "untrusted_status":
            effect["measurement_status"] = "engineering_only_not_historical_survival"
        elif tamper == "scientific_claim":
            effect["scientific_claim"] = True
        elif tamper == "other_rates_profile":
            effect["profile_sha256"] = "not-a-canonical-profile-hash"
        elif tamper == "missing_resident":
            effect["charged_seconds_per_resident"].pop(
                next(iter(effect["charged_seconds_per_resident"])))
        elif tamper == "short_interval":
            actor = next(iter(effect["charged_seconds_per_resident"]))
            effect["charged_seconds_per_resident"][actor] -= 1
        elif tamper == "missing_midnight":
            effect["complete_day_end_checkpoints"].pop()
        elif tamper == "wrong_body_count":
            effect["verified_day_end_resident_records"] -= 1
        elif tamper == "different_boundary_count":
            effect["boundary_count"] += 1
        elif tamper == "wrong_head":
            effect["head_utc"] = coverage["from_utc"]
        with pytest.raises(BEconomicReportUnverified):
            _assemble(c, wid, coverage, effect, SHA, SCENARIO)
    finally:
        c.close()


def test_public_api_rejects_v1_coverage_if_v2_not_importable(
    completed_world, monkeypatch
):
    path, wid, coverage = completed_world
    fake_v1 = ModuleType("app.simulation.core_b_time_coverage_v1")
    fake_v1.certify_b_physical_time_v1 = lambda *args, **kwargs: coverage
    monkeypatch.setitem(sys.modules,
        "app.simulation.core_b_time_coverage_v1", fake_v1)
    # An authentic-looking old UTC certificate is insufficient to make the
    # public observer report even one day-end severe-hunger statistic.
    monkeypatch.setitem(sys.modules,
        "app.simulation.core_b_physical_effect_verify_v2", None)
    with pytest.raises(BEconomicReportUnverified, match="v2"):
        certify_b_economic_report_v1(
            SQLiteStore(path), wid, source_sha=SHA, scenario=SCENARIO)


def test_90_day_enrollment_cannot_be_relabelled_as_an_independent_30_day_arm(
    completed_world, tmp_path
):
    c, wid, witness = _copy(tmp_path, completed_world)
    try:
        witness["horizon_contract"] = "livelihood_b_horizon_90_v1"
        witness["exclusive_horizon_utc"] = "2035-04-01T00:00:00+00:00"
        with pytest.raises(BEconomicReportUnverified):
            _assemble(c, wid, witness, _effect(witness), SHA, SCENARIO)
    finally:
        c.close()


@pytest.mark.parametrize("tamper", [
    "offer_seller_sql_only", "signed_listing_world", "signed_listing_location",
    "signed_listing_currency",
])
def test_paid_purchase_offer_and_signed_listing_single_record_forgery_fails_closed(
    completed_world, tmp_path, tamper
):
    """#248: keep genuine paid transaction and stock; forge exactly one identity."""
    c, wid, witness = _copy(tmp_path, completed_world)
    clone = tmp_path / "clone.sqlite"
    try:
        paid = c.execute(
            "SELECT offer_id FROM enterprise_purchases WHERE world_id=? LIMIT 1",
            (wid,),
        ).fetchone()
        assert paid is not None
        # Monetary proof stays valid in all four attacks: only seller SQL or
        # the one persisted pre-acceptance listing is forged.
        _financial(c, wid, _start(witness), _end(witness))
        if tamper == "offer_seller_sql_only":
            row = c.execute(
                "SELECT seller_organization_id,offer_json FROM enterprise_offers "
                "WHERE offer_id=?", (paid["offer_id"],),
            ).fetchone()
            assert row is not None
            other = c.execute(
                "SELECT organization_id FROM organizations "
                "WHERE world_id=? AND organization_id<>? ORDER BY organization_id LIMIT 1",
                (wid, row["seller_organization_id"]),
            ).fetchone()
            other_id = other["organization_id"] if other else "forged-other-seller"
            c.execute(
                "UPDATE enterprise_offers SET seller_organization_id=? WHERE offer_id=?",
                (other_id, paid["offer_id"]),
            )
            assert c.execute(
                "SELECT offer_json FROM enterprise_offers WHERE offer_id=?",
                (paid["offer_id"],),
            ).fetchone()[0] == row["offer_json"]
        else:
            intent = c.execute(
                "SELECT action_id,listing_json FROM economy_b_purchase_intents_v1 "
                "WHERE offer_id=? AND state='completed'", (paid["offer_id"],),
            ).fetchone()
            assert intent is not None
            signed = json.loads(intent["listing_json"])
            key, value = {
                "signed_listing_world": ("world_id", "forged-other-world"),
                "signed_listing_location": ("location_id", "forged-other-location"),
                "signed_listing_currency": ("currency", "ZZZ"),
            }[tamper]
            assert signed[key] != value
            signed[key] = value
            c.execute(
                "UPDATE economy_b_purchase_intents_v1 SET listing_json=? "
                "WHERE action_id=?", (json.dumps(signed), intent["action_id"]),
            )
        c.commit()
        c.execute("PRAGMA query_only=ON")
        c.execute("BEGIN")
        before = c.total_changes
        reason = ("Offer SQL/JSON seller or identity mismatch"
                  if tamper == "offer_seller_sql_only"
                  else "Forged purchase/delivered stack/accepted price")
        with pytest.raises(BEconomicReportUnverified, match=reason):
            _assemble(c, wid, witness, _effect(witness), SHA, SCENARIO)
        assert c.total_changes == before, "Verifier must never mutate world state"
    finally:
        c.close()

    # A saved forged record must stay rejected after reopening a read-only
    # snapshot; a restart cannot launder an inconsistent offer or intent.
    with sqlite3.connect(f"file:{clone}?mode=ro", uri=True) as reopened:
        reopened.row_factory = sqlite3.Row
        reopened.execute("PRAGMA query_only=ON")
        reopened.execute("BEGIN")
        with pytest.raises(BEconomicReportUnverified, match=reason):
            _assemble(reopened, wid, witness, _effect(witness), SHA, SCENARIO)


def test_settled_purchase_survives_subsequent_offer_reprice(
    completed_world, tmp_path
):
    """A mutable current offer is not the price/status at historical consent."""
    c, wid, witness = _copy(tmp_path, completed_world)
    try:
        row = c.execute(
            "SELECT offer_id,offer_json FROM enterprise_offers "
            "WHERE offer_id=(SELECT offer_id FROM enterprise_purchases "
            "WHERE world_id=? LIMIT 1)", (wid,),
        ).fetchone()
        assert row is not None
        offer = json.loads(row["offer_json"])
        old_price = offer["unit_price_minor"]
        offer["unit_price_minor"] = old_price + 17
        c.execute(
            "UPDATE enterprise_offers SET offer_json=? WHERE offer_id=?",
            (json.dumps(offer), row["offer_id"]),
        )
        c.commit()
        c.execute("PRAGMA query_only=ON")
        c.execute("BEGIN")
        report = _assemble(c, wid, witness, _effect(witness), SHA, SCENARIO)
        assert report["totals"]["completed_paid_purchases"] == 1
        assert report["totals"]["paid_purchase_minor"] == old_price
        assert report["totals"]["purchased_flour_units"] == 1
        assert report["totals"]["genuine_eaten_flour_units"] == 0
        assert all(v == 0 for v in report["finance"]["currency_balances_minor"].values())
        assert all(s["opening_units"] + s["regeneration_units"] -
                   s["harvested_units"] == s["remaining_units"]
                   for s in report["materials"]["natural_sources"])
        changed = next(o for o in report["offers"]["current_offer_records"]
                       if o["offer_id"] == row["offer_id"])
        assert changed["price_minor"] == old_price + 17
    finally:
        c.close()

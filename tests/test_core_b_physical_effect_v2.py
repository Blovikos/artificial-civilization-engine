"""Core #231 adversarial Biology #225 physical-effect v2 gates (no heavy run)."""
from dataclasses import replace
from datetime import datetime, timedelta
import json

import pytest

from app.experiments.b_livelihood_days_v1 import open_b_livelihood_world_v1
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.core_b_physical_effect_v2 import (
    EFFECT_CONTRACT_V2, PhysicalEffectBlocked, enroll_b_physical_effect_v2,
)
from app.simulation.core_b_physical_effect_verify_v2 import certify_b_physical_effect_v2
from app.simulation.core_b_time_coverage_v1 import certify_b_physical_time_v1
from app.simulation.needs import NeedsRates
from app.simulation.physical_time_v1 import PhysicalTimeEngineV1
from app.simulation.resident_activity_biology_v1 import BiologyPhysicalTimeAdapterV1
from app.simulation.resident_activity_economy_v1 import EconomyDueV1
from app.simulation.resident_activity_lifecycle import (
    ActivityBoundaryV1, ResidentActivityLifecycleV1,
)
from app.simulation.resident_livelihood_binding_v1 import (
    BiologyLivelihoodCompletionV1, BiologyLivelihoodResourcesV1,
)
from app.simulation.resident_livelihood_dispatcher_v1 import (
    ExplicitOfflineLivelihoodFixtureV1, ResidentLivelihoodDispatcherV1,
)


def advance(core, world, people, seconds, prefix="effect"):
    target = world.simulation_time + timedelta(seconds=seconds)
    receipts = []
    while world.simulation_time < target:
        req = ActivityBoundaryV1(
            world.world_id, f"{prefix}:{world.simulation_tick}",
            world.simulation_time, world.simulation_tick, target)
        receipts.append(core.advance_to_next_boundary(req, world, people))
    return receipts


def _fixture(tmp_path, *, days=90, fault=None):
    store, world, people, core = open_b_livelihood_world_v1(
        tmp_path / f"effect{days}.sqlite", days=days, seed=77, fault=fault)
    if days == 30:
        enroll_b_physical_effect_v2(core, world, people)
    return store, world, people, core


@pytest.mark.parametrize("days", [30, 90])
def test_real_idle_twelve_body_day_v2_read_only_replay_restart(tmp_path, days):
    store, world, people, core = _fixture(tmp_path, days=days)
    opening = {p.character_id: p.body.age_days for p in people}
    req = ActivityBoundaryV1(world.world_id, "effect:day0",
                             world.simulation_time, world.simulation_tick,
                             world.simulation_time + timedelta(days=1))
    receipt = core.advance_to_next_boundary(req, world, people)
    assert len(receipt["physical_receipt_ids"]) == 12
    evidence = certify_b_physical_effect_v2(store, world.world_id)
    assert evidence["contract_version"] == EFFECT_CONTRACT_V2
    assert len(evidence["complete_day_end_checkpoints"]) == 1
    assert set(evidence["charged_seconds_per_resident"].values()) == {86400}
    assert evidence["verified_day_end_resident_records"] == 12
    assert all(p.body.age_days == pytest.approx(opening[p.character_id] + 1)
               for p in people)
    assert certify_b_physical_time_v1(
        store, world.world_id, required_days=1)["verified_day_end_resident_records"] == 12
    reopened = SQLiteStore(store.database_path)
    w = reopened.load_world(world.world_id)
    ps = [reopened.load_character(p.character_id) for p in people]
    again = ResidentActivityLifecycleV1(
        reopened, BiologyLivelihoodResourcesV1(), BiologyPhysicalTimeAdapterV1(),
        EconomyDueV1(reopened), BiologyLivelihoodCompletionV1(reopened))
    assert again.advance_to_next_boundary(req, w, ps) == receipt
    assert certify_b_physical_effect_v2(reopened, world.world_id) == evidence
    with pytest.raises(PhysicalEffectBlocked):
        certify_b_physical_effect_v2(store, world.world_id, required_days=days)


@pytest.mark.parametrize("attack", [
    "digest", "carry", "before", "passive", "profile", "v1_digest",
    "missing_effect", "missing_day", "head_carry", "orphan_terminal",
])
def test_mutation_cannot_launder_physical_effect(tmp_path, attack):
    store, world, people, core = _fixture(tmp_path)
    advance(core, world, people, 86400)
    assert certify_b_physical_effect_v2(store, world.world_id)
    with store._connect() as c:
        if attack in ("digest", "carry", "before", "passive", "orphan_terminal"):
            r = c.execute("""SELECT rowid,receipt_json FROM
                core_activity_physical_effect_receipts_v2 ORDER BY rowid LIMIT 1""").fetchone()
            data = json.loads(r["receipt_json"])
            if attack == "digest":
                data["body_passive_sha256"] = "0" * 64
            elif attack == "carry":
                carry = json.loads(data["carry_after_json"])
                carry["deferred_muscle_gain_kg"] = 0.5
                data["carry_after_json"] = json.dumps(carry)
            elif attack == "before":
                body = json.loads(data["body_before_json"])
                body["hunger"] = 0.19
                data["body_before_json"] = json.dumps(body)
            elif attack == "passive":
                body = json.loads(data["body_after_passive_json"])
                body["energy"] = 0.91
                data["body_after_passive_json"] = json.dumps(body)
            else:
                data["terminals"] = [{
                    "action_id": "fabricated-sleep", "kind": "sleep",
                    "status": "completed", "started_at": "2035-01-01T00:00:00+00:00",
                    "ends_at": "2035-01-01T02:00:00+00:00",
                    "terminal": {"domain_receipt_ids": ["biology:complete:fake"]},
                }]
            c.execute("""UPDATE core_activity_physical_effect_receipts_v2
                SET receipt_json=? WHERE rowid=?""", (json.dumps(data), r["rowid"]))
        elif attack == "profile":
            c.execute("""UPDATE core_activity_physical_effect_enrollments_v2
                SET profile_sha256=? WHERE world_id=?""", ("0"*64, world.world_id))
        elif attack == "v1_digest":
            r = c.execute("""SELECT rowid,receipt_json FROM
                core_activity_physical_receipts_v1 LIMIT 1""").fetchone()
            d = json.loads(r["receipt_json"])
            d["body_after_sha256"] = "e"*64
            c.execute("""UPDATE core_activity_physical_receipts_v1
                SET receipt_json=? WHERE rowid=?""", (json.dumps(d), r["rowid"]))
        elif attack == "missing_effect":
            c.execute("""DELETE FROM core_activity_physical_effect_receipts_v2
                WHERE rowid=(SELECT MIN(rowid) FROM core_activity_physical_effect_receipts_v2)""")
        elif attack == "missing_day":
            c.execute("""DELETE FROM core_activity_day_snapshots_v1
                WHERE rowid=(SELECT MIN(rowid) FROM core_activity_day_snapshots_v1)""")
        else:
            c.execute("""UPDATE core_activity_physical_carry_v1
                SET carry_json=? WHERE world_id=? AND actor_id=?""",
                ('{"contract_version":"biology.physical_time.v1","deferred_muscle_gain_kg":0.5}',
                 world.world_id, people[0].character_id))
    with pytest.raises(PhysicalEffectBlocked):
        certify_b_physical_effect_v2(store, world.world_id)


def test_injected_alternate_rates_rejected_before_any_clock_or_receipt(tmp_path):
    store, world, people, core = _fixture(tmp_path)
    alt = BiologyPhysicalTimeAdapterV1(
        PhysicalTimeEngineV1(needs_rates=replace(NeedsRates(), hunger_per_hour=0.1)))
    injected = ResidentActivityLifecycleV1(
        store, BiologyLivelihoodResourcesV1(), alt, EconomyDueV1(store),
        BiologyLivelihoodCompletionV1(store))
    with pytest.raises(PhysicalEffectBlocked, match="Alternate-rate"):
        advance(injected, world, people, 7200)
    assert world.simulation_tick == 0
    with store._connect() as c:
        assert c.execute("SELECT COUNT(*) FROM core_activity_boundaries_v1").fetchone()[0] == 0
        assert c.execute("SELECT COUNT(*) FROM core_activity_physical_effect_receipts_v2").fetchone()[0] == 0


@pytest.mark.parametrize("stage", ["after_body_sql", "after_biology_completion_sql",
                                   "after_physical_effect_receipt_sql", "after_receipt_sql"])
def test_partial_sql_fault_rolls_back_full_physical_v2(tmp_path, stage):
    state = {"armed": False}
    def fault(at):
        if state["armed"] and at == stage:
            raise RuntimeError("injected SQL failure")
    store, world, people, core = _fixture(tmp_path, fault=fault)
    before = [p.model_dump_json() for p in people]
    state["armed"] = True
    with pytest.raises(RuntimeError, match="injected"):
        advance(core, world, people, 3600)
    state["armed"] = False
    assert world.simulation_tick == 0
    assert [p.model_dump_json() for p in people] == before
    with store._connect() as c:
        for table in ("core_activity_boundaries_v1", "core_activity_physical_effect_receipts_v2",
                      "core_activity_physical_receipts_v1"):
            assert c.execute(f"SELECT COUNT(*) FROM {table} WHERE world_id=?",
                             (world.world_id,)).fetchone()[0] == 0
    advance(core, world, people, 3600)
    assert certify_b_physical_effect_v2(store, world.world_id)


@pytest.mark.parametrize("work_id,idle_id,work_first", [
    ("day:1", "day", True), ("day:1", "day", False), ("DAY", "day", True),
    ("day", "d_y", True), ("day", "%", True),
])
def test_boundary_ids_are_literal_in_writer_and_replay(tmp_path, work_id, idle_id, work_first):
    store, world, people, core = _fixture(tmp_path, days=30)
    dispatcher = ResidentLivelihoodDispatcherV1(core)
    for boundary in ((work_id, idle_id) if work_first else (idle_id, work_id)):
        if boundary == work_id:
            result = dispatcher.invite(world, people, people[6].character_id,
                ExplicitOfflineLivelihoodFixtureV1(preference=("work",)))
            assert result["status"] == "active"
        request = ActivityBoundaryV1(
            world.world_id, boundary, world.simulation_time, world.simulation_tick,
            world.simulation_time + timedelta(seconds=100))
        core.advance_to_next_boundary(request, world, people)
    assert certify_b_physical_effect_v2(store, world.world_id)["boundary_count"] == 2


def test_b90_world_commitment_checked_after_opening(tmp_path):
    store, world, people, core = _fixture(tmp_path)
    advance(core, world, people, 60)
    assert certify_b_physical_effect_v2(store, world.world_id)
    with store._connect() as c:
        c.execute("UPDATE core_activity_b_horizon_enrollments_v1 SET new_world_sha256=?",
                  ("b" * 64,))
    with pytest.raises(PhysicalEffectBlocked, match="opening world"):
        certify_b_physical_effect_v2(store, world.world_id)


def test_actual_paid_work_11_passive_and_receipt_link(tmp_path):
    store, world, people, core = _fixture(tmp_path, days=30)
    dispatcher = ResidentLivelihoodDispatcherV1(core)
    choices = ExplicitOfflineLivelihoodFixtureV1(preference=("work",))
    launched = None
    for p in people:
        result = dispatcher.invite(world, people, p.character_id, choices)
        if result["status"] == "active":
            launched = result
            break
    assert launched is not None
    advance(core, world, people, 100)
    proof = certify_b_physical_effect_v2(store, world.world_id)
    assert proof["boundary_count"] == 1
    assert set(proof["charged_seconds_per_resident"].values()) == {100}
    with store._connect() as c:
        c.execute("""DELETE FROM core_activity_paid_receipts_v1
            WHERE action_id=?""", (launched["action_id"],))
    with pytest.raises(PhysicalEffectBlocked):
        certify_b_physical_effect_v2(store, world.world_id)


@pytest.mark.parametrize("refill", [True, False])
def test_genuine_overlapping_sleep_and_finite_drink_12_body_receipts(tmp_path, refill):
    store, world, people, core = open_b_livelihood_world_v1(
        tmp_path / "physical-openings.sqlite", days=30, fatigued=True,
        test_opening_physical_assets=True)
    enroll_b_physical_effect_v2(core, world, people)
    dispatcher = ResidentLivelihoodDispatcherV1(core)
    sleeper, drinker = people[0], people[6]  # same site, different bodies
    assert dispatcher.invite(
        world, people, sleeper.character_id,
        ExplicitOfflineLivelihoodFixtureV1(preference=("sleep",)))["status"] == "active"
    assert dispatcher.invite(
        world, people, drinker.character_id,
        ExplicitOfflineLivelihoodFixtureV1(preference=("drink",)))["status"] == "active"
    parts = advance(core, world, people, 7200, prefix="real-physical")
    assert len(parts) >= 2
    assert sum(r["elapsed_seconds"] for r in parts) == 7200
    assert world.objects["test-water-0"].properties["water_quantity_ml"] == 0
    proof = certify_b_physical_effect_v2(store, world.world_id)
    assert proof["boundary_count"] == len(parts)
    assert set(proof["charged_seconds_per_resident"].values()) == {7200}
    assert sleeper.body.energy > 0.15
    assert drinker.body.thirst <= 0.1
    assert all(p.body.age_days == pytest.approx(18 * 365 + 7200 / 86400)
               for p in people)
    if refill:
        # A later sleep completion cannot replenish an idle water source,
        # even with the persisted head and last receipt changed together.
        world.objects["test-water-0"].properties["water_quantity_ml"] = 250
        with store._connect() as c:
            c.execute("UPDATE world_snapshots SET state_json=?", (world.model_dump_json(),))
            c.execute("""UPDATE core_activity_physical_effect_boundaries_v2
                SET world_after_json=? WHERE boundary_id=?""",
                (world.model_dump_json(), parts[-1]["boundary_id"]))
        with pytest.raises(PhysicalEffectBlocked, match="Unexpected world mutation"):
            certify_b_physical_effect_v2(store, world.world_id)
        return
    # Missing source water cannot be reclassified as no-op hydration.
    with store._connect() as c:
        row = c.execute("""SELECT rowid,world_after_json FROM
            core_activity_physical_effect_boundaries_v2 ORDER BY rowid LIMIT 1""").fetchone()
        altered = json.loads(row["world_after_json"])
        altered["objects"]["test-water-0"]["properties"]["water_quantity_ml"] = 250
        c.execute("""UPDATE core_activity_physical_effect_boundaries_v2
            SET world_after_json=? WHERE rowid=?""",
            (json.dumps(altered), row["rowid"]))
    with pytest.raises(PhysicalEffectBlocked):
        certify_b_physical_effect_v2(store, world.world_id)


def test_forged_sleep_bonus_even_with_recomputed_digest_is_not_certified(tmp_path):
    store, world, people, core = open_b_livelihood_world_v1(
        tmp_path / "forged-sleep.sqlite", days=30, fatigued=True,
        test_opening_physical_assets=True)
    enroll_b_physical_effect_v2(core, world, people)
    dispatcher = ResidentLivelihoodDispatcherV1(core)
    sleeper = people[0]
    assert dispatcher.invite(
        world, people, sleeper.character_id,
        ExplicitOfflineLivelihoodFixtureV1(preference=("sleep",)))["status"] == "active"
    advance(core, world, people, 7200)
    assert certify_b_physical_effect_v2(store, world.world_id)
    from app.simulation.core_b_physical_effect_v2 import _hash
    with store._connect() as c:
        row = c.execute("""SELECT rowid,receipt_json FROM
            core_activity_physical_effect_receipts_v2 WHERE actor_id=?
            ORDER BY rowid DESC LIMIT 1""", (sleeper.character_id,)).fetchone()
        record = json.loads(row["receipt_json"])
        body = json.loads(record["body_after_completion_json"])
        body["energy"] += 0.20
        forged = json.dumps(body, separators=(",", ":"))
        record["body_after_completion_json"] = forged
        record["needs_completion"]["energy"] = body["energy"]
        record["body_completion_sha256"] = _hash(forged)  # coherent format; false law
        c.execute("""UPDATE core_activity_physical_effect_receipts_v2 SET
            receipt_json=? WHERE rowid=?""", (json.dumps(record), row["rowid"]))
    with pytest.raises(PhysicalEffectBlocked):
        certify_b_physical_effect_v2(store, world.world_id)


def test_real_paid_flour_purchase_and_eat_certify_v2_with_source_guard(tmp_path):
    """Genuine Economist debit + Biology relief must certify; forged origin may not."""
    from app.domain.enterprise import EnterprisePurchase

    store, world, people, core = _fixture(tmp_path, days=30)
    dispatcher = ResidentLivelihoodDispatcherV1(core)
    eater = people[6]  # Worker at the first firm's location; not the seller.
    purchased = dispatcher.invite(
        world, people, eater.character_id,
        ExplicitOfflineLivelihoodFixtureV1(preference=("buy",)))
    assert purchased["status"] == "active"
    buy_intervals = advance(core, world, people, 300, prefix="v2-paid-buy")
    assert sum(r["elapsed_seconds"] for r in buy_intervals) == 300
    with store._connect() as c:
        rows = c.execute("""SELECT purchase_json FROM enterprise_purchases
            WHERE world_id=?""", (world.world_id,)).fetchall()
        purchases = [EnterprisePurchase.model_validate_json(r["purchase_json"])
                     for r in rows]
        matches = [p for p in purchases if p.buyer_character_id == eater.character_id]
        assert len(matches) == 1
        purchase = matches[0]
        assert c.execute("""SELECT 1 FROM economic_transactions
            WHERE world_id=? AND transaction_id=?""",
            (world.world_id, purchase.transaction_id)).fetchone() is not None
        assert c.execute("""SELECT COUNT(*) FROM economy_b_eat_debits_v1
            WHERE world_id=?""", (world.world_id,)).fetchone()[0] == 0

    # Biology's original hunger accumulation, never fabricated food or time.
    advance(core, world, people, 16 * 3600, prefix="v2-paid-hunger")
    assert eater.body.hunger >= 0.4
    meal = dispatcher.invite(
        world, people, eater.character_id,
        ExplicitOfflineLivelihoodFixtureV1(preference=("eat",)))
    assert meal["status"] == "active"
    before = eater.body.hunger
    eat_intervals = advance(core, world, people, 1800, prefix="v2-paid-eat")
    assert sum(r["elapsed_seconds"] for r in eat_intervals) == 1800
    assert eater.body.hunger < before

    with store._connect() as c:
        debit_row = c.execute("""SELECT receipt_json FROM economy_b_eat_debits_v1
            WHERE world_id=? AND action_id=?""",
            (world.world_id, meal["action_id"])).fetchone()
        owner_row = c.execute("""SELECT receipt_json FROM
            core_activity_livelihood_receipts_v1
            WHERE world_id=? AND action_id=?""",
            (world.world_id, meal["action_id"])).fetchone()
        assert debit_row is not None and owner_row is not None
        debit, owner = json.loads(debit_row["receipt_json"]), json.loads(owner_row["receipt_json"])
        assert debit["actor_id"] == eater.character_id
        assert debit["purchase_id"] == purchase.purchase_id
        assert debit["purchase_transaction_id"] == purchase.transaction_id
        assert debit["quantity_before_units"] - debit["quantity_after_units"] == 1
        assert owner["economy"]["debit_receipt_id"] == debit["debit_receipt_id"]
        assert owner["biology"]["debit_receipt_id"] == debit["debit_receipt_id"]
        assert owner["biology"]["hunger_after"] == eater.body.hunger
    certificate = certify_b_physical_effect_v2(store, world.world_id)
    assert set(certificate["charged_seconds_per_resident"].values()) == {
        300 + 16 * 3600 + 1800
    }
    assert certify_b_physical_effect_v2(
        SQLiteStore(store.database_path), world.world_id) == certificate

    # Even mutually consistent, forged owner+Economy+Biology JSON cannot
    # launder a non-existent paid origin transaction.
    debit["purchase_transaction_id"] = "forged-unpaid-transaction"
    owner["economy"]["purchase_transaction_id"] = "forged-unpaid-transaction"
    owner["biology"]["purchase_transaction_id"] = "forged-unpaid-transaction"
    with store._connect() as c:
        c.execute("""UPDATE economy_b_eat_debits_v1 SET receipt_json=?
            WHERE world_id=? AND action_id=?""",
            (json.dumps(debit), world.world_id, meal["action_id"]))
        c.execute("""UPDATE core_activity_livelihood_receipts_v1 SET receipt_json=?
            WHERE world_id=? AND action_id=?""",
            (json.dumps(owner), world.world_id, meal["action_id"]))
    with pytest.raises(PhysicalEffectBlocked, match="genuine paid origin"):
        certify_b_physical_effect_v2(store, world.world_id)


def _certified_real_paid_meal(tmp_path):
    """Actual B buy, 12-resident elapsed time, consumed portion, valid v2 proof."""
    from app.domain.enterprise import EnterprisePurchase

    store, world, people, core = _fixture(tmp_path, days=30)
    eater = people[6]
    dispatcher = ResidentLivelihoodDispatcherV1(core)
    buy = dispatcher.invite(
        world, people, eater.character_id,
        ExplicitOfflineLivelihoodFixtureV1(preference=("buy",)))
    assert buy["status"] == "active"
    advance(core, world, people, 300, prefix="adversarial-paid-buy")
    with store._connect() as c:
        purchases = [EnterprisePurchase.model_validate_json(r["purchase_json"])
                     for r in c.execute(
                         "SELECT purchase_json FROM enterprise_purchases WHERE world_id=?",
                         (world.world_id,))]
    owned = [p for p in purchases if p.buyer_character_id == eater.character_id]
    assert len(owned) == 1
    purchase = owned[0]
    advance(core, world, people, 16 * 3600, prefix="adversarial-real-hunger")
    assert eater.body.hunger >= 0.4
    meal = dispatcher.invite(
        world, people, eater.character_id,
        ExplicitOfflineLivelihoodFixtureV1(preference=("eat",)))
    assert meal["status"] == "active"
    before = eater.body.hunger
    advance(core, world, people, 1800, prefix="adversarial-paid-eat")
    assert eater.body.hunger < before
    proof = certify_b_physical_effect_v2(store, world.world_id)
    assert set(proof["charged_seconds_per_resident"].values()) == {
        300 + 16 * 3600 + 1800
    }
    assert certify_b_physical_effect_v2(
        SQLiteStore(store.database_path), world.world_id) == proof
    return store, world, people, purchase, meal



def test_three_record_clamped_food_relief_cannot_rewrite_true_start_world(tmp_path):
    """Biology #225 P1: coherent owner+hold+intent policy forgery must be rejected.

    All authoritative v2 boundary/opening worlds, paid debits and body history
    are untouched. Both original and forged relief clamp hunger to zero.
    """
    store, world, people, purchase, meal = _certified_real_paid_meal(tmp_path)
    aid = meal["action_id"]
    with store._connect() as c:
        owner = json.loads(c.execute(
            """SELECT receipt_json FROM core_activity_livelihood_receipts_v1
               WHERE world_id=? AND action_id=?""",
            (world.world_id, aid)).fetchone()["receipt_json"])
        reserved = json.loads(c.execute(
            """SELECT reservation_json FROM core_activity_owned_food_biology_v1
               WHERE world_id=? AND action_id=?""",
            (world.world_id, aid)).fetchone()["reservation_json"])
        intent = json.loads(c.execute(
            """SELECT start_world_json FROM core_activity_livelihood_intents_v1
               WHERE world_id=? AND action_id=?""",
            (world.world_id, aid)).fetchone()["start_world_json"])
        started = c.execute(
            """SELECT started_at FROM core_activity_actions_v1
               WHERE world_id=? AND action_id=?""",
            (world.world_id, aid)).fetchone()["started_at"]
        causal_worlds = [
            json.loads(r["world_before_json"])
            for r in c.execute(
                """SELECT world_before_json FROM core_activity_physical_effect_boundaries_v2
                   WHERE world_id=?""", (world.world_id,))
            if datetime.fromisoformat(json.loads(r["world_before_json"])["simulation_time"])
            == datetime.fromisoformat(started)
        ]
        assert len(causal_worlds) == 1
        assert causal_worlds[0] == intent
        assert owner["biology"]["hunger_before"] < 0.55
        assert owner["biology"]["hunger_after"] == 0.0
        assert owner["biology"]["hunger_relief"] == reserved["hunger_relief"] == 0.55

        owner["biology"]["hunger_relief"] = 0.99
        reserved["hunger_relief"] = 0.99
        intent["properties"]["paid_flour_hunger_relief"] = 0.99
        c.execute(
            """UPDATE core_activity_livelihood_receipts_v1 SET receipt_json=?
               WHERE world_id=? AND action_id=?""",
            (json.dumps(owner), world.world_id, aid))
        c.execute(
            """UPDATE core_activity_owned_food_biology_v1 SET reservation_json=?
               WHERE world_id=? AND action_id=?""",
            (json.dumps(reserved), world.world_id, aid))
        c.execute(
            """UPDATE core_activity_livelihood_intents_v1 SET start_world_json=?
               WHERE world_id=? AND action_id=?""",
            (json.dumps(intent), world.world_id, aid))
    with pytest.raises(PhysicalEffectBlocked, match="food start world"):
        certify_b_physical_effect_v2(store, world.world_id)


@pytest.mark.parametrize("attack", [
    "delete_two_postings", "delete_one_posting", "alter_posting_amount",
    "wrong_buyer", "wrong_sale_kind", "wrong_sale_amount",
    "wrong_payer", "wrong_payee", "wrong_original_buy_actor",
    "wrong_received_stack",
])
def test_real_paid_eat_refuses_forged_historical_payment(tmp_path, attack):
    """Read-only v2 cannot certify food absent buyer/seller and balanced transfer."""
    store, world, people, purchase, meal = _certified_real_paid_meal(tmp_path)
    with store._connect() as c:
        where = (world.world_id, purchase.transaction_id)
        postings = c.execute(
            "SELECT rowid FROM economic_ledger_entries "
            "WHERE world_id=? AND transaction_id=?", where).fetchall()
        assert len(postings) == 2
        if attack == "delete_two_postings":
            c.execute("DELETE FROM economic_ledger_entries "
                      "WHERE world_id=? AND transaction_id=?", where)
        elif attack == "delete_one_posting":
            c.execute("DELETE FROM economic_ledger_entries WHERE rowid=?",
                      (postings[0]["rowid"],))
        elif attack == "alter_posting_amount":
            c.execute("""UPDATE economic_ledger_entries SET amount_minor=amount_minor+1
                WHERE rowid=?""", (postings[0]["rowid"],))
        elif attack in ("wrong_buyer", "wrong_received_stack"):
            row = c.execute("""SELECT purchase_json FROM enterprise_purchases
                WHERE world_id=? AND purchase_id=?""",
                (world.world_id, purchase.purchase_id)).fetchone()
            payload = json.loads(row["purchase_json"])
            if attack == "wrong_buyer":
                payload["buyer_character_id"] = people[7].character_id
            else:
                payload["received_stack_id"] = "fake-paid-food-stack"
            c.execute("""UPDATE enterprise_purchases SET purchase_json=?
                WHERE world_id=? AND purchase_id=?""",
                (json.dumps(payload), world.world_id, purchase.purchase_id))
        elif attack == "wrong_original_buy_actor":
            buy_action = purchase.idempotency_key[len("economy-b-buy:"):]
            c.execute("""UPDATE economy_b_purchase_receipts_v1 SET actor_id=?
                WHERE world_id=? AND action_id=?""",
                (people[7].character_id, world.world_id, buy_action))
        else:
            row = c.execute("""SELECT transaction_json FROM economic_transactions
                WHERE world_id=? AND transaction_id=?""", where).fetchone()
            payload = json.loads(row["transaction_json"])
            if attack == "wrong_sale_kind":
                payload["kind"] = "wage"
            elif attack == "wrong_sale_amount":
                payload["amount_minor"] += 1
            elif attack == "wrong_payer":
                payload["debit_account_id"] = payload["credit_account_id"]
            elif attack == "wrong_payee":
                payload["credit_account_id"] = payload["debit_account_id"]
            c.execute("""UPDATE economic_transactions SET transaction_json=?
                WHERE world_id=? AND transaction_id=?""",
                (json.dumps(payload), *where))
    with pytest.raises(PhysicalEffectBlocked):
        certify_b_physical_effect_v2(store, world.world_id)


@pytest.mark.parametrize("attack", ["relief", "actor", "volume"])
def test_signed_drink_reservation_cannot_invent_physical_relief(tmp_path, attack):
    """Genuine finite water with 12 passive bodies, then only signed hold is forged."""
    store, world, people, core = open_b_livelihood_world_v1(
        tmp_path / "signed-water-reservation.sqlite", days=30, fatigued=True,
        test_opening_physical_assets=True)
    enroll_b_physical_effect_v2(core, world, people)
    drinker = people[6]
    dispatcher = ResidentLivelihoodDispatcherV1(core)
    action = dispatcher.invite(
        world, people, drinker.character_id,
        ExplicitOfflineLivelihoodFixtureV1(preference=("drink",)))
    assert action["status"] == "active"
    advance(core, world, people, 7200, prefix="adversarial-signed-water")
    proof = certify_b_physical_effect_v2(store, world.world_id)
    assert set(proof["charged_seconds_per_resident"].values()) == {7200}
    with store._connect() as c:
        row = c.execute("""SELECT reservation_json FROM
            core_activity_drink_reservations_v1 WHERE world_id=? AND action_id=?""",
            (world.world_id, action["action_id"])).fetchone()
        assert row is not None
        payload = json.loads(row["reservation_json"])
        if attack == "relief":
            payload["thirst_relief"] = (
                0.99 if payload["thirst_relief"] != 0.99 else 0.01)
        elif attack == "actor":
            payload["actor_id"] = people[7].character_id
        else:
            payload["volume_ml"] += 1
        c.execute("""UPDATE core_activity_drink_reservations_v1 SET reservation_json=?
            WHERE world_id=? AND action_id=?""",
            (json.dumps(payload), world.world_id, action["action_id"]))
    with pytest.raises(PhysicalEffectBlocked):
        certify_b_physical_effect_v2(store, world.world_id)


@pytest.mark.parametrize("field", ["character_id", "world_id"])
def test_midnight_snapshot_actor_and_world_identity_cannot_be_forged(tmp_path, field):
    """Matching body alone must not certify another resident or another world."""
    store, world, people, core = _fixture(tmp_path, days=30)
    advance(core, world, people, 86400, prefix="adversarial-midnight")
    proof = certify_b_physical_effect_v2(store, world.world_id)
    assert proof["verified_day_end_resident_records"] == 12
    with store._connect() as c:
        row = c.execute("""SELECT rowid,state_json FROM core_activity_day_snapshots_v1
            WHERE world_id=? AND actor_id=?""",
            (world.world_id, people[0].character_id)).fetchone()
        assert row is not None
        payload = json.loads(row["state_json"])
        payload[field] = (people[1].character_id if field == "character_id"
                          else "another-world")
        c.execute("""UPDATE core_activity_day_snapshots_v1 SET state_json=?
            WHERE rowid=?""", (json.dumps(payload), row["rowid"]))
    with pytest.raises(PhysicalEffectBlocked, match="snapshot actor/world identity"):
        certify_b_physical_effect_v2(store, world.world_id)


@pytest.mark.parametrize("attack", [
    "owner_actor", "owner_relief", "owner_stack", "owner_started",
    "reservation_relief", "reservation_actor", "reservation_stack",
    "start_policy_relief", "start_actor_location",
])
def test_biology_owned_food_completion_matches_signed_hold(tmp_path, attack):
    """V2 must bind nutrition and real eater to the immutable typed start hold."""
    store, world, people, purchase, meal = _certified_real_paid_meal(tmp_path)
    aid = meal["action_id"]
    with store._connect() as c:
        row = c.execute("""SELECT receipt_json FROM core_activity_livelihood_receipts_v1
            WHERE world_id=? AND action_id=?""", (world.world_id, aid)).fetchone()
        assert row is not None
        owner = json.loads(row["receipt_json"])
        hold = c.execute("""SELECT reservation_json FROM
            core_activity_owned_food_biology_v1 WHERE world_id=? AND action_id=?""",
            (world.world_id, aid)).fetchone()
        assert hold is not None
        reserved = json.loads(hold["reservation_json"])
        if attack == "owner_actor":
            owner["biology"]["actor_id"] = people[7].character_id
        elif attack == "owner_relief":
            # Both relief values clamp to zero: arithmetic alone cannot prove
            # nutrition provenance without the original signed food reservation.
            assert owner["biology"]["hunger_after"] == 0.0
            assert owner["biology"]["hunger_before"] < 0.55
            owner["biology"]["hunger_relief"] = 0.99
        elif attack == "owner_stack":
            owner["biology"]["stack_id"] = "forged-biology-stack"
        elif attack == "owner_started":
            owner["biology"]["started_at"] = "2034-12-31T00:00:00+00:00"
        elif attack == "reservation_relief":
            reserved["hunger_relief"] = 0.99
        elif attack == "reservation_actor":
            reserved["actor_id"] = people[7].character_id
        elif attack == "reservation_stack":
            reserved["stack_id"] = "forged-signed-food-stack"
        elif attack in ("start_policy_relief", "start_actor_location"):
            row = c.execute("""SELECT start_world_json,start_actor_json
                FROM core_activity_livelihood_intents_v1
                WHERE world_id=? AND action_id=?""", (world.world_id, aid)).fetchone()
            assert row is not None
            if attack == "start_policy_relief":
                start = json.loads(row["start_world_json"])
                start["properties"]["paid_flour_hunger_relief"] = 0.99
                c.execute("""UPDATE core_activity_livelihood_intents_v1
                    SET start_world_json=? WHERE world_id=? AND action_id=?""",
                    (json.dumps(start), world.world_id, aid))
            else:
                start = json.loads(row["start_actor_json"])
                start["body"]["location_id"] = "forged-location"
                c.execute("""UPDATE core_activity_livelihood_intents_v1
                    SET start_actor_json=? WHERE world_id=? AND action_id=?""",
                    (json.dumps(start), world.world_id, aid))
        c.execute("""UPDATE core_activity_livelihood_receipts_v1 SET receipt_json=?
            WHERE world_id=? AND action_id=?""",
            (json.dumps(owner), world.world_id, aid))
        c.execute("""UPDATE core_activity_owned_food_biology_v1 SET reservation_json=?
            WHERE world_id=? AND action_id=?""",
            (json.dumps(reserved), world.world_id, aid))
    with pytest.raises(PhysicalEffectBlocked):
        certify_b_physical_effect_v2(store, world.world_id)


@pytest.mark.parametrize("field", ["character_id", "world_id"])
def test_final_head_identity_rejects_coherently_rehashed_state(tmp_path, field):
    """A matching body and recomputed carry CAS hash cannot rename a resident."""
    from hashlib import sha256
    from app.domain.models import CharacterState

    store, world, people, core = _fixture(tmp_path, days=30)
    advance(core, world, people, 86400, prefix="adversarial-final-head")
    assert certify_b_physical_effect_v2(store, world.world_id)
    with store._connect() as c:
        row = c.execute("""SELECT character_id,state_json FROM character_snapshots
            WHERE world_id=? AND character_id=?""",
            (world.world_id, people[0].character_id)).fetchone()
        assert row is not None
        saved = CharacterState.model_validate_json(row["state_json"])
        forged = saved.model_copy(update={
            field: people[1].character_id if field == "character_id" else "another-world"
        }).model_dump_json()
        c.execute("""UPDATE character_snapshots SET state_json=?
            WHERE world_id=? AND character_id=?""",
            (forged, world.world_id, row["character_id"]))
        c.execute("""UPDATE core_activity_physical_carry_v1
            SET body_snapshot_sha256=? WHERE world_id=? AND actor_id=?""",
            (sha256(forged.encode()).hexdigest(), world.world_id, row["character_id"]))
    with pytest.raises(PhysicalEffectBlocked, match="final.*identity"):
        certify_b_physical_effect_v2(store, world.world_id)

"""Independent Issue #219 adversarial checks against Core #218 exact production gate.

No production monkeypatches, no fabricated autonomous resident consent and no
acceptance threshold changes. Reuse only the canonical world constructor.
"""
from dataclasses import replace
from datetime import timedelta
from hashlib import sha256
import json
import sqlite3

import pytest

from app.simulation.resident_activity_lifecycle import (
    ActivityBlocked, ActivityStartV1, PaidWorkTermsV1,
)
from app.simulation.resident_livelihood_dispatcher_v1 import (
    ExplicitOfflineLivelihoodFixtureV1, _decision_digest, validate_decision,
)
from test_resident_livelihood_dispatcher_v1 import (
    boundary, sourced_funded_world, upgraded,
)


def _sql_fingerprint(store):
    """Whole persisted database, not just a selected world/character fixture."""
    with sqlite3.connect(store.database_path) as c:
        return sha256("\n".join(c.iterdump()).encode("utf-8")).hexdigest()


def _facts(store, world, people):
    with store._connect() as c:
        counts = {
            table: c.execute("SELECT COUNT(*) FROM " + table).fetchone()[0]
            for table in (
                "core_activity_actions_v1",
                "core_activity_boundaries_v1",
                "core_activity_physical_receipts_v1",
                "enterprise_purchases",
                "work_records",
                "economic_ledger_entries",
            )
        }
        ledger = c.execute(
            "SELECT COALESCE(SUM(amount_minor),0) FROM economic_ledger_entries "
            "WHERE world_id=?", (world.world_id,)
        ).fetchone()[0]
    return (world.model_dump_json(),
            tuple(p.model_dump_json() for p in people), counts, ledger,
            _sql_fingerprint(store))


def test_qa219_foreign_private_wallet_and_unseen_audit_do_not_change_actor_view(tmp_path):
    data, core, gateway = upgraded(tmp_path)
    store, world, people = data[:3]
    worker = people[1]
    other_wallet = data[11]  # Manager's *personal* account, not the employer treasury.
    baseline = gateway.observe(world, people, worker.character_id)
    with store._connect() as c:
        old = c.execute(
            "SELECT balance_minor,account_json FROM economic_accounts WHERE account_id=?",
            (other_wallet.account_id,)
        ).fetchone()
        assert old is not None
        altered = json.loads(old["account_json"])
        altered["balance_minor"] = old["balance_minor"] + 731
        c.execute("UPDATE economic_accounts SET balance_minor=?,account_json=? "
                  "WHERE account_id=?",
                  (altered["balance_minor"], json.dumps(altered), other_wallet.account_id))
        c.execute("""INSERT INTO core_activity_events_v1
            (event_id,world_id,at_utc,actor_id,kind,cause_id,event_json)
            VALUES(?,?,?,?,?,?,?)""",
            ("qa219-unseen-debug", world.world_id, world.simulation_time.isoformat(),
             people[0].character_id, "audit.private",
             "qa219-canary", '{"unseen_private_future":"QA219-NEVER-EXPOSE"}'))
    try:
        after = gateway.observe(world, people, worker.character_id)
        assert after == baseline
        assert "QA219-NEVER-EXPOSE" not in repr(after)
        assert "731" not in repr(after)
    finally:
        with store._connect() as c:
            c.execute("UPDATE economic_accounts SET balance_minor=?,account_json=? "
                      "WHERE account_id=?",
                      (old["balance_minor"], old["account_json"], other_wallet.account_id))
            c.execute("DELETE FROM core_activity_events_v1 WHERE event_id=?",
                      ("qa219-unseen-debug",))
    assert gateway.observe(world, people, worker.character_id) == baseline


def test_qa219_observer_is_read_only_and_offline_fixture_is_deterministic(tmp_path):
    data, core, gateway = upgraded(tmp_path)
    store, world, people = data[:3]
    worker_id = people[1].character_id
    before = _facts(store, world, people)
    views = [gateway.observe(world, people, worker_id) for _ in range(3)]
    assert views[0] == views[1] == views[2]
    fixture = ExplicitOfflineLivelihoodFixtureV1(preference=("work",))
    assert fixture.decide(views[0]) == fixture.decide(views[2])
    assert _facts(store, world, people) == before


@pytest.mark.parametrize("mutation", [
    {"actor_id": "resident-000"},
    {"world_id": "qa219-foreign-world"},
    {"handle": "qa219-unseen-remote-offer"},
    {"kind": "buy", "handle": "qa219-unseen-remote-offer"},
    {"origin": "resident_provider"},
])
def test_qa219_even_hash_consistent_forged_decisions_fail_closed(tmp_path, mutation):
    data, core, gateway = upgraded(tmp_path)
    store, world, people = data[:3]
    actor = people[1]
    observation = gateway.observe(world, people, actor.character_id)
    proposal = ExplicitOfflineLivelihoodFixtureV1(preference=("work",)).decide(observation)
    forged = replace(proposal, **mutation)
    forged = replace(forged, decision_id=_decision_digest(forged))
    before = _facts(store, world, people)
    with pytest.raises(ActivityBlocked):
        validate_decision(forged, observation)
    assert _facts(store, world, people) == before


def test_qa219_absent_wallet_remains_unknown_and_not_a_zero_balance(tmp_path):
    data, core, gateway = upgraded(tmp_path)
    store, world, people = data[:3]
    worker = people[1]
    from app.simulation.resident_livelihood_dispatcher_v1 import (
        build_actor_observation_v1,
    )
    before = gateway.observe(world, people, worker.character_id)
    assert before.own_wallet_minor is not None
    with store._connect() as c:
        c.execute("BEGIN")
        c.execute("DELETE FROM economic_accounts WHERE world_id=? AND "
                  "account_type='character' AND owner_id=?",
                  (world.world_id, worker.character_id))
        missing = build_actor_observation_v1(c, world, worker)
        c.rollback()  # Test-only SQL mutation never committed.
    assert missing.own_wallet_minor is None
    assert gateway.observe(world, people, worker.character_id) == before


def test_qa219_stale_cached_proposal_cannot_become_a_start(tmp_path):
    data, core, gateway = upgraded(tmp_path)
    store, world, people = data[:3]
    worker = people[1]
    old_view = gateway.observe(world, people, worker.character_id)
    old_decision = ExplicitOfflineLivelihoodFixtureV1(
        preference=("work",)).decide(old_view)
    selected = validate_decision(old_decision, old_view)
    assert selected.kind == "work"
    clock_start = world.simulation_time
    one = core.advance_to_next_boundary(boundary(world, "qa219-one-second", 1),
                                         world, people)
    assert one["elapsed_seconds"] == 1
    newer = gateway.observe(world, people, worker.character_id)
    assert newer.observation_id != old_view.observation_id
    with pytest.raises(ActivityBlocked):
        validate_decision(old_decision, newer)
    old_req = ActivityStartV1(
        world.world_id, "b:" + old_decision.decision_id.removeprefix("decision:"),
        worker.character_id, "work", clock_start, selected.duration_seconds,
        paid_work=PaidWorkTermsV1(selected.terms.contract_id, selected.handle))
    before = _facts(store, world, people)
    with pytest.raises(ActivityBlocked):
        core.start(old_req, world, people, decision=old_decision,
                   gateway_token=core._livelihood_gateway_token)
    assert _facts(store, world, people) == before
    assert world.simulation_time == clock_start + timedelta(seconds=1)


def test_qa219_explicit_refusal_stays_refusal_not_auto_work(tmp_path):
    data, core, gateway = upgraded(tmp_path)
    store, world, people = data[:3]
    worker = people[1]
    view = gateway.observe(world, people, worker.character_id)
    assert any(o.kind == "work" for o in view.opportunities)
    declined = gateway.invite(world, people, worker.character_id,
                             ExplicitOfflineLivelihoodFixtureV1(
                                 decline_actor_ids=frozenset([worker.character_id])))
    assert declined["status"] == "decline"
    with pytest.raises(ActivityBlocked):
        gateway.invite(world, people, worker.character_id,
                       ExplicitOfflineLivelihoodFixtureV1(preference=("work",)))
    with store._connect() as c:
        assert c.execute("SELECT COUNT(*) FROM core_activity_actions_v1").fetchone()[0] == 0
        assert c.execute("SELECT COUNT(*) FROM work_records").fetchone()[0] == 0
        entry = c.execute("SELECT choice,status,origin FROM core_activity_livelihood_decisions_v1 "
                          "WHERE actor_id=?", (worker.character_id,)).fetchone()
        assert tuple(entry) == ("DECLINE", "decline", "explicit_offline_fixture")


@pytest.mark.parametrize("stage", [
    "after_body_sql", "after_biology_completion_sql", "after_receipt_sql",
])
def test_qa219_atomic_buy_rollback_all_twelve_and_sql_then_real_replay(tmp_path, stage):
    """Independently compare the entire database before/after an injected crash."""
    preinstalled, _, _ = sourced_funded_world(tmp_path, capital=100, competition=True)
    data, core, gateway = upgraded(tmp_path, preinstalled_data=preinstalled)
    store, world, people = data[:3]
    worker = people[1]
    gateway.invite(world, people, worker.character_id,
                   ExplicitOfflineLivelihoodFixtureV1(preference=("work",)))
    paid = core.advance_to_next_boundary(boundary(world, "qa219-paid-shift", 1000),
                                         world, people)
    assert paid["elapsed_seconds"] == 100
    buy = gateway.invite(world, people, worker.character_id,
                         ExplicitOfflineLivelihoodFixtureV1(preference=("buy",)))
    assert buy["status"] == "active"
    initial = _facts(store, world, people)
    def inject(where):
        if where == stage:
            raise RuntimeError("qa219-injected-" + where)
    core.fault = inject
    request = boundary(world, "qa219-rollback-" + stage, 1000)
    with pytest.raises(RuntimeError, match="qa219-injected"):
        core.advance_to_next_boundary(request, world, people)
    assert _facts(store, world, people) == initial
    core.fault = None
    receipt = core.advance_to_next_boundary(request, world, people)
    assert receipt["elapsed_seconds"] == 300
    assert len(receipt["physical_receipt_ids"]) == 12
    assert receipt["completion_receipt_ids"] == ["economy:b-buy:" + buy["action_id"]]
    assert core.advance_to_next_boundary(request, world, people) == receipt
    with store._connect() as c:
        assert c.execute("SELECT COUNT(*) FROM enterprise_purchases").fetchone()[0] == 1
        assert c.execute("SELECT COUNT(*) FROM economy_b_purchase_receipts_v1").fetchone()[0] == 1
        assert c.execute("SELECT SUM(amount_minor) FROM economic_ledger_entries").fetchone()[0] == 0


def test_qa219_forged_purchase_json_must_not_launder_unpaid_flour(tmp_path):
    """A genuine paid transaction cannot be recycled as proof for an invented stack.

    Attack: keep the real sale, two ledger postings and its authentic paid
    stack unchanged; inject one unpaid personal stack and change only the
    purchase's JSON received_stack_id. No new payment or sale exists.
    """
    from app.domain.enterprise import EnterprisePurchase
    from app.domain.inventory import ResourceStack
    from app.simulation.b_livelihood_economy_v1 import (
        EconomyBLivelihoodOwnerV1, LivelihoodEconomicError,
    )

    preinstalled, _, _ = sourced_funded_world(tmp_path, capital=100, competition=True)
    data, core, gateway = upgraded(tmp_path, preinstalled_data=preinstalled)
    store, world, people = data[:3]
    worker = people[1]
    gateway.invite(world, people, worker.character_id,
                   ExplicitOfflineLivelihoodFixtureV1(preference=("work",)))
    core.advance_to_next_boundary(boundary(world, "qa219-provenance-wage", 1000),
                                  world, people)
    started = gateway.invite(world, people, worker.character_id,
                             ExplicitOfflineLivelihoodFixtureV1(preference=("buy",)))
    assert started["kind"] == "buy"
    completed = core.advance_to_next_boundary(
        boundary(world, "qa219-provenance-buy", 1000), world, people)
    assert completed["elapsed_seconds"] == 300
    with store._connect() as c:
        row = c.execute("SELECT purchase_id,purchase_json FROM enterprise_purchases "
                        "WHERE world_id=?", (world.world_id,)).fetchone()
        assert row is not None
        paid = EnterprisePurchase.model_validate_json(row["purchase_json"])
        actual_stock = c.execute(
            "SELECT stack_id FROM resource_stacks WHERE stack_id=?",
            (paid.received_stack_id,)).fetchone()
        assert actual_stock is not None
        fake = ResourceStack(
            world_id=world.world_id, location_id=worker.body.location_id,
            resource_type="flour", name="UNPAID QA219 SOURCE", quantity=1,
            unit="units", owner_character_id=worker.character_id,
            is_carried=True, created_at=world.simulation_time,
            updated_at=world.simulation_time)
        c.execute("""INSERT INTO resource_stacks
            (stack_id,world_id,location_id,owner_character_id,is_carried,
             resource_type,quantity,stack_json) VALUES(?,?,?,?,?,?,?,?)""",
            (fake.stack_id, fake.world_id, fake.location_id,
             fake.owner_character_id, 1, fake.resource_type, fake.quantity,
             fake.model_dump_json()))
        modified = paid.model_copy(update={"received_stack_id": fake.stack_id})
        c.execute("UPDATE enterprise_purchases SET purchase_json=? WHERE purchase_id=?",
                  (modified.model_dump_json(), paid.purchase_id))
        assert c.execute("SELECT COUNT(*) FROM enterprise_purchases").fetchone()[0] == 1
        assert c.execute("SELECT COUNT(*) FROM economy_b_purchase_receipts_v1").fetchone()[0] == 1
        assert c.execute("SELECT SUM(amount_minor) FROM economic_ledger_entries").fetchone()[0] == 0
        assert c.execute("SELECT COUNT(*) FROM resource_stacks WHERE stack_id IN (?,?)",
                         (fake.stack_id, paid.received_stack_id)).fetchone()[0] == 2

    # The immutable Core purchase receipt still names the *real* paid stack.
    # Economy must reject the substituted JSON, not authorize fake food from
    # an unrelated authentic cash payment.
    with store._connect() as c:
        c.execute("BEGIN")
        with pytest.raises(LivelihoodEconomicError):
            EconomyBLivelihoodOwnerV1(store)._paid_food_source(
                c, world, worker, fake.stack_id)
        c.rollback()

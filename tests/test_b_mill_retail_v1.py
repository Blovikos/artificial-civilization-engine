"""Bounded engineering regressions. No D30/D90 study in pytest."""
from datetime import timedelta
from types import SimpleNamespace

import pytest

from app.experiments.b_livelihood_days_v1 import open_b_livelihood_world_v1
from app.experiments.b_mill_retail_v1 import _post_batches, _preferences, _step
from app.simulation.causal_time import V3_START_UTC
from app.simulation.core_b_physical_effect_v2 import enroll_b_physical_effect_v2
from app.simulation.resident_activity_lifecycle import ActivityBoundaryV1


def test_private_reserve_budget_and_horizon():
    buy = SimpleNamespace(kind="buy", duration_seconds=300,
                          public_terms=(("price_minor", "50"), ("currency", "RUB")))
    eat = SimpleNamespace(kind="eat", duration_seconds=1800)
    view = SimpleNamespace(own_hunger=0, own_paid_food_stack_ids=(),
                           own_wallet_minor=(("RUB", 49),), opportunities=(buy,))
    assert _preferences(view, 300) == ()
    view.own_wallet_minor = (("RUB", 50),)
    assert _preferences(view, 299) == ()
    assert _preferences(view, 300) == ("buy",)
    view.own_paid_food_stack_ids = ("paid",)
    view.opportunities = (buy, eat)
    assert _preferences(view, 1800) == ()
    view.own_hunger = 0.6
    assert _preferences(view, 1799) == ()
    assert _preferences(view, 1800) == ("eat",)


def _counts(store):
    with store._connect() as c:
        return tuple(c.execute(sql).fetchone()[0] for sql in (
            "SELECT count(*) FROM enterprise_offers WHERE idempotency_key LIKE 'retail-v1:%'",
            "SELECT count(*) FROM enterprise_purchases",
            "SELECT count(*) FROM economy_b_eat_debits_v1",
            "SELECT count(*) FROM core_activity_paid_receipts_v1",
            "SELECT sum(amount_minor) FROM economic_ledger_entries",
        ))


@pytest.mark.parametrize("arm", ["listed", "withheld"])
def test_paid_retail_chain(tmp_path, arm):
    state = open_b_livelihood_world_v1(tmp_path / "retail.db", days=30, retail_arm=arm)
    store, world, people, core = state
    enroll_b_physical_effect_v2(core, world, people)
    target = V3_START_UTC + timedelta(days=30)
    _post_batches(store, world)
    assert _counts(store) == (0, 0, 0, 0, 0)
    for seconds in (100, 200, 100):
        assert _step(*state, target)["elapsed_seconds"] == seconds
    assert _counts(store) == (0, 12, 0, 6, 0)
    _post_batches(store, world)
    _post_batches(store, store.load_world(world.world_id))
    listed = 6 if arm == "listed" else 0
    assert _counts(store) == (listed, 12, 0, 6, 0)
    core.advance_to_next_boundary(ActivityBoundaryV1(
        world.world_id, "wait-for-hunger", world.simulation_time, world.simulation_tick,
        V3_START_UTC + timedelta(hours=19)), world, people)
    assert _step(*state, target)["elapsed_seconds"] == 1800
    assert _counts(store) == (listed, 12, 12, 6, 0)
    assert all(p.body.hunger < 0.1 for p in people)
    _step(*state, target)
    assert _counts(store) == (listed, 12 + 2 * listed, 12, 6, 0)
    while world.simulation_time < V3_START_UTC + timedelta(hours=44):
        _step(*state, target)
    assert _counts(store)[2] == 12 + 2 * listed
    assert _counts(store)[-1] == 0
    assert all((p.body.hunger < 0.5) == (arm == "listed") for p in people)

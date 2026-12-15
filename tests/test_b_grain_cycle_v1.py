"""Bounded integration. No D30/D90 outcome or autonomous behavior claim."""
from datetime import timedelta
import json

import pytest

from app.experiments.b_grain_cycle_v1 import grow_at_midnight, WATER_ML
from app.experiments.b_livelihood_days_v1 import open_b_livelihood_world_v1
from app.experiments.b_mill_retail_v1 import _step
from app.simulation.causal_time import V3_START_UTC
from app.simulation.core_b_physical_effect_v2 import enroll_b_physical_effect_v2
from app.simulation.renewable_resources import RenewableResourceEngine


def test_reject_unlisted_cycle(tmp_path):
    with pytest.raises(ValueError, match="requires listed"):
        open_b_livelihood_world_v1(tmp_path / "invalid", days=30, grain_cycle="renewing")


@pytest.mark.parametrize("arm,days", [("finite", 2), ("renewing", 9)])
def test_paid_replenishment(tmp_path, arm, days):
    state = open_b_livelihood_world_v1(
        tmp_path / "cycle.db", days=30, retail_arm="listed", grain_cycle=arm)
    store, world, people, core = state
    enroll_b_physical_effect_v2(core, world, people)
    end = V3_START_UTC + timedelta(days=days)
    while world.simulation_time < end:
        if world.simulation_time == V3_START_UTC + timedelta(days=1):
            grow_at_midnight(*state)
            grow_at_midnight(*state)
        _step(*state, V3_START_UTC + timedelta(days=30))
    assert world.simulation_time == end
    with store._connect() as c:
        def scalar(sql):
            return c.execute(sql).fetchone()[0]

        sources = [r[0] for r in c.execute("SELECT source_id FROM renewable_sources")]
        assert len(sources) == 24
        assert scalar("SELECT COUNT(*) FROM renewable_regeneration") == days * 24
        assert scalar("SELECT COUNT(*) FROM core_activity_day_snapshots_v1") == days * 12
        assert scalar("SELECT SUM(amount_minor) FROM economic_ledger_entries") == 0
        harvests = scalar("SELECT COUNT(*) FROM renewable_harvests")
        assert scalar("SELECT COUNT(*) FROM economy_b_harvest_receipts_v1") == harvests
        assert scalar("SELECT SUM(amount_minor) FROM harvest_service_payments_v1") == 20 * harvests
        batches = scalar("SELECT COUNT(*) FROM organization_production_costs")
        assert scalar("SELECT COUNT(*) FROM core_activity_paid_receipts_v1") == batches
        grain = scalar("""SELECT coalesce(sum(quantity),0) FROM organization_resources
                           WHERE resource_type='grain'""")
        assert 60 + harvests == 10 * batches + grain
        consumed = {r[0] for r in c.execute("SELECT stack_id FROM economy_b_eat_debits_v1")}
        repeated = {json.loads(r[0])["received_stack_id"] for r in c.execute("""
            SELECT p.purchase_json FROM enterprise_purchases p
            JOIN enterprise_offers e ON p.offer_id=e.offer_id
            JOIN organization_production_costs cost ON e.stack_id=cost.output_stack_id
            JOIN organization_production_orders o ON cost.order_id=o.order_id
            WHERE o.idempotency_key LIKE 'repeat-after:%'""")}
    resources = RenewableResourceEngine(store)
    assert sum(resources.audit_source(s)["harvested_quantity"] for s in sources) == harvests
    assert all(0 < obj.properties["water_quantity_ml"] < WATER_ML
               for obj in world.objects.values() if "water_quantity_ml" in obj.properties)
    if arm == "finite":
        assert harvests == 24 and batches == 6 and not repeated
    else:
        assert harvests >= 60 and batches >= 12
        assert repeated & consumed


def test_deadline_must_not_substitute_buy_or_eat_for_sleep():
    from types import SimpleNamespace
    from app.experiments.b_grain_cycle_v1 import cycle_preferences

    for kind, seconds in (("buy", 300), ("eat", 1800)):
        view = SimpleNamespace(own_thirst=0.1, own_energy=0.2, own_hunger=1.0,
                               opportunities=(SimpleNamespace(kind=kind, duration_seconds=seconds),
                                              SimpleNamespace(kind="sleep", duration_seconds=7200)))
        head = V3_START_UTC + timedelta(hours=23)
        assert cycle_preferences(view, 3600, head, False, (kind,)) == ()
        assert cycle_preferences(view, 7200, head, False, (kind,)) == ("sleep",)
        view.own_energy = 0.9
        assert cycle_preferences(view, seconds, head, False, (kind,)) == (kind,)

from types import SimpleNamespace

import pytest

from app.experiments.b_livelihood_days_v1 import open_b_livelihood_world_v1
from app.experiments.b_grain_cycle_v1 import mill_decisions
from app.experiments.b_mill_retail_v1 import _step
from app.simulation.core_b_physical_effect_v2 import enroll_b_physical_effect_v2
from datetime import timedelta


@pytest.mark.parametrize("fee", [True, 0, 21, 101])
def test_bad_fee_before_opening(tmp_path, fee):
    db = tmp_path / "invalid"
    with pytest.raises(ValueError, match="Access pair"):
        open_b_livelihood_world_v1(db, days=30, retail_arm="listed",
                                   grain_cycle="renewing", fee_arm=fee)
    assert not db.exists()


@pytest.mark.parametrize("fee", [20, 100])
def test_service_terms_and_replay_guard(tmp_path, fee):
    state = open_b_livelihood_world_v1(tmp_path / "access", days=30, retail_arm="listed",
                                      grain_cycle="renewing", fee_arm=fee)
    store, world, people, core = state
    enroll_b_physical_effect_v2(core, world, people)
    _step(*state, world.simulation_time + timedelta(days=30))
    with store._connect() as c:
        rows = c.execute("""SELECT balance_minor FROM economic_accounts
            WHERE account_type='character' ORDER BY owner_id""").fetchall()
    assert [r[0] for r in rows] == [100 + fee] * 6 + [200] * 6
    wrong = SimpleNamespace(completion=SimpleNamespace(manager_fee_minor=120 - fee))
    with pytest.raises(ValueError, match="Changed manager"):
        mill_decisions(store, world, people, wrong)


def test_eat_receipt_accepts_only_equivalent_utc_spellings():
    from app.experiments.b_economic_truth_report_v1 import _same_economic_receipt
    debit = dict(completed_at="2026-01-01T10:15:00+00:00", purchase_id="p", consumed_units=1)
    trusted = dict(debit, completed_at="2026-01-01T10:15:00Z")
    assert _same_economic_receipt("eat", trusted, debit)
    assert not _same_economic_receipt("buy", trusted, debit)
    for change in (dict(completed_at="2026-01-01T10:15:01Z"),
                   dict(completed_at="2026-01-01T11:15:00+01:00"),
                   dict(purchase_id="other"), dict(consumed_units=True), dict(extra=1)):
        assert not _same_economic_receipt("eat", dict(trusted, **change), debit)

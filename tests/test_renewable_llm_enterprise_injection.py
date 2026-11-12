"""Real economy accepts only bounded actor-local enterprise decision proposals."""
import json

import pytest

from app.domain.enterprise import EnterpriseDecision
from app.experiments.renewable_economy import renewable_trial


class _RecordingFirmProvider:
    def __init__(self):
        self.calls = 0
        self.total_tokens = 0
        self.requests = []

    def decide(self, request):
        self.calls += 1
        self.requests.append(request.model_dump(mode="json"))
        return EnterpriseDecision(action="no_action", rationale="No safe trade proposed.")


def test_injected_provider_receives_private_manager_view_not_global_world(tmp_path):
    provider = _RecordingFirmProvider()
    report = renewable_trial(output=tmp_path/"external",
        adaptive=True, days=2, seed=77, enterprise_provider=provider)
    assert provider.calls > 0
    assert report["enterprise_provider_mode"] == "injected"
    assert report["enterprise_provider_calls"] == provider.calls
    assert report["enterprise_provider_tokens"] == 0
    assert report["money_conserved"]
    assert all(bridge["reconciles"] for bridge in report["enterprise_cash_bridges"])
    for request in provider.requests:
        assert "treasury_balance_minor" in request
        assert "local_demand" in request
        assert "wallet_minor" not in json.dumps(request)
        assert "private_memory" not in json.dumps(request)
        assert "world_state" not in request
    assert json.loads((tmp_path/"external"/"renewable-report.json").read_text(
        encoding="utf-8"))["enterprise_provider_mode"] == "injected"


def test_default_enterprise_decisions_remain_offline(tmp_path):
    report=renewable_trial(output=tmp_path/"offline",adaptive=True,days=2,seed=77)
    assert report["enterprise_provider_mode"]=="deterministic"
    assert report["enterprise_provider_calls"]==0


@pytest.mark.parametrize("provider", [object(), True, 42])
def test_invalid_enterprise_provider_rejected_before_world_creation(tmp_path, provider):
    path=tmp_path/"invalid"
    with pytest.raises(ValueError,match="provider"):
        renewable_trial(output=path,adaptive=True,enterprise_provider=provider)
    assert not path.exists()


def test_nonadaptive_external_provider_requires_explicit_opt_in(tmp_path):
    path=tmp_path/"nonadaptive"
    with pytest.raises(ValueError,match="adaptive"):
        renewable_trial(output=path,enterprise_provider=_RecordingFirmProvider())
    assert not path.exists()

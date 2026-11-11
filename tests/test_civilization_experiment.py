"""OpenRouter integration uses fake SDK; CI never calls or needs a real API key."""
from datetime import datetime, timezone
from types import SimpleNamespace
import pytest

from app.domain.enterprise import EnterpriseRequest
from app.simulation.openrouter_provider import (
    OpenRouterEnterpriseProvider, ModelBudgetExceeded, ModelProviderFailure,
)
from app.experiments.civilization import ExperimentConfig, run


def request():
    return EnterpriseRequest(
        organization_id="org-1",manager_character_id="person",
        location_id="north",simulation_time=datetime(2035,1,1,tzinfo=timezone.utc),
        currency="RUB",treasury_balance_minor=100,
        organization_status="active",resources=[],local_offers=[],
        active_orders=[],facility_ids=[],
    )


class FakeOpenRouter:
    def __init__(self):
        self.requests=[]
        self.chat=SimpleNamespace(completions=SimpleNamespace(create=self.create))

    def create(self,**kwargs):
        self.requests.append(kwargs)
        m=SimpleNamespace(content='{"action":"no_action"}',
                          reasoning_details=[{"type":"reasoning.text","text":"test reasoning"}])
        return SimpleNamespace(choices=[SimpleNamespace(message=m)],
                               usage=SimpleNamespace(total_tokens=80))


def test_openrouter_request_is_nvidia_only_and_reasoning_is_replayed_unchanged():
    client=FakeOpenRouter()
    provider=OpenRouterEnterpriseProvider(client=client,max_calls=2)
    assert provider.decide(request()).action=="no_action"
    assert provider.decide(request()).action=="no_action"
    assert provider.calls==2
    assert provider.total_tokens==160
    assert len(client.requests)==2
    assert client.requests[0]["model"]=="nvidia/nemotron-3.5-super-vl:free"
    assert client.requests[0]["extra_body"]=={
        "provider":{"only":["nvidia"],"allow_fallbacks":False},
        "reasoning":{"enabled":True,"max_tokens":512},
    }
    assert client.requests[1]["messages"][-2]["reasoning_details"]==[
        {"type":"reasoning.text","text":"test reasoning"}
    ]
    assert "reasoning_details" not in client.requests[0]["messages"][0]
    with pytest.raises(ModelBudgetExceeded):
        provider.decide(request())


def test_openrouter_refuses_placeholder_or_missing_key(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY","apishka")
    with pytest.raises(ValueError,match="real OPENROUTER_API_KEY"):
        OpenRouterEnterpriseProvider()


def test_rejected_structured_output_never_authorizes_world_mutation():
    client=FakeOpenRouter()
    def bad(**kwargs):
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(
            content='{"action":"buy","quantity":-1}',reasoning_details=None
        ))],usage=SimpleNamespace(total_tokens=10))
    client.chat.completions.create=bad
    provider=OpenRouterEnterpriseProvider(client=client,max_calls=1)
    with pytest.raises(ModelProviderFailure,match="invalid_json_decision"):
        provider.decide(request())
    assert provider.calls==1


def test_civilization_smoke_keeps_money_stock_and_restart(tmp_path):
    result=run(ExperimentConfig(seed=7,residents=6,enterprises=3,days=2,
        ticks_per_day=2),tmp_path/"world.sqlite3",tmp_path/"output")
    assert result["final"]["world_tick"]==4
    assert result["final"]["population"]==6
    assert result["final"]["total_account_balance_minor"]==result["initial"]["total_account_balance_minor"]
    assert result["final"]["stock_and_transit_units"]==result["initial"]["stock_and_transit_units"]
    assert result["provider_calls"]==0
    assert (tmp_path/"output"/"daily_metrics.csv").exists()
    assert (tmp_path/"output"/"manifest.json").exists()


def test_experiment_reports_provider_outcomes(tmp_path):
    report=run(ExperimentConfig(seed=19,residents=6,enterprises=3,days=1,
        ticks_per_day=2),tmp_path/"outcomes.sqlite3",tmp_path/"report")
    counts=report["enterprise_decision_outcomes"]
    assert 1 <= sum(counts.values()) <= 3  # only co-located authorized managers are eligible
    assert set(counts)=={"executed","no_action","rejected"}


def test_live_validation_flag_rejects_offline_simulation(tmp_path):
    with pytest.raises(RuntimeError,match="no validated model decisions"):
        run(ExperimentConfig(seed=20,residents=6,enterprises=3,days=1,
            ticks_per_day=2),tmp_path/"strict.sqlite3",tmp_path/"strict-report",
            require_llm_decisions=True)


def test_length_exhausted_response_is_classified_safely():
    client=FakeOpenRouter()
    def empty(**kwargs):
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=""),
                                     finish_reason="length")],
            usage=SimpleNamespace(total_tokens=512))
    client.chat.completions.create=empty
    provider=OpenRouterEnterpriseProvider(client=client,max_calls=1)
    with pytest.raises(ModelProviderFailure,match="output_limit_reached"):
        provider.decide(request())
    assert provider.calls==1
    assert provider.successful_responses==0


def test_provider_http_error_is_reported_without_raw_message():
    client=FakeOpenRouter()
    class Error(Exception):
        status_code=429
    def rejected(**kwargs):
        raise Error("private response material that must never be logged")
    client.chat.completions.create=rejected
    provider=OpenRouterEnterpriseProvider(client=client,max_calls=1)
    with pytest.raises(ModelProviderFailure,match="http_429") as caught:
        provider.decide(request())
    assert "private response material" not in str(caught.value)
    assert provider.calls==1

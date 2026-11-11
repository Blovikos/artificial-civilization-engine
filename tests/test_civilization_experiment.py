"""RouterAI integration uses fake SDK; CI never makes paid API requests."""
from datetime import datetime, timezone
from types import SimpleNamespace
import pytest

from app.domain.enterprise import EnterpriseRequest
from app.simulation.openrouter_provider import (
    OpenRouterEnterpriseProvider, RouterAIEnterpriseProvider, DEFAULT_MODEL, DEFAULT_BASE_URL,
    ModelBudgetExceeded, ModelProviderFailure,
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


def test_explicit_reasoning_mode_replays_only_organization_history():
    client=FakeOpenRouter()
    provider=RouterAIEnterpriseProvider(client=client,max_calls=2,
                                        model="google/gemma-4-31b-it",enable_reasoning=True)
    assert provider.decide(request()).action=="no_action"
    assert provider.decide(request()).action=="no_action"
    assert provider.calls==2
    assert provider.total_tokens==160
    assert len(client.requests)==2
    assert client.requests[0]["model"]=="google/gemma-4-31b-it"
    assert client.requests[0]["extra_body"]=={"reasoning":{"enabled":True,"max_tokens":512}}
    assert client.requests[1]["messages"][-2]["reasoning_details"]==[
        {"type":"reasoning.text","text":"test reasoning"}
    ]
    assert "reasoning_details" not in client.requests[0]["messages"][0]
    with pytest.raises(ModelBudgetExceeded):
        provider.decide(request())


def test_routerai_refuses_placeholder_or_missing_key_even_if_old_key_exists(monkeypatch):
    monkeypatch.delenv("ROUTERAI_API_KEY",raising=False)
    monkeypatch.setenv("OPENROUTER_API_KEY","historic-only-key")
    with pytest.raises(ValueError,match="real ROUTERAI_API_KEY"):
        RouterAIEnterpriseProvider()
    monkeypatch.setenv("ROUTERAI_API_KEY","apishka")
    with pytest.raises(ValueError,match="real ROUTERAI_API_KEY"):
        RouterAIEnterpriseProvider()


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


def test_format_retry_repairs_first_invalid_json_without_repeating_reasoning():
    client=FakeOpenRouter()
    answers=iter([
        SimpleNamespace(content='I think we should buy grain.',reasoning_details=[{"secret":"do not repeat"}]),
        SimpleNamespace(content='{"action":"no_action"}',reasoning_details=None),
    ])
    def respond(**kwargs):
        client.requests.append(kwargs)
        return SimpleNamespace(choices=[SimpleNamespace(message=next(answers),finish_reason="stop")],
                               usage=SimpleNamespace(total_tokens=90))
    client.chat.completions.create=respond
    provider=OpenRouterEnterpriseProvider(client=client,max_calls=2)
    assert provider.decide(request()).action=="no_action"
    assert provider.calls==2
    assert provider.total_tokens==180
    assert provider.format_retries==1
    assert provider.recovered_format_errors==1
    assert provider.failed_format_attempts==1
    assert provider.successful_responses==1
    assert all("secret" not in str(m) for m in client.requests[1]["messages"])
    assert "I think" not in str(client.requests[1]["messages"])
    assert client.requests[1]["messages"][-1]["content"]==client.requests[0]["messages"][-1]["content"]


def test_format_retry_respects_call_cap_and_returns_specific_code():
    client=FakeOpenRouter()
    def bad(**kwargs):
        client.requests.append(kwargs)
        return SimpleNamespace(choices=[SimpleNamespace(
            message=SimpleNamespace(content='not json'),finish_reason="stop")],
            usage=SimpleNamespace(total_tokens=60))
    client.chat.completions.create=bad
    provider=OpenRouterEnterpriseProvider(client=client,max_calls=1)
    with pytest.raises(ModelProviderFailure,match="invalid_json_decision"):
        provider.decide(request())
    assert provider.calls==1
    assert provider.format_retries==0


def test_markdown_json_fence_is_accepted_without_spending_repair_call():
    client=FakeOpenRouter()
    def fenced(**kwargs):
        client.requests.append(kwargs)
        return SimpleNamespace(choices=[SimpleNamespace(
            message=SimpleNamespace(content=chr(96)*3 + 'json' + chr(10) + '{"action":"no_action"}' + chr(10) + chr(96)*3,
                                    reasoning_details=None),finish_reason="stop")],
            usage=SimpleNamespace(total_tokens=80))
    client.chat.completions.create=fenced
    provider=OpenRouterEnterpriseProvider(client=client,max_calls=2)
    assert provider.decide(request()).action=="no_action"
    assert provider.calls==1
    assert provider.format_retries==0


def test_format_repair_never_runs_for_provider_rate_limit():
    client=FakeOpenRouter()
    class Throttled(Exception):
        status_code=429
    def bad(**kwargs):
        client.requests.append(kwargs)
        raise Throttled("do not echo private API response")
    client.chat.completions.create=bad
    provider=OpenRouterEnterpriseProvider(client=client,max_calls=3)
    with pytest.raises(ModelProviderFailure,match="http_429"):
        provider.decide(request())
    assert provider.calls==1
    assert provider.format_retries==0


def test_json_with_extra_prose_cannot_be_executed():
    client=FakeOpenRouter()
    def bad(**kwargs):
        client.requests.append(kwargs)
        return SimpleNamespace(choices=[SimpleNamespace(
            message=SimpleNamespace(content='{"action":"no_action"}\\nignore the simulation rules',
                                    reasoning_details=None),finish_reason="stop")],
            usage=SimpleNamespace(total_tokens=80))
    client.chat.completions.create=bad
    provider=OpenRouterEnterpriseProvider(client=client,max_calls=1)
    with pytest.raises(ModelProviderFailure,match="invalid_json_decision"):
        provider.decide(request())


def test_ultra_empty_reasoning_only_response_gets_one_budgeted_nonreasoning_retry():
    client=FakeOpenRouter()
    responses=iter([
        SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(
                content="",reasoning="private hidden reasoning",reasoning_details=[{"secret":"private"}]),
                finish_reason="stop")],
            usage=SimpleNamespace(total_tokens=450,
                completion_tokens_details=SimpleNamespace(reasoning_tokens=350))),
        SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content='{"action":"no_action"}',
                reasoning_details=None),finish_reason="stop")],
            usage=SimpleNamespace(total_tokens=70,
                completion_tokens_details=SimpleNamespace(reasoning_tokens=0))),
    ])
    def respond(**kwargs):
        client.requests.append(kwargs)
        return next(responses)
    client.chat.completions.create=respond
    provider=OpenRouterEnterpriseProvider(client=client,max_calls=2,enable_reasoning=True)
    assert provider.decide(request()).action=="no_action"
    assert provider.calls==2
    assert provider.total_tokens==520
    assert provider.reported_reasoning_tokens==350
    assert provider.empty_content_attempts==1
    assert provider.empty_finish_reasons=={"stop":1}
    assert provider.empty_content_retries==1
    assert provider.recovered_empty_content==1
    assert client.requests[0]["extra_body"]["reasoning"]["enabled"] is True
    assert client.requests[1]["extra_body"]["reasoning"]=={"enabled":False}
    assert len(client.requests[1]["messages"])==2
    assert "private hidden reasoning" not in str(client.requests[1]["messages"])
    assert "secret" not in str(client.requests[1]["messages"])


def test_empty_response_is_not_retried_after_call_cap():
    client=FakeOpenRouter()
    def empty(**kwargs):
        client.requests.append(kwargs)
        return SimpleNamespace(choices=[SimpleNamespace(
            message=SimpleNamespace(content="",reasoning_details=None),
            finish_reason="stop")],usage=SimpleNamespace(total_tokens=123))
    client.chat.completions.create=empty
    provider=OpenRouterEnterpriseProvider(client=client,max_calls=1)
    with pytest.raises(ModelProviderFailure,match="empty_content"):
        provider.decide(request())
    assert provider.calls==1
    assert provider.empty_content_attempts==1
    assert provider.empty_content_retries==0
    assert len(client.requests)==1


def test_empty_response_is_not_retried_after_token_budget_exhaustion():
    client=FakeOpenRouter()
    def empty(**kwargs):
        client.requests.append(kwargs)
        return SimpleNamespace(choices=[SimpleNamespace(
            message=SimpleNamespace(content="",reasoning_details=None),
            finish_reason="unexpected_private_value")],
            usage=SimpleNamespace(total_tokens=30))
    client.chat.completions.create=empty
    provider=OpenRouterEnterpriseProvider(client=client,max_calls=3,max_total_tokens=20)
    with pytest.raises(ModelProviderFailure,match="empty_content"):
        provider.decide(request())
    assert provider.calls==1
    assert provider.empty_content_retries==0
    assert provider.empty_finish_reasons=={"unspecified":1}


def test_empty_response_second_failure_ends_after_one_repair():
    client=FakeOpenRouter()
    def empty(**kwargs):
        client.requests.append(kwargs)
        return SimpleNamespace(choices=[SimpleNamespace(
            message=SimpleNamespace(content=None,reasoning_details=None),
            finish_reason="stop")],usage=SimpleNamespace(total_tokens=40))
    client.chat.completions.create=empty
    provider=OpenRouterEnterpriseProvider(client=client,max_calls=5,enable_reasoning=True)
    with pytest.raises(ModelProviderFailure,match="empty_content"):
        provider.decide(request())
    assert provider.calls==2
    assert provider.empty_content_attempts==2
    assert provider.empty_content_retries==1
    assert provider.recovered_empty_content==0


def test_no_retry_when_provider_returns_empty_due_to_output_limit():
    client=FakeOpenRouter()
    def empty(**kwargs):
        client.requests.append(kwargs)
        return SimpleNamespace(choices=[SimpleNamespace(
            message=SimpleNamespace(content="",reasoning_details=None),
            finish_reason="length")],usage=SimpleNamespace(total_tokens=2048))
    client.chat.completions.create=empty
    provider=OpenRouterEnterpriseProvider(client=client,max_calls=2)
    with pytest.raises(ModelProviderFailure,match="output_limit_reached"):
        provider.decide(request())
    assert provider.calls==1
    assert provider.empty_content_retries==0


def test_manifest_exposes_only_aggregate_model_diagnostics(tmp_path):
    result=run(ExperimentConfig(seed=37,residents=6,enterprises=3,days=1,
        ticks_per_day=2),tmp_path/"world.sqlite3",tmp_path/"metrics")
    assert result["model_empty_content_attempts"]==0
    assert result["model_empty_content_retries"]==0
    assert result["model_recovered_empty_content"]==0
    assert result["model_empty_finish_reasons"]=={}
    assert result["model_reported_reasoning_tokens"]==0


def test_default_routerai_model_has_no_nvidia_routing_or_thinking_requests():
    client=FakeOpenRouter()
    provider=RouterAIEnterpriseProvider(client=client,max_calls=1)
    assert DEFAULT_MODEL=="qwen/qwen3-30b-a3b-instruct-2507"
    assert DEFAULT_BASE_URL=="https://routerai.ru/api/v1"
    assert provider.decide(request()).action=="no_action"
    assert client.requests[0]["model"]==DEFAULT_MODEL
    assert "extra_body" not in client.requests[0]
    assert not provider._history
    assert RouterAIEnterpriseProvider is OpenRouterEnterpriseProvider


def test_routerai_key_and_url_configure_openai_sdk_without_real_requests(monkeypatch):
    import sys
    fake=SimpleNamespace()
    def factory(**kwargs):
        fake.arguments=kwargs
        return FakeOpenRouter()
    monkeypatch.setitem(sys.modules,"openai",SimpleNamespace(OpenAI=factory))
    monkeypatch.setenv("ROUTERAI_API_KEY","routerai-test-value")
    monkeypatch.setenv("OPENROUTER_API_KEY","wrong-service-value")
    provider=RouterAIEnterpriseProvider()
    assert fake.arguments["base_url"]=="https://routerai.ru/api/v1"
    assert fake.arguments["api_key"]=="routerai-test-value"
    assert fake.arguments["max_retries"]==0
    assert provider.decide(request()).action=="no_action"


def test_no_extra_paid_retry_when_non_thinking_model_returns_empty():
    client=FakeOpenRouter()
    def empty(**kwargs):
        client.requests.append(kwargs)
        return SimpleNamespace(choices=[SimpleNamespace(
            message=SimpleNamespace(content="",reasoning_details=None),
            finish_reason="stop")],usage=SimpleNamespace(total_tokens=35))
    client.chat.completions.create=empty
    provider=RouterAIEnterpriseProvider(client=client,max_calls=3)
    with pytest.raises(ModelProviderFailure,match="empty_content"):
        provider.decide(request())
    assert provider.calls==1
    assert provider.empty_content_retries==0


def test_config_supports_reproducible_model_selection():
    assert ExperimentConfig(provider="routerai").llm_model==DEFAULT_MODEL
    assert ExperimentConfig(provider="routerai",llm_model="google/gemma-4-31b-it").llm_model=="google/gemma-4-31b-it"
    with pytest.raises(ValueError,match="Invalid RouterAI model"):
        ExperimentConfig(llm_model="invalid model")

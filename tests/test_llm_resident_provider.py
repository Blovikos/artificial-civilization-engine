"""LLM resident choices are per-actor, budgeted and never world authority."""
import json
from types import SimpleNamespace

import pytest

from app.experiments.renewable_economy import renewable_trial
from app.simulation.autonomous_households import (
    HouseholdChoice, HouseholdRequest, NeedsBasedHouseholdProvider,
)
from app.simulation.daily_personal_recovery import (
    FatigueRecoveryProvider, RecoveryChoice, RecoveryRequest,
)
from app.simulation.individual_economic_agency import (
    HarvestChoice, HarvestOpportunity, NeedsAwareHarvestProvider,
    NeedsAwareWorkProvider, WorkChoice, WorkOpportunity,
)
from app.simulation.llm_resident_provider import RouterAIResidentProvider
from app.simulation.openrouter_provider import ModelBudgetExceeded


class _ScriptedTransport:
    def __init__(self, responses):
        self.responses=list(responses)
        self.calls=0
        self.total_tokens=0
        self.sent=[]

    def _request(self, messages, *, reasoning_enabled=False):
        assert not reasoning_enabled
        self.sent.append(messages)
        self.calls+=1
        outcome=self.responses.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return SimpleNamespace(content=outcome)


def _work(actor="resident-007", *, energy=0.9, hunger=0.2):
    return WorkOpportunity(
        actor_id=actor, location_id="north", workplace_location_id="north",
        contract_id="local-contract", wage_minor=100, wallet_minor=20,
        hunger=hunger, energy=energy, initiative=0.9,
        paid_duration_seconds=100,
    )


def _harvest():
    return HarvestOpportunity(
        actor_id="manager-007", source_id="visible-source", location_id="north",
        facility_id="local-shop", organization_id="local-firm",
        resource_type="grain", available_quantity=2, own_local_quantity=0,
        hunger=0.2, energy=0.8, initiative=0.8,
    )


def _household(actor="resident-007"):
    return HouseholdRequest(
        character_id=actor, location_id="north", day=1, hunger=0.8,
        wallet_minor=100, owned_paid_flour=0, offers=[],
    )


def _recovery():
    return RecoveryRequest(
        actor_id="resident-007", location_id="north", energy=0.3,
        hunger=0.3, health=0.9, local_day=1, visible_public_food_ids=[],
    )


def test_model_proposals_are_typed_and_never_share_other_actor_prompt_history():
    transport=_ScriptedTransport([
        '{"action":"work","reason":"Need wages."}',
        '{"action":"decline","reason":"Prefer rest."}',
        '{"quantity":2,"reason":"Visible grain."}',
        '{"action":"sleep"}',
    ])
    policy=RouterAIResidentProvider(transport=transport)
    assert policy.decide(_work("resident-001")) == WorkChoice(action="work",reason="Need wages.")
    assert policy.decide(_work("resident-002")) == WorkChoice(action="decline",reason="Prefer rest.")
    assert policy.decide(_harvest()) == HarvestChoice(quantity=2,reason="Visible grain.")
    assert policy.decide(_recovery()) == RecoveryChoice(action="sleep")
    assert policy.calls==4
    assert dict(policy.accepted)=={"work":2,"harvest":1,"recovery":1}
    assert all(len(messages)==2 for messages in transport.sent)
    for messages in transport.sent:
        assert messages[0]["role"]=="system"
        assert messages[1]["role"]=="user"
        context=json.loads(messages[1]["content"])
        assert set(context)=={"opportunity","own_observation"}
        assert "world_state" not in messages[1]["content"]
        assert "other_wallets" not in messages[1]["content"]
        assert "organization_treasury" not in messages[1]["content"]
        assert not any(m["role"]=="assistant" for m in messages)
    assert "resident-002" not in transport.sent[0][1]["content"]
    assert "resident-001" not in transport.sent[1][1]["content"]


@pytest.mark.parametrize("proposal,observation,expected_type", [
    ('{"action":"buy","offer_id":"hallucinated"}', _household(), HouseholdChoice),
    ('{"action":"eat"}', _household(), HouseholdChoice),
    ('{"quantity":9}', _harvest(), HarvestChoice),
    ('{"action":"eat","object_id":"unseen"}', _recovery(), RecoveryChoice),
    ('{"action":"work"}', _work(energy=0.1), WorkChoice),
    ('{"action":"work","secret_admin":true}', _work(), WorkChoice),
    ('not-json', _work(), WorkChoice),
])
def test_untrusted_resident_model_proposals_fall_back_to_existing_safe_policy(
    proposal, observation, expected_type,
):
    transport=_ScriptedTransport([proposal])
    policy=RouterAIResidentProvider(transport=transport)
    result=policy.decide(observation)
    assert isinstance(result,expected_type)
    assert result=={
        HouseholdRequest:NeedsBasedHouseholdProvider,
        HarvestOpportunity:NeedsAwareHarvestProvider,
        WorkOpportunity:NeedsAwareWorkProvider,
        RecoveryRequest:FatigueRecoveryProvider,
    }[type(observation)]().decide(observation)
    assert sum(policy.fallbacks.values())==1
    assert not policy.accepted


def test_exhausted_budget_uses_private_fallback_without_repeat_transport_call():
    transport=_ScriptedTransport([ModelBudgetExceeded("call limit")])
    policy=RouterAIResidentProvider(transport=transport)
    choice=policy.decide(_household())
    assert choice.action=="no_action"
    assert policy.calls==1
    assert policy.fallbacks["household"]==1


def test_unsupported_request_is_not_sent_to_provider():
    transport=_ScriptedTransport(['{"action":"no_action"}'])
    policy=RouterAIResidentProvider(transport=transport)
    with pytest.raises(TypeError,match="Unsupported"):
        policy.decide({"actor_id":"not-a-real-context"})
    assert transport.calls==0


class _ResidentRecorder:
    def __init__(self):
        self.kinds=set()
        self.calls=0
        self.total_tokens=0

    def decide(self, request):
        self.kinds.add(type(request).__name__)
        return {
            WorkOpportunity:NeedsAwareWorkProvider,
            HarvestOpportunity:NeedsAwareHarvestProvider,
            HouseholdRequest:NeedsBasedHouseholdProvider,
            RecoveryRequest:FatigueRecoveryProvider,
        }[type(request)]().decide(request)


def test_real_wage_food_ecology_and_recovery_injected_resident_policies(tmp_path):
    provider=_ResidentRecorder()
    path=tmp_path/"personal"
    result=renewable_trial(
        output=path, adaptive=True, seed=77, days=2,
        regeneration_per_day=1,
        individual_households=True, individual_work_and_harvest=True,
        individual_recovery=True, sequential_care=True,
        paid_morning_care=True, paid_food_world_time=True,
        initial_fatigue=True, finite_community_food=True,
        community_meals_per_location=0,
        coordinated_labor_market=True, resident_provider=provider,
    )
    assert {"WorkOpportunity","HarvestOpportunity","HouseholdRequest",
            "RecoveryRequest"}.issubset(provider.kinds)
    assert result["resident_provider_mode"]=="injected"
    assert result["resident_provider_calls"]==0
    assert result["resident_provider_tokens"]==0
    assert result["money_conserved"]
    assert result["funding_during_run_minor"]==0
    assert all(b["reconciles"] for b in result["enterprise_cash_bridges"])
    assert sum(result["opening_public_provisions"].values())==0
    assert json.loads((path/"renewable-report.json").read_text(
        encoding="utf-8"))["resident_provider_mode"]=="injected"


@pytest.mark.parametrize("flags", [
    {},
    {"individual_work_and_harvest":True},
    {"individual_work_and_harvest":True,"individual_households":True},
    {"individual_work_and_harvest":True,"individual_households":True,
     "individual_recovery":True,"household_food_reserve_days":1},
])
def test_incompatible_resident_modes_rejected_before_outputs(tmp_path,flags):
    path=tmp_path/"reject"
    with pytest.raises(ValueError,match="Resident provider"):
        renewable_trial(output=path,resident_provider=_ResidentRecorder(),**flags)
    assert not path.exists()

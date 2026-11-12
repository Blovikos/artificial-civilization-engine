"""Offline paired-model benchmark: exact contexts, independent transactions and caps."""
import json

import pytest

from app.domain.enterprise import EnterpriseDecision
from app.experiments.paired_enterprise_models import CASES, compare


class FakeDecisionProvider:
    def __init__(self,model,*,action="no_action"):
        self.model=model
        self.action=action
        self.calls=0
        self.total_tokens=0
        self.successful_responses=0
        self.observations=[]

    def decide(self,request):
        # This is only a fake SDK-free model, not an authoritative executor.
        self.calls+=1
        self.total_tokens+=65
        self.successful_responses+=1
        self.observations.append(request.model_dump(mode="json"))
        if self.action=="list":
            stock=request.resources[0]
            return EnterpriseDecision(action="list",stack_id=stock["stack_id"],
                                      quantity=1,unit_price_minor=50)
        return EnterpriseDecision(action="no_action")


def test_paired_cases_use_identical_real_actor_local_observations(tmp_path):
    instances={}
    def factory(model):
        obj=FakeDecisionProvider(model)
        instances[model]=obj
        return obj
    report=compare(output=tmp_path/"paired",seed=77,
                   models=("fake/qwen","fake/gemma"),provider_factory=factory)
    assert report["cases"]==list(CASES)
    assert len(report["results"])==len(CASES)*2
    for name in CASES:
        rows=[x for x in report["results"] if x["case"]==name]
        assert len(rows)==2
        assert rows[0]["observation_sha256"]==rows[1]["observation_sha256"]
        assert all(row["status"]=="no_action" and row["attempted_calls"]==1 for row in rows)
    assert report["by_model"]["fake/qwen"]["reported_tokens"]==len(CASES)*65
    for idx in range(len(CASES)):
        assert instances["fake/qwen"].observations[idx]==instances["fake/gemma"].observations[idx]
        d=instances["fake/qwen"].observations[idx]
        assert set(d)=={"organization_id","manager_character_id","location_id",
                        "simulation_time","currency","treasury_balance_minor",
                        "organization_status","resources","local_offers",
                        "active_orders","facility_ids","local_demand","owned_active_offers",
                        "own_debt_exposure","own_production_continuity"}
        assert "lender_treasury_balance_minor" not in json.dumps(d["own_debt_exposure"])
        assert d["own_debt_exposure"].get("total_unpaid_minor",0)>=0
        assert "private_memories" not in json.dumps(d)
    assert (tmp_path/"paired"/"comparison.json").exists()
    serialized=(tmp_path/"paired"/"comparison.json").read_text()
    assert "resident-" not in serialized
    assert '"organization_id"' not in serialized


def test_paired_real_engine_executes_actions_in_separate_clones(tmp_path):
    def factory(model):
        return FakeDecisionProvider(model,action="list")
    report=compare(output=tmp_path/"lists",models=("fake/a","fake/b"),
                   provider_factory=factory)
    for model in ("fake/a","fake/b"):
        assert report["by_model"][model]["attempted_calls"]==5
        assert report["by_model"][model]["status_counts"]=={"executed":5}
        assert report["by_model"][model]["new_offers"]==5
        assert report["by_model"][model]["new_purchases"]==0
    assert all(x["owned_stock_delta"]==0 for x in report["results"])


def test_paired_benchmark_refuses_reuse_and_invalid_model_ids(tmp_path):
    with pytest.raises(ValueError,match="two distinct"):
        compare(output=tmp_path/"invalid",models=("same/model","same/model"))
    compare(output=tmp_path/"once",models=("fake/a","fake/b"),
            provider_factory=FakeDecisionProvider)
    with pytest.raises(FileExistsError,match="Refusing to overwrite"):
        compare(output=tmp_path/"once",models=("fake/a","fake/b"),
                provider_factory=FakeDecisionProvider)

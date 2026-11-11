"""Paired model evaluation on identical, actor-bounded enterprise observations.

Each trial uses a byte-for-byte logical SQLite snapshot of one real ACE economy.
Models do not see each other's choices or intermediate world state; all
proposals are executed by the production EnterpriseEngine on independent copies.
Only sanitized aggregate outcomes are persisted and printed.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import time
from collections import Counter
from pathlib import Path
from typing import Callable

from app.domain.enterprise import EnterpriseDecision, EnterpriseRequest
from app.experiments.civilization import ExperimentConfig, audit, initialize
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.enterprise import EnterpriseEngine
from app.simulation.openrouter_provider import (
    ModelBudgetExceeded, ModelProviderFailure, RouterAIEnterpriseProvider,
)
from app.simulation.organizations import OrganizationEngine


MODELS = (
    "qwen/qwen3-30b-a3b-instruct-2507",
    "google/gemma-4-31b-it",
)
CASES = (
    "grain_surplus",
    "ore_surplus",
    "affordable_grain",
    "affordable_ore",
    "overpriced_grain",
)


def _clone_db(source: Path, destination: Path) -> None:
    if destination.exists():
        raise FileExistsError(f"Refusing to overwrite experiment snapshot: {destination}")
    # Backup API makes a consistent independent database, including any
    # committed transactions in a WAL if a backend ever changes its journal mode.
    with sqlite3.connect(source) as origin, sqlite3.connect(destination) as out:
        origin.backup(out)


def _observation_digest(request: EnterpriseRequest) -> str:
    encoded=json.dumps(request.model_dump(mode="json"),sort_keys=True,
                       ensure_ascii=False,separators=(",",":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


class _Capture:
    def __init__(self, wrapped=None):
        self.wrapped=wrapped
        self.observation_digest=None
        self.action=None

    def decide(self, request: EnterpriseRequest) -> EnterpriseDecision:
        self.observation_digest=_observation_digest(request)
        decision=(self.wrapped.decide(request) if self.wrapped is not None
                  else EnterpriseDecision(action="no_action"))
        self.action=decision.action
        return decision


def _build_case(root: Path, name: str, *, seed: int) -> tuple[Path, str, str, str, str]:
    if name not in CASES:
        raise ValueError("Unknown case.")
    source=root/f"{name}-source.sqlite3"
    if source.exists():
        raise FileExistsError(f"Refusing to overwrite case: {source}")
    store=SQLiteStore(source)
    store.initialize()
    world,people,organizations,_=initialize(
        ExperimentConfig(seed=seed,residents=12,enterprises=6,days=1,
                         ticks_per_day=2),store)
    market=EnterpriseEngine(store)
    if name in {"grain_surplus","ore_surplus"}:
        target=0 if name=="grain_surplus" else 1
    elif name in {"affordable_grain","overpriced_grain"}:
        target=3  # grain seller and ore-stocked buyer share the north settlement
    else:
        target=4  # ore seller and grain-stocked buyer share the center settlement
    if name in {"affordable_grain","affordable_ore","overpriced_grain"}:
        seller_id=0 if name in {"affordable_grain","overpriced_grain"} else 1
        seller=organizations[seller_id]
        with store._connect() as c:
            row=c.execute(
                "SELECT stack_id FROM organization_resources WHERE organization_id=? ORDER BY stack_id LIMIT 1",
                (seller.organization_id,),
            ).fetchone()
        if row is None:
            raise AssertionError("Seeded seller has no owned stock.")
        market.post_offer(
            seller.organization_id,people[seller_id].character_id,row["stack_id"],
            5,3000 if name=="overpriced_grain" else (25 if seller_id==0 else 40),
            world.simulation_time,idempotency_key=f"paired-test-seeded-offer:{name}",
        )
    org=organizations[target]
    actor=people[target]
    capture=_Capture()
    market.decide(org.organization_id,actor.character_id,actor.body.location_id,
                  world.simulation_time,capture,f"paired-context:{name}")
    if capture.observation_digest is None:
        raise AssertionError("No real bounded manager context extracted.")
    return (source,org.organization_id,actor.character_id,actor.body.location_id,
            capture.observation_digest)


def _counts(store: SQLiteStore, world_id: str, org_id: str) -> dict:
    with store._connect() as c:
        offers=c.execute(
            "SELECT COUNT(*) AS n FROM enterprise_offers WHERE seller_organization_id=?",
            (org_id,),
        ).fetchone()["n"]
        purchases=c.execute(
            "SELECT COUNT(*) AS n FROM enterprise_purchases WHERE world_id=?",
            (world_id,),
        ).fetchone()["n"]
        stocks=c.execute(
            "SELECT COALESCE(SUM(quantity),0) AS n FROM organization_resources WHERE organization_id=?",
            (org_id,),
        ).fetchone()["n"]
    return {"offers":int(offers),"purchases":int(purchases),"own_stock":int(stocks)}


def compare(*, output: Path, seed: int = 77,
            models: tuple[str,...] = MODELS,
            provider_factory: Callable | None = None) -> dict:
    if len(models)!=2 or models[0]==models[1] or any(
        not isinstance(m,str) or "/" not in m or len(m)>160 for m in models
    ):
        raise ValueError("Exactly two distinct RouterAI model IDs required.")
    if not isinstance(seed,int) or seed<0:
        raise ValueError("Nonnegative seed required.")
    if output.exists():
        raise FileExistsError(f"Refusing to overwrite benchmark directory: {output}")
    output.mkdir(parents=True)
    cases={name:_build_case(output,name,seed=seed) for name in CASES}
    if provider_factory is None:
        def provider_factory(model):
            return RouterAIEnterpriseProvider(
                model=model,max_calls=len(CASES),max_format_retries=0,
                max_total_tokens=20000,max_output_tokens=1024,
                enable_reasoning=False,preserve_reasoning=False,
            )
    providers=[provider_factory(m) for m in models]
    results=[]
    for case_name in CASES:
        source,org_id,actor_id,location,expected_digest=cases[case_name]
        for index,(model,provider) in enumerate(zip(models,providers)):
            replica=output/f"{case_name}-model-{index}.sqlite3"
            _clone_db(source,replica)
            store=SQLiteStore(replica)
            engine=EnterpriseEngine(store)
            world_id=f"ace-experiment-{seed}"
            world=store.load_world(world_id)
            assert world is not None
            before=audit(store,world_id)
            owner_treasury_before=engine.cash_flow(org_id).treasury_balance_minor
            prev=_counts(store,world_id,org_id)
            probe=_Capture(provider)
            status="provider_failure"
            error_code=None
            duration=time.monotonic()
            before_calls=int(getattr(provider,"calls",0))
            before_tokens=int(getattr(provider,"total_tokens",0))
            try:
                applied=engine.decide(
                    org_id,actor_id,location,world.simulation_time,probe,
                    f"paired-proposal:{case_name}:{index}",
                )
                status="no_action" if applied is None else "executed"
            except (ModelProviderFailure,ModelBudgetExceeded) as exc:
                error_code=(exc.code if isinstance(exc,ModelProviderFailure)
                            else "budget_exhausted")
                status="provider_failure"
            except ValueError:
                status="domain_rejected"
                error_code="domain_rejection"
            seconds=round(time.monotonic()-duration,3)
            if probe.observation_digest!=expected_digest:
                raise AssertionError("Providers received different contextual observations.")
            after=audit(store,world_id)
            if before["total_account_balance_minor"]!=after["total_account_balance_minor"]:
                raise AssertionError("Economic money conservation violated.")
            if before["stock_and_transit_units"]!=after["stock_and_transit_units"]:
                raise AssertionError("Economic commodity conservation violated.")
            next_counts=_counts(store,world_id,org_id)
            owner_treasury_after=engine.cash_flow(org_id).treasury_balance_minor
            results.append({
                "case":case_name,"model":model,
                "observation_sha256":expected_digest,
                "status":status,"action":probe.action,
                "error_code":error_code,
                "attempted_calls":int(getattr(provider,"calls",0))-before_calls,
                "reported_tokens":int(getattr(provider,"total_tokens",0))-before_tokens,
                "duration_seconds":seconds,
                "new_offers":next_counts["offers"]-prev["offers"],
                "new_purchases":next_counts["purchases"]-prev["purchases"],
                "owned_stock_delta":next_counts["own_stock"]-prev["own_stock"],
                "treasury_delta_minor":owner_treasury_after-owner_treasury_before,
            })
    by_model={}
    for model,provider in zip(models,providers):
        matched=[r for r in results if r["model"]==model]
        by_model[model]={
            "cases":len(matched),
            "attempted_calls":int(getattr(provider,"calls",0)),
            "reported_tokens":int(getattr(provider,"total_tokens",0)),
            "validated_responses":int(getattr(provider,"successful_responses",0)),
            "status_counts":dict(Counter(r["status"] for r in matched)),
            "action_counts":dict(Counter(r["action"] for r in matched if r["action"])),
            "error_counts":dict(Counter(r["error_code"] for r in matched if r["error_code"])),
            "new_offers":sum(r["new_offers"] for r in matched),
            "new_purchases":sum(r["new_purchases"] for r in matched),
            "total_duration_seconds":round(sum(r["duration_seconds"] for r in matched),3),
        }
    # Raw SQLite and private model messages stay only on ephemeral runner disk.
    # Public artifact includes case labels and input digests, never source facts.
    manifest={"protocol":"ACE identical enterprise-observation paired model comparison v1",
              "seed":seed,"models":list(models),"cases":list(CASES),
              "results":results,"by_model":by_model,
              "warning":"Five local cases; no long-run generalization or economic-profit ranking."}
    (output/"comparison.json").write_text(
        json.dumps(manifest,ensure_ascii=False,indent=2,sort_keys=True),
        encoding="utf-8",
    )
    return manifest


def main() -> None:
    parser=argparse.ArgumentParser(description="Paired bounded RouterAI enterprise decisions")
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--seed",type=int,default=77)
    parser.add_argument("--model-a",default=MODELS[0])
    parser.add_argument("--model-b",default=MODELS[1])
    args=parser.parse_args()
    result=compare(output=args.output,seed=args.seed,
                   models=(args.model_a,args.model_b))
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()

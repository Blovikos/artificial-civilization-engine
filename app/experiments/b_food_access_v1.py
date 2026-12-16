"""Bounded engineering check of food access in the #261 renewing fixture."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sqlite3

from app.experiments.b_mill_retail_v1 import _run_arm
from app.experiments.b_livelihood_days_v1 import (
    OPENING_TREASURY_MINOR, OPENING_WALLET_MINOR,
)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def summarize(c, report, samples, fee):
    """Read-only diagnostics on a closed single-writer run after strict certification."""
    world = report["world_id"]
    scenario = report["scenario"]
    days = scenario["days"]
    require(scenario["manager_fee_minor"] == fee and scenario["grain_cycle"] == "renewing"
            and world.endswith(f"-access-v1-{fee}") and len(samples) == days, "Wrong arm")
    accounts = report["finance"]["account_balances_minor"]
    wallets = {a["owner_id"]: a for a in accounts if a["account_type"] == "character"}
    firms = {a["account_id"]: a["balance_minor"] for a in accounts
             if a["account_type"] == "organization"}
    roles = {f"resident-{i:03d}": "manager" if i < 6 else "worker" for i in range(12)}
    require(set(wallets) == set(roles) and len(firms) == 6, "Unexpected population")
    actors = {a["account_id"]: actor for actor, a in wallets.items()}
    cash = Counter({k: OPENING_TREASURY_MINOR for k in firms})
    income, spend, meals = Counter(), Counter(), Counter()
    payments = {}
    for (raw,) in c.execute("SELECT transaction_json FROM economic_transactions WHERE world_id=?",
                            (world,)):
        tx = json.loads(raw)
        kind, amount = tx["kind"], tx["amount_minor"]
        src, dst = tx["debit_account_id"], tx["credit_account_id"]
        if kind == "system_funding":
            continue
        if kind == "enterprise_sale":
            require(amount == 50 and dst in firms, "Wrong retail payment")
            spend[actors[src]] += amount
            cash[dst] += amount
        else:
            actor = actors[dst]
            require(src in firms and kind == (
                "enterprise_operating_expense" if roles[actor] == "manager" else "wage_payment"
            ), "Unknown income")
            if roles[actor] == "manager":
                require(amount == fee, "Unexpected management amount")
                payments[tx["transaction_id"]] = (tx["reference_id"], actor)
            income[actor] += amount
            cash[src] -= amount
    for order, manager, terms, raw in c.execute(
        "SELECT order_id,manager_id,fee_minor,outcome_json FROM verified_manager_fee_results_v1 "
        "WHERE world_id=?", (world,)
    ):
        record = json.loads(raw)
        require(terms == record["fee_minor"] == fee, "Service terms changed")
        if record["paid"]:
            require(payments.pop(record["transaction_id"], None) == (order, manager),
                    "Payment lacks matching service")
    require(not payments and dict(cash) == firms, "Management or treasury mismatch")
    for actor, count in c.execute(
        "SELECT actor_id,count(*) FROM economy_b_eat_debits_v1 WHERE world_id=? GROUP BY actor_id",
        (world,)
    ):
        meals[actor] = count
    totals = report["totals"]
    require(sum(meals.values()) == totals["genuine_eaten_flour_units"]
            and sum(spend.values()) == totals["paid_purchase_minor"], "Food mismatch")
    residents = {}
    for actor, account in sorted(wallets.items()):
        closing = account["balance_minor"]
        require(OPENING_WALLET_MINOR + income[actor] - spend[actor] == closing,
                "Wallet mismatch")
        residents[actor] = dict(
            role=roles[actor], income=income[actor], spent=spend[actor], closing=closing,
            purchases=spend[actor] // 50, eaten=meals[actor],
            severe=sum(day[actor] > 0.9 for day in samples),
            late_severe=sum(day[actor] > 0.9 for day in samples[-10:]))
    by_role = {}
    for role in ("manager", "worker"):
        group = [r for r in residents.values() if r["role"] == role]
        by_role[role] = {k: sum(r[k] for r in group) for k in group[0] if k != "role"}
    severe = sum(d["day_end_severe_hunger_gt_0_9"] for d in report["daily"])
    require(severe == sum(r["severe"] for r in residents.values()), "Census mismatch")
    summary = dict(
        fee=fee, seed=scenario["seed"], days=days, initial=scenario["initial_condition"],
        sha=report["provenance"]["source_sha_claimed"], by_role=by_role,
        severe=severe, denominator=days * 12, harvest=totals["harvest_units"],
        batches=sum(d["completed_production_orders"] for d in report["daily"]),
        last_work=report["last_work_day"], treasury=sorted(firms.values()),
        late_meals=sum(d["genuine_eaten_flour_units"] for d in report["daily"][-10:]),
        late_work=sum(d["completed_work_actions"] for d in report["daily"][-10:]),
        threshold=">0.9 UTC midnight", scientific_claim=False)
    return dict(summary=summary, residents=residents, utc_hunger=samples,
                report_sha256=report["report_sha256"])


def run(output, *, source_sha, fee, days, seed, fatigued, milling_arm=None, lean_stock=False):
    require(re.fullmatch(r"[a-f0-9]{40}", source_sha), "Full source SHA required")
    output.mkdir(exist_ok=False)
    db = output / "world.sqlite"
    report, samples = _run_arm(db, "renewing", days=days, seed=seed, fatigued=fatigued,
                               source_sha=source_sha, fee_arm=fee, milling_arm=milling_arm,
                               lean_stock=lean_stock)
    with sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True) as c:
        c.execute("BEGIN")
        if milling_arm is None:
            result = summarize(c, report, samples, fee)
        else:
            from app.experiments.b_milling_access_v1 import summarize_milling
            c.row_factory = sqlite3.Row
            result = summarize_milling(c, report, samples, milling_arm)
    for name, payload in (("economy", report), ("access", result)):
        with (output / f"{name}.json").open("x", encoding="utf-8") as f:
            json.dump(payload, f, sort_keys=True, indent=2)
    print("ACE_ACCESS_RESULT", json.dumps(result["summary"], sort_keys=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fee", required=True, type=int, choices=(20, 100))
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--source-sha", required=True)
    parser.add_argument("--days", required=True, type=int, choices=(30, 90))
    parser.add_argument("--seed", required=True, type=int)
    parser.add_argument("--fatigued", action="store_true")
    parser.add_argument("--milling-arm", choices=("control", "specialized"))
    parser.add_argument("--lean-stock", action="store_true")
    run(**vars(parser.parse_args()))

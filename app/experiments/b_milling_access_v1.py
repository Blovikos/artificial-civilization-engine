"""#267. Matched local milling choices and a closed-world cash bridge.

Run only on the private, quiescent file immediately after strict B certification.
Amounts are minor RUB. No distribution or policy reads these diagnostics.
"""
from collections import Counter
from datetime import datetime, timedelta
import json

from app.experiments.b_livelihood_days_v1 import (
    OPENING_FLOUR_UNITS_PER_FIRM, OPENING_GRAIN_KG_PER_FIRM,
    OPENING_TREASURY_MINOR, OPENING_WALLET_MINOR,
)
from app.simulation.causal_time import V3_START_UTC
from app.simulation.production_starter import verify_production_starter_in_transaction


def check(ok, message):
    if not ok:
        raise ValueError(message)


def _day(instant, days):
    # The closing midnight belongs to the interval just completed.
    elapsed = datetime.fromisoformat(instant) - V3_START_UTC
    check(timedelta() < elapsed <= timedelta(days=days), "Outside observation")
    return (elapsed - timedelta(microseconds=1)).days


def _sum(rows):
    return {k: sum(row[k] for row in rows) for k in rows[0]}


def _rights(c, world, sites):
    """Match both earned payments to the same completed order, once."""
    rights = {}
    for raw, in c.execute("SELECT receipt_json FROM core_activity_paid_receipts_v1 "
                          "WHERE world_id=?", (world,)):
        r = json.loads(raw)
        check(r["production_completed"] is True and r["manager_paid"] is True
              and r["paid_minor"] == 100 and r["order_id"] not in rights,
              "Incomplete or repeated milling settlement")
        rights[r["order_id"]] = r
    earned = {}
    for order, actor, fee, raw in c.execute(
        "SELECT order_id,manager_id,fee_minor,outcome_json FROM verified_manager_fee_results_v1 "
        "WHERE world_id=?", (world,)
    ):
        result = json.loads(raw)
        receipt = rights.pop(order, None)
        starter = verify_production_starter_in_transaction(c, world_id=world, order_id=order)
        i = sites[starter.organization_id]
        check(receipt and result["paid"] is True and result["reason"] is None
              and fee == result["fee_minor"] == 100 and result["world_id"] == world
              and actor == result["manager_id"] == starter.starter_character_id
              == f"resident-{(i+1)%6:03d}" and result["order_id"] == order
              and result["transaction_id"] == receipt["manager_transaction_id"],
              "Management right mismatch")
        for key, kind in (("transaction_id", "milling"), ("manager_transaction_id", "management")):
            tx = receipt[key]
            check(tx and tx not in earned, "Reused payment")
            earned[tx] = (kind, i, order, result["occurred_at"])
    check(not rights, "Missing management settlement")
    return earned


def summarize_milling(c, report, samples, arm):
    world = report["world_id"]
    scenario = report["scenario"]
    days = scenario["days"]
    suffix = "-lean" if scenario["lean_stock"] else ""
    check(arm in ("control", "specialized") and scenario["milling_arm"] == arm
          and scenario["manager_fee_minor"] == 100 and scenario["grain_cycle"] == "renewing"
          and world.endswith(f"-access-v1-100{suffix}-milling-v1-{arm}")
          and len(samples) == len(report["daily"]) == days, "Wrong milling scenario")
    sites = {org: int(location.removeprefix("site-")) for org, location in c.execute(
        "SELECT organization_id,location_id FROM organization_facilities WHERE world_id=?",
        (world,))}
    accounts = report["finance"]["account_balances_minor"]
    wallets = {a["account_id"]: a["owner_id"] for a in accounts if a["account_type"] == "character"}
    firms = {a["account_id"]: sites[a["owner_id"]] for a in accounts
             if a["account_type"] == "organization"}
    closing = {a["account_id"]: a["balance_minor"] for a in accounts}
    roles = {f"resident-{i:03d}": "manager" if i < 6 else "worker" for i in range(12)}
    check(len(wallets) == 12 and set(wallets.values()) == set(roles)
          and len(firms) == 6 and set(firms.values()) == set(range(6)), "Population mismatch")
    for table in ("enterprise_loans", "organization_shipments", "freight_agreements"):
        if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone():
            check(not c.execute(f"SELECT 1 FROM {table} WHERE world_id=?", (world,)).fetchone(),
                  "Unmodelled obligations")
    check(not c.execute("SELECT 1 FROM economic_action_claims_v1 WHERE world_id=? "
                        "AND state='active'", (world,)).fetchone(), "Open payroll claim")
    earned = _rights(c, world, sites)
    persons = {a: [dict(milling=0, management=0, harvest=0, purchases=0, eaten=0,
                        severe=int(day[a] > 0.9)) for day in samples] for a in roles}
    flows = [[dict(milling=0, management=0, harvest=0, sales=0)
              for _ in samples] for _ in range(6)]
    opening = Counter()
    for raw, in c.execute("SELECT transaction_json FROM economic_transactions WHERE world_id=?",
                          (world,)):
        tx = json.loads(raw)
        src, dst = tx["debit_account_id"], tx["credit_account_id"]
        amount, kind = tx["amount_minor"], tx["kind"]
        if kind == "system_funding":
            check(datetime.fromisoformat(tx["created_at"]) == V3_START_UTC
                  and dst not in opening, "Unexpected funding")
            opening[dst] = amount
            continue
        d = _day(tx["created_at"], days)
        if kind == "enterprise_sale":
            actor, i = wallets[src], firms[dst]
            check(amount == 50 and int(actor[-3:]) % 6 == i, "Wrong local purchase")
            persons[actor][d]["purchases"] += 1
            flows[i][d]["sales"] += amount
            continue
        actor, i = wallets[dst], firms[src]
        right = earned.pop(tx["transaction_id"], None)
        if right:
            service, site, order, at = right
            check(site == i and amount == 100
                  and datetime.fromisoformat(at) == datetime.fromisoformat(tx["created_at"]),
                  "Wrong treasury or time")
        else:
            service = "harvest"
            check(amount == 20, "Unrecognized income")
        if service == "management":
            check(kind == "enterprise_operating_expense" and tx["reference_id"] == order
                  and actor == f"resident-{(i+1)%6:03d}", "Unverified fee")
        else:
            local = i if service == "milling" and arm == "specialized" else i + 6
            check(kind == "wage_payment" and actor == f"resident-{local:03d}", "Wrong worker")
        persons[actor][d][service] += amount
        flows[i][d][service] += amount
    check(not earned and len(opening) == 18, "Missing earned pay or opening")
    for actor, raw in c.execute("SELECT actor_id,receipt_json FROM economy_b_eat_debits_v1 "
                                "WHERE world_id=?", (world,)):
        r = json.loads(raw)
        check(r["consumed_units"] == 1, "Wrong portion")
        persons[actor][_day(r["completed_at"], days)]["eaten"] += 1

    residents = {}
    for account, actor in wallets.items():
        totals = _sum(persons[actor])
        income = totals["management"] + totals["milling"] + totals["harvest"]
        spent = 50 * totals["purchases"]
        check(opening[account] == OPENING_WALLET_MINOR and
              opening[account] + income - spent == closing[account], "Wallet mismatch")
        residents[actor] = dict(**totals, income=income, spent=spent, closing=closing[account],
                                held=totals["purchases"] - totals["eaten"])
    mills = {}
    for account, i in firms.items():
        dayflows = flows[i]
        total = _sum(dayflows)
        cash = opening[account]
        balances = []
        for f in dayflows:
            cash += f["sales"] - f["milling"] - f["management"] - f["harvest"]
            balances.append(cash)
        check(opening[account] == OPENING_TREASURY_MINOR and cash == closing[account],
              "Treasury mismatch")
        mills[f"site-{i}"] = _mill(c, world, i, total, balances, dayflows)
    by_role, late = {}, {}
    for role in ("manager", "worker"):
        group = [a for a in roles if roles[a] == role]
        by_role[role] = _sum([residents[a] for a in group])
        late[role] = _sum([r for a in group for r in persons[a][-10:]])
    for d, day in enumerate(report["daily"]):
        t = _sum([rows[d] for rows in persons.values()])
        check(t["milling"] == day["paid_work_wages_minor"] == t["management"]
              == 100 * day["completed_production_orders"]
              and t["harvest"] == day["harvest_wages_minor"] == 20 * day["harvest_units"]
              and t["purchases"] == day["completed_paid_purchases"]
              and t["eaten"] == day["genuine_eaten_flour_units"]
              and t["severe"] == day["day_end_severe_hunger_gt_0_9"], "Daily mismatch")
    summary = dict(arm=arm, lean_stock=scenario["lean_stock"], fee=100, days=days, seed=scenario["seed"],
                   initial=scenario["initial_condition"], sha=report["provenance"]["source_sha_claimed"],
                   by_role=by_role, late=late, denominator_per_role=6 * days,
                   treasury=[mills[f"site-{i}"]["closing"] for i in range(6)],
                   harvest=report["totals"]["harvest_units"],
                   batches=report["totals"]["completed_work_actions"],
                   last_ten=_sum([{k: row[k] for k in ("completed_production_orders",
                       "harvest_units", "paid_work_wages_minor", "harvest_wages_minor",
                       "produced_output_units")} for row in report["daily"][-10:]]),
                   distributable_surplus_minor=None, scientific_claim=False)
    return dict(summary=summary, residents=residents, mills=mills, utc_hunger=samples,
                daily_residents=persons, daily_mills=flows, report_sha256=report["report_sha256"])


def _mill(c, world, i, total, balances, dayflows):
    site = f"site-{i}"
    stocks = Counter()
    unknown_units = Counter()
    for raw, in c.execute("SELECT stack_json FROM organization_resources "
                          "WHERE world_id=? AND location_id=?", (world, site)):
        stack = json.loads(raw)
        resource = stack["resource_type"]
        stocks[resource] += stack["quantity"]
        if stack["inventory_cost_minor"] is None:
            unknown_units[resource] += stack["quantity"]
    counts = dict(c.execute("""SELECT o.status,count(*) FROM organization_production_orders o
        JOIN organization_facilities f ON f.facility_id=o.facility_id
        WHERE o.world_id=? AND f.location_id=? GROUP BY o.status""", (world, site)))
    batches = counts.get("completed", 0)
    check(total["milling"] == total["management"] == batches * 100
          and stocks["grain"] == OPENING_GRAIN_KG_PER_FIRM + total["harvest"] // 20 - 10 * batches
          and stocks["flour"] == OPENING_FLOUR_UNITS_PER_FIRM + 8 * batches - total["sales"] // 50,
          "Stock flow mismatch")
    # Conservative no-sales budget through one next batch. Reserved grain
    # is still on the books until completion. No active payroll claims here.
    need = max(0, 10 - stocks["grain"]) * 20 + 100 + 100
    return dict(**total, opening=OPENING_TREASURY_MINOR, closing=balances[-1],
                minimum_day_end=min(balances), day_end=balances, batches=batches,
                next_batch_budget=need, active_orders=counts.get("active", 0),
                active_payroll_claims=0, stocks=dict(stocks), unknown_cost_units=dict(unknown_units),
                last_ten=_sum(dayflows[-10:]))

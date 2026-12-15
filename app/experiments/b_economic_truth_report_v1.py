"""#226: read-only, receipt-scoped B economic report; NOT an economic writer.

The public entry point requires BOTH Core's UTC coverage witness (v1) and
its independently reconstructed Biology physical-effect certificate (v2).
No observer-controlled certificate is accepted by the public entry point.
Internal _assemble is for deterministic *unit* tests only, not an authority.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import re
import sqlite3

from app.domain.economy import EconomicAccount, EconomicLedgerEntry, EconomicTransaction
from app.domain.enterprise import EnterpriseOffer, EnterprisePurchase
from app.domain.inventory import ResourceStack
from app.domain.labor import WorkRecord, EmploymentContract
from app.domain.models import CharacterState, WorldState, WorldEvent, EventType
from app.domain.organization import Organization, OrganizationLaborContribution, OrganizationProductionOrder
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.causal_time import _body_hash
from app.simulation.renewable_resources import (
    RenewableHarvest, RenewableResourceEngine, RenewableSource,
)
from app.simulation.timed_harvest import TimedHarvestRequest

CONTRACT = "economy.b_economic_truth_report.v1"
CORE_V1 = "core.b_physical_time_coverage.v1"
BIOLOGY_V2 = "biology.physical_effect_receipt.v2"
_REQUIRED = frozenset({
    "world_snapshots", "core_activity_actions_v1", "core_activity_day_snapshots_v1",
    "core_activity_boundaries_v1",
    "core_activity_livelihood_receipts_v1", "core_activity_paid_receipts_v1",
    "work_records", "employment_contracts", "organization_labor_contributions", "organization_production_orders",
    "organization_production_costs", "economic_accounts", "economic_transactions",
    "economic_ledger_entries", "enterprise_offers", "enterprise_purchases",
    "economy_b_purchase_receipts_v1", "economy_b_purchase_intents_v1",
    "economy_b_eat_claims_v1", "economy_b_eat_debits_v1",
    "economy_b_harvest_receipts_v1",
    "renewable_sources", "renewable_regeneration", "renewable_harvests",
    "organizations", "resource_stacks",
})


class BEconomicReportUnverified(ValueError):
    """No verified B economic report may be exported from these records."""


def _need(condition: bool, reason: str) -> None:
    if not condition:
        raise BEconomicReportUnverified(reason)


def _at(value: object) -> datetime:
    try:
        dt = datetime.fromisoformat(value) if isinstance(value, str) else None
    except ValueError as exc:
        raise BEconomicReportUnverified("Invalid UTC instant") from exc
    _need(isinstance(dt, datetime) and dt.utcoffset() == timedelta(0)
          and dt.microsecond == 0, "Non-UTC or fractional instant")
    return dt


def _same_economic_receipt(kind: str, stored: object, original: dict) -> bool:
    """Only eat has two UTC encoders: Pydantic Z and datetime +00:00."""
    if not isinstance(stored, dict):
        return False
    if kind == "eat":
        when = _at(original.get("completed_at"))
        iso = when.isoformat()
        allowed = (iso, iso.removesuffix("+00:00") + "Z")
        if original["completed_at"] not in allowed or stored.get("completed_at") not in allowed:
            return False
        stored = {**stored, "completed_at": original["completed_at"]}
    # Exact JSON types matter: Python dict equality accepts True == 1.
    return json.dumps(stored, sort_keys=True) == json.dumps(original, sort_keys=True)


def _object(raw: str) -> dict:
    try:
        result = json.loads(raw)
    except (ValueError, TypeError) as exc:
        raise BEconomicReportUnverified("Malformed persisted JSON") from exc
    _need(isinstance(result, dict), "Persisted JSON is not an object")
    return result


def _rows(c: sqlite3.Connection, table: str, world_id: str) -> list:
    return c.execute(f"SELECT * FROM {table} WHERE world_id=? ORDER BY rowid",
                     (world_id,)).fetchall()


def _action_map(c: sqlite3.Connection, world_id: str, start: datetime,
                end: datetime) -> tuple[dict, dict]:
    all_actions = {}
    completed = {}
    for r in _rows(c, "core_activity_actions_v1", world_id):
        aid = r["action_id"]
        _need(aid not in all_actions and r["world_id"] == world_id,
              "Duplicate or foreign Core action")
        all_actions[aid] = r
        if r["status"] == "completed":
            terminal = _object(r["terminal_receipt"])
            at = _at(terminal.get("at_utc"))
            _need(terminal.get("world_id") == world_id
                  and terminal.get("action_id") == aid
                  and terminal.get("status") == "completed"
                  and at == _at(r["ends_at"]) and at > _at(r["started_at"])
                  and isinstance(terminal.get("domain_receipt_ids"), list)
                  and len(set(terminal["domain_receipt_ids"])) ==
                  len(terminal["domain_receipt_ids"]),
                  "Untrusted Core completion or elapsed time")
            if start < at <= end:
                _need(_at(r["started_at"]) >= start,
                      "Completed action began before signed observation enrollment")
                completed[aid] = (r, terminal, at)
        elif r["status"] not in ("active", "cancelled"):
            raise BEconomicReportUnverified("Unrecognized Core action state")
    return all_actions, completed


def _financial(c: sqlite3.Connection, world_id: str, start: datetime,
               end: datetime) -> tuple[dict, dict, dict]:
    accounts = {}
    for r in _rows(c, "economic_accounts", world_id):
        a = EconomicAccount.model_validate_json(r["account_json"])
        _need(a.account_id == r["account_id"] and a.world_id == world_id
              and a.owner_id == r["owner_id"] and a.account_type.value == r["account_type"]
              and a.currency == r["currency"] and a.balance_minor == r["balance_minor"]
              and a.allow_overdraft == bool(r["allow_overdraft"]),
              "Account SQL/JSON mismatch")
        accounts[a.account_id] = a
    txs = {}
    ledger = defaultdict(list)
    for r in _rows(c, "economic_transactions", world_id):
        t = EconomicTransaction.model_validate_json(r["transaction_json"])
        _need(t.transaction_id == r["transaction_id"] and t.world_id == world_id
              and t.idempotency_key == r["idempotency_key"]
              and t.created_at == _at(r["created_at"])
              and t.debit_account_id in accounts and t.credit_account_id in accounts
              and t.currency == accounts[t.debit_account_id].currency
              == accounts[t.credit_account_id].currency,
              "Foreign or modified transaction")
        txs[t.transaction_id] = t
    for r in _rows(c, "economic_ledger_entries", world_id):
        e = EconomicLedgerEntry.model_validate_json(r["entry_json"])
        _need(e.entry_id == r["entry_id"] and e.world_id == world_id
              and e.transaction_id == r["transaction_id"]
              and e.account_id == r["account_id"]
              and e.currency == r["currency"] and e.amount_minor == r["amount_minor"]
              and e.transaction_id in txs and e.account_id in accounts
              and e.occurred_at == txs[e.transaction_id].created_at
              and e.currency == accounts[e.account_id].currency,
              "Missing, forged or foreign posting")
        ledger[e.transaction_id].append(e)
    account_sums = Counter()
    by_kind = Counter()
    opening = Counter()
    sales = Counter()
    spend = Counter()
    for tid, t in txs.items():
        posts = ledger.get(tid, ())
        _need(len(posts) == 2 and
              sorted((p.account_id, p.amount_minor) for p in posts) ==
              sorted(((t.debit_account_id, -t.amount_minor),
                      (t.credit_account_id, t.amount_minor))),
              "Unbalanced, doubled or substituted double-entry transaction")
        for p in posts:
            account_sums[p.account_id] += p.amount_minor
        if t.created_at <= start:
            if accounts[t.debit_account_id].account_type.value == "system" and (
                accounts[t.credit_account_id].account_type.value == "organization"
            ):
                opening[t.currency] += t.amount_minor
        elif t.created_at <= end:
            by_kind[(t.currency, t.kind)] += t.amount_minor
            if t.kind == "enterprise_sale":
                sales[t.currency] += t.amount_minor
            if accounts[t.debit_account_id].account_type.value != "system":
                spend[t.currency] += t.amount_minor
        else:
            raise BEconomicReportUnverified("Post-horizon transaction in checkpoint")
    for aid, a in accounts.items():
        # Also scan foreign-world rows that reuse this account identity.
        foreign = c.execute(
            "SELECT 1 FROM economic_ledger_entries WHERE account_id=? AND world_id<>? LIMIT 1",
            (aid, world_id)).fetchone()
        _need(foreign is None and account_sums[aid] == a.balance_minor,
              "Account balance not reconciled with its complete ledger")
    return {
        "account_balances_minor": [
            {"account_id": a.account_id, "owner_id": a.owner_id,
             "account_type": a.account_type.value, "currency": a.currency,
             "balance_minor": a.balance_minor}
            for a in sorted(accounts.values(), key=lambda x: x.account_id)],
        "currency_balances_minor": dict(sorted(Counter({
            cur: sum(a.balance_minor for a in accounts.values() if a.currency == cur)
            for cur in {a.currency for a in accounts.values()}
        }).items())),
        "opening_system_to_organization_minor": dict(sorted(opening.items())),
        "in_horizon_enterprise_sales_minor": dict(sorted(sales.items())),
        "in_horizon_non_system_gross_debits_minor": dict(sorted(spend.items())),
        "in_horizon_by_transaction_kind_minor": [
            {"currency": currency, "kind": kind, "amount_minor": amount}
            for (currency, kind), amount in sorted(by_kind.items())
        ],
        "account_count": len(accounts), "transaction_count": len(txs),
        "ledger_entry_count": sum(map(len, ledger.values())),
        "profit_minor": None,
        "profit_reason": "Incomplete labor/freight/finance/opening inventory cost basis",
    }, accounts, txs


def _sql_reconciled_offer(row: sqlite3.Row, world_id: str) -> EnterpriseOffer:
    """Verify authoritative SQL identity, not only mutable offer JSON.

    A settled offer's price, status and remaining quantity may subsequently
    change. These checks bind stable SQL identity and the *current* SQL status
    without reconstructing historical availability from current listing.
    """
    offer = EnterpriseOffer.model_validate_json(row["offer_json"])
    _need(row["world_id"] == world_id == offer.world_id
          and row["offer_id"] == offer.offer_id
          and row["seller_organization_id"] == offer.seller_organization_id
          and row["stack_id"] == offer.stack_id
          and row["location_id"] == offer.location_id
          and row["status"] == offer.status.value,
          "Offer SQL/JSON seller or identity mismatch")
    return offer


def _paid_transfer(txs: dict, accounts: dict, tid: str, world_id: str,
                   amount: int, recipient_id: str, kind: str, at: datetime) -> None:
    t = txs.get(tid)
    _need(t is not None and t.world_id == world_id and t.kind == kind
          and t.created_at == at and type(amount) is int and t.amount_minor == amount > 0
          and accounts[t.credit_account_id].owner_id == recipient_id,
          "Payroll/sale has no matching settled double-entry transfer")


def _assemble(c: sqlite3.Connection, world_id: str, coverage: dict,
              effect: dict, source_sha: str, scenario: dict) -> dict:
    """Package verified joins from an immutable read snapshot (unit-test seam)."""
    _need(isinstance(world_id, str) and bool(world_id), "World required")
    _need(isinstance(source_sha, str) and re.fullmatch(r"[0-9a-f]{40}", source_sha)
          is not None, "Full 40-digit source commit SHA required")
    _need(isinstance(scenario, dict) and scenario.get("family") == "B"
          and scenario.get("version") == "livelihood_b_v1"
          and scenario.get("initial_condition") in ("rested", "fatigued")
          and type(scenario.get("seed")) is int
          and scenario.get("days") in (30, 90)
          and type(scenario.get("days")) is int,
          "Explicit B-only scenario/protocol/seed/horizon required")
    days = scenario["days"]
    tables = {r["name"] for r in c.execute(
        "SELECT name FROM sqlite_master WHERE type='table'")}
    _need(_REQUIRED <= tables,
          "Incomplete signed economic observer tables: " + repr(sorted(_REQUIRED - tables)))
    # The harvest-service ledger is installed lazily by its own domain engine.
    # Its absence is truthful only when the authoritative world has *zero*
    # completed B harvest actions and zero B harvest owner receipts.
    if "harvest_service_payments_v1" not in tables:
        harvest_receipt = c.execute(
            "SELECT 1 FROM economy_b_harvest_receipts_v1 WHERE world_id=? LIMIT 1",
            (world_id,)).fetchone()
        harvest_action = c.execute(
            "SELECT 1 FROM core_activity_actions_v1 "
            "WHERE world_id=? AND kind='harvest' AND status='completed' LIMIT 1",
            (world_id,)).fetchone()
        _need(harvest_receipt is None and harvest_action is None,
              "Missing authoritative harvest-service payroll table")

    _need(coverage.get("contract_version") == CORE_V1
          and (
              (days == 30
               and coverage.get("horizon_contract") == "signed_b_30_v1"
               and _at(coverage.get("exclusive_horizon_utc"))
                   == datetime(2035, 1, 31, tzinfo=timezone.utc))
              or
              (days == 90
               and coverage.get("horizon_contract") == "livelihood_b_horizon_90_v1"
               and _at(coverage.get("exclusive_horizon_utc"))
                   == datetime(2035, 4, 1, tzinfo=timezone.utc)))
          and coverage.get("world_id") == world_id
          and coverage.get("source_writer") == "signed_livelihood_b_v1"
          and coverage.get("biology_contract") == "biology.physical_time.v1"
          and coverage.get("measurement_status") ==
          "engineering_only_not_historical_survival",
          "Unsupported Core physical-time certificate")
    start, head = _at(coverage.get("from_utc")), _at(coverage.get("head_utc"))
    _need(start.hour == start.minute == start.second == 0
          and head == start + timedelta(days=days)
          and coverage.get("virtual_days_elapsed") == days
          and coverage.get("boundary_count", 0) > 0
          and coverage.get("physical_person_seconds") == 12 * days * 86400,
          "Scenario duration not fully certified")
    resident_seconds = coverage.get("charged_seconds_per_resident")
    _need(isinstance(resident_seconds, dict) and len(resident_seconds) == 12
          and set(resident_seconds.values()) == {days * 86400},
          "Missing actual 12-person time receipt coverage")
    check_ends = [(start + timedelta(days=n)).isoformat()
                  for n in range(1, days + 1)]
    _need(coverage.get("complete_day_end_checkpoints") == check_ends,
          "Missing/duplicated/discontinuous UTC day certificate")
    # v1 proves clock coverage only. A separate real Core v2 verifier must
    # independently replay canonical Biology rates, carries, whole bodies and
    # actual terminal debits before ANY hunger snapshot may be reported.
    # Synthetic dictionaries are permitted solely at this private unit seam.
    _need(isinstance(effect, dict)
          and effect.get("contract_version") == BIOLOGY_V2
          and effect.get("world_id") == world_id
          and effect.get("measurement_status") ==
              "engineering_effects_certified_owner_qa_pending"
          and effect.get("scientific_claim") is False
          and isinstance(effect.get("profile_sha256"), str)
          and re.fullmatch(r"[0-9a-f]{64}", effect["profile_sha256"]) is not None
          and _at(effect.get("from_utc")) == start
          and _at(effect.get("head_utc")) == head
          and effect.get("charged_seconds_per_resident") == resident_seconds
          and effect.get("complete_day_end_checkpoints") == check_ends
          and effect.get("verified_day_end_resident_records") == days * 12
          and type(effect.get("boundary_count")) is int
          and effect["boundary_count"] == coverage.get("boundary_count"),
          "Missing, stale or divergent authoritative Biology physical-effect v2 certificate")
    w = c.execute("SELECT state_json FROM world_snapshots WHERE world_id=?",
                  (world_id,)).fetchone()
    _need(w is not None, "No persisted world")
    world = WorldState.model_validate_json(w["state_json"])
    _need(world.world_id == world_id and world.simulation_time == head
          and world.properties.get("core_resident_livelihood_dispatcher_v1") == 1,
          "Economic read snapshot is not certified Core head")
    if "core_b_offline_scenario_v1" in world.properties:
        opening = world.properties["core_b_offline_scenario_v1"]
        claimed = {k: v for k, v in scenario.items() if k not in ("family", "version")}
        _need(isinstance(opening, dict) and json.dumps(opening, sort_keys=True) ==
              json.dumps(claimed, sort_keys=True), "Scenario differs from signed opening")
    day_rows = _rows(c, "core_activity_day_snapshots_v1", world_id)
    _need(len(day_rows) == days * 12, "Missing/duplicate all-body day-end samples")
    grouped = defaultdict(dict)
    for row in day_rows:
        person = CharacterState.model_validate_json(row["state_json"])
        _need(row["day_end_utc"] in check_ends
              and row["actor_id"] in resident_seconds
              and row["actor_id"] not in grouped[row["day_end_utc"]]
              and person.world_id == world_id
              and person.character_id == row["actor_id"],
              "Foreign, duplicate or unscheduled day-end body")
        grouped[row["day_end_utc"]][row["actor_id"]] = person
    _need(all(set(grouped[k]) == set(resident_seconds) for k in check_ends),
          "Partial twelve-person census")
    # Rebind each midnight body to its Core boundary inside the shared snapshot.
    bound_days = {}
    for row in _rows(c, "core_activity_boundaries_v1", world_id):
        receipt = _object(row["receipt_json"])
        at = receipt.get("end_utc")
        if at not in check_ends:
            continue
        _need(receipt.get("world_id") == world_id
              and receipt.get("boundary_id") == row["boundary_id"]
              and receipt.get("fingerprint") == row["fingerprint"]
              and at not in bound_days
              and isinstance(receipt.get("after_body_sha256"), str),
              "Missing/duplicate signed Core body checkpoint boundary")
        bound_days[at] = receipt["after_body_sha256"]
    _need(set(bound_days) == set(check_ends), "Day-end body has no Core boundary")
    for checkpoint in check_ends:
        _need(_body_hash(list(grouped[checkpoint].values())) == bound_days[checkpoint],
              "Day-end bodies modified since authoritative Core boundary")
    finance, accounts, txs = _financial(c, world_id, start, head)
    all_actions, completed = _action_map(c, world_id, start, head)
    per_day = [Counter() for _ in range(days)]
    evidence = defaultdict(list)

    def day_for(at: datetime) -> Counter:
        _need(start < at <= head, "Record outside certified horizon")
        return per_day[(int((at - start).total_seconds()) - 1) // 86400]

    def livelihood(aid: str, kind: str, ids: list[str],
                   at: datetime, economy: dict) -> dict:
        row = c.execute(
            "SELECT * FROM core_activity_livelihood_receipts_v1 WHERE action_id=?",
            (aid,)).fetchone()
        _need(row is not None and row["world_id"] == world_id,
              "Missing livelihood owner completion")
        record = _object(row["receipt_json"])
        _need(record.get("action_id") == aid and record.get("kind") == kind
              and _at(record.get("completed_at")) == at
              and record.get("domain_receipt_ids") == ids
              and _same_economic_receipt(kind, record.get("economy"), economy),
              "Livelihood completion and original economic receipt disagree")
        return record

    def done(aid: str, kind: str, receipt_id: str):
        item = completed.get(aid)
        _need(item is not None and item[0]["kind"] == kind
              and receipt_id in item[1]["domain_receipt_ids"],
              "Unmatched completed Core action or domain receipt")
        return item[0], item[2]

    paid_rows = _rows(c, "core_activity_paid_receipts_v1", world_id)
    for row in paid_rows:
        data = _object(row["receipt_json"])
        aid = row["action_id"]
        rid = "economy:paid-work:" + aid
        act, at = done(aid, "work", rid)
        _need(row["receipt_id"] == rid and data.get("receipt_id") == rid
              and data.get("action_id") == aid
              and data.get("world_id") == world_id
              and type(data.get("paid_minor")) is int and data["paid_minor"] > 0,
              "Unsigned work/pay receipt")
        workrow = c.execute("SELECT * FROM work_records WHERE work_record_id=?",
                            (data.get("work_record_id"),)).fetchone()
        _need(workrow is not None and workrow["world_id"] == world_id,
              "Completed work missing work record")
        work = WorkRecord.model_validate_json(workrow["record_json"])
        duration = int((at - _at(act["started_at"])).total_seconds())
        _need(work.work_record_id == workrow["work_record_id"]
              and work.world_id == world_id and work.worker_character_id == act["actor_id"]
              and work.contract_id == workrow["contract_id"]
              and work.duration_seconds == duration
              and work.occurred_at == at and work.wage_paid_minor == data["paid_minor"]
              and work.transaction_id == data.get("transaction_id"),
              "Work/wage duration or record provenance mismatch")
        contract_row = c.execute(
            "SELECT * FROM employment_contracts WHERE contract_id=?",
            (work.contract_id,)).fetchone()
        _need(contract_row is not None and contract_row["world_id"] == world_id,
              "Paid work lacks authoritative world employment contract")
        contract = EmploymentContract.model_validate_json(contract_row["contract_json"])
        payroll_tx = txs.get(work.transaction_id)
        _need(contract.contract_id == work.contract_id
              and contract.world_id == world_id
              and contract.worker_character_id == work.worker_character_id
              and contract.worker_character_id == contract_row["worker_character_id"]
              and contract.employer_character_id == contract_row["employer_character_id"]
              and contract.status.value == contract_row["status"]
              and contract.started_at <= _at(act["started_at"])
              and (contract.terminated_at is None or contract.terminated_at > at)
              and payroll_tx is not None and payroll_tx.reference_id == contract.contract_id
              and payroll_tx.debit_account_id == contract.employer_account_id
              and payroll_tx.credit_account_id == contract.worker_account_id
              and payroll_tx.currency == contract.currency,
              "Work pay not backed by corresponding active-time contract and accounts")
        _paid_transfer(txs, accounts, work.transaction_id, world_id,
                       work.wage_paid_minor, work.worker_character_id, "wage_payment", at)
        if data.get("contribution_id") is not None:
            contribrow = c.execute(
                "SELECT * FROM organization_labor_contributions WHERE contribution_id=?",
                (data["contribution_id"],)).fetchone()
            _need(contribrow is not None and contribrow["world_id"] == world_id,
                  "Production contribution missing")
            contribution = OrganizationLaborContribution.model_validate_json(
                contribrow["contribution_json"])
            attr = c.execute(
                "SELECT * FROM production_payroll_attributions WHERE work_record_id=?",
                (work.work_record_id,)).fetchone()
            _need(attr is not None and contribution.contribution_id == data["contribution_id"]
                  and contribrow["order_id"] == data["order_id"]
                  and contribution.order_id == data["order_id"]
                  and contribution.character_id == work.worker_character_id
                  and contribution.duration_seconds == duration
                  and contribution.occurred_at == at
                  and attr["contribution_id"] == contribution.contribution_id
                  and attr["paid_minor"] == work.wage_paid_minor
                  and attr["world_id"] == world_id
                  and attr["order_id"] == contribution.order_id,
                  "Payroll attribution not backed by same real production work")
            day_for(at)["production_labor_seconds"] += duration
        bucket = day_for(at)
        bucket["completed_work_actions"] += 1
        bucket["completed_work_seconds"] += duration
        bucket["paid_work_wages_minor"] += work.wage_paid_minor
        evidence["work_receipt_ids"].append(rid)

    # Every completed work action needs exactly one pay receipt.
    _need(sum(r["kind"] == "work" for r, _, _ in completed.values()) ==
          len(paid_rows), "Unpaid, doubled or unobserved completed work")

    # All completed B harvests bind natural receipt, service wages, action.
    harvest_rows = _rows(c, "economy_b_harvest_receipts_v1", world_id)
    _need(len(harvest_rows) == sum(r["kind"] == "harvest" for r, _, _ in completed.values()),
          "Missing or extra harvest settlement")
    harvested_ids = set()
    for row in harvest_rows:
        d = _object(row["receipt_json"])
        aid = row["action_id"]
        rid = "economy:b-harvest:" + aid
        act, at = done(aid, "harvest", rid)
        _need(d.get("receipt_id") == rid, "Harvest completion identity changed")
        hr = c.execute("SELECT * FROM renewable_harvests WHERE harvest_id=?",
                       (d.get("harvest_id"),)).fetchone()
        pay = c.execute("SELECT * FROM harvest_service_payments_v1 WHERE action_id=?",
                        (aid,)).fetchone()
        _need(hr is not None and pay is not None
              and pay["world_id"] == world_id and pay["harvest_id"] == hr["harvest_id"],
              "Harvest missing physical and wage receipts")
        harvest = RenewableHarvest.model_validate_json(hr["harvest_json"])
        binding = c.execute("""SELECT b.* FROM economy_b_harvest_bindings_v1 b
            JOIN organization_facilities f ON f.world_id=b.world_id
                AND f.organization_id=? AND f.facility_id=?
            JOIN renewable_sources s ON s.world_id=b.world_id
                AND s.location_id=f.location_id AND s.source_id=?
            WHERE b.world_id=? AND b.action_id=?""",
            (harvest.organization_id, harvest.facility_id, harvest.source_id, world_id, aid)).fetchone()
        _need(binding is not None and binding["state"] == "completed"
              and binding["actor_id"] == act["actor_id"] and binding["fingerprint"] == act["fingerprint"]
              and binding["starts_at"] == act["started_at"] and binding["ends_at"] == act["ends_at"],
              "Missing or changed harvest binding")
        request = TimedHarvestRequest.model_validate_json(binding["request_json"])
        _need(harvest.world_id == world_id
              and harvest.harvest_id == d["harvest_id"]
              and harvest.resulting_stack_id == d["stock_id"]
              and harvest.source_id == hr["source_id"] == request.source_id
              and harvest.organization_id == hr["organization_id"] == request.organization_id
              and harvest.facility_id == request.facility_id
              and harvest.quantity == request.quantity and harvest.day == hr["day"] == request.local_day
              and harvest.harvest_id not in harvested_ids
              and harvest.occurred_at == at,
              "Harvest materials not backed by genuine source")
        harvested_ids.add(harvest.harvest_id)
        pr = _object(pay["receipt_json"])
        wage = txs.get(pay["transaction_id"])
        _need(pr.get("action_id") == aid and pr.get("harvest_id") == harvest.harvest_id
              and wage is not None and pr.get("world_id") == world_id
              and pr.get("organization_id") == harvest.organization_id
              == accounts[wage.debit_account_id].owner_id
              and pr.get("agreement_id") == pay["agreement_id"] == binding["agreement_id"]
              == wage.reference_id and pr.get("employment_contract_id") == binding["contract_id"]
              and pr.get("employer_account_id") == wage.debit_account_id
              and pr.get("worker_account_id") == wage.credit_account_id
              and pr.get("currency") == wage.currency and _at(pr.get("occurred_at")) == at
              and pr.get("transaction_id") == pay["transaction_id"]
              == d.get("wage_transaction_id")
              and pay["amount_minor"] == d.get("amount_minor") == pr.get("amount_minor")
              and pr.get("worker_id") == act["actor_id"],
              "Harvest payroll not linked to worker and source")
        body_record = livelihood(
            aid, "harvest", [rid, "biology:b-harvest-body:" + aid], at, d)
        bio = body_record.get("biology")
        _need(isinstance(bio, dict) and bio.get("action_id") == aid
              and bio.get("actor_id") == act["actor_id"]
              and bio.get("contract_version") == "biology.harvest_body_completion.v1"
              and _at(bio.get("completed_at")) == at,
              "Harvest missing independent Biology exertion receipt")
        _paid_transfer(txs, accounts, pay["transaction_id"], world_id,
                       pay["amount_minor"], act["actor_id"], "wage_payment", at)
        bucket = day_for(at)
        bucket["completed_harvest_actions"] += 1
        bucket["harvest_seconds"] += int((at - _at(act["started_at"])).total_seconds())
        bucket["harvest_units"] += harvest.quantity
        bucket["harvest_wages_minor"] += pay["amount_minor"]
        evidence["harvest_receipt_ids"].append(rid)

    # Durable natural source conservation. A source opening_quantity=NULL is unknown.
    natural = []
    for row in c.execute("SELECT * FROM renewable_sources ORDER BY source_id"):
        src = RenewableSource.model_validate_json(row["source_json"])
        if src.world_id != world_id and row["world_id"] != world_id:
            continue
        _need(src.source_id == row["source_id"] and src.world_id == row["world_id"]
              and src.location_id == row["location_id"] and src.location_id in world.locations,
              "Natural-source identity differs from SQL")
        grown = RenewableResourceEngine._verified_regeneration_total(c, src)
        receipts = RenewableResourceEngine._verified_harvest_receipts(c, src)
        harvested = sum(h.quantity for h in receipts)
        harvested_ids.difference_update(h.harvest_id for h in receipts)
        if src.opening_quantity is not None:
            _need(src.opening_quantity <= src.capacity and
                  src.opening_quantity + grown - harvested == src.available_quantity <= src.capacity,
                  "Finite source opening+renewal-harvest != remaining")
        natural.append({"source_id": src.source_id, "resource_type": src.resource_type,
                        "unit": src.unit, "opening_units": src.opening_quantity,
                        "regeneration_units": grown, "harvested_units": harvested,
                        "remaining_units": src.available_quantity,
                        "balance_verified": src.opening_quantity is not None})
    _need(not harvested_ids, "Paid harvest lacks a verified source")
    _need(all(s["balance_verified"] for s in natural),
          "Source opening quantity unknown; cannot certify natural balance")

    # Buyer receipt is immutable origin; current offer is NOT historical availability.
    purchases = {}
    for row in _rows(c, "economy_b_purchase_receipts_v1", world_id):
        d = _object(row["receipt_json"])
        aid = row["action_id"]
        rid = "economy:b-buy:" + aid
        act, at = done(aid, "buy", rid)
        _need(d.get("receipt_id") == rid and row["actor_id"] == act["actor_id"],
              "Buy receipt/actor mismatch")
        p = c.execute("SELECT * FROM enterprise_purchases WHERE purchase_id=?",
                      (d.get("purchase_id"),)).fetchone()
        intent = c.execute("SELECT * FROM economy_b_purchase_intents_v1 WHERE action_id=?",
                           (aid,)).fetchone()
        _need(p is not None and intent is not None and p["world_id"] == world_id
              and intent["world_id"] == world_id and intent["state"] == "completed"
              and intent["actor_id"] == act["actor_id"]
              and intent["fingerprint"] == act["fingerprint"]
              and intent["started_at"] == act["started_at"]
              and intent["ends_at"] == act["ends_at"], "Missing signed 300s purchase terms")
        purchase = EnterprisePurchase.model_validate_json(p["purchase_json"])
        offerrow = c.execute("SELECT * FROM enterprise_offers WHERE offer_id=?",
                             (purchase.offer_id,)).fetchone()
        _need(offerrow is not None and offerrow["world_id"] == world_id,
              "Purchased original offer missing")
        offer = _sql_reconciled_offer(offerrow, world_id)
        accepted = EnterpriseOffer.model_validate_json(intent["listing_json"])
        _need(purchase.purchase_id == p["purchase_id"]
              and purchase.world_id == world_id and purchase.offer_id == p["offer_id"]
              and purchase.offer_id == intent["offer_id"] == row["offer_id"]
              and purchase.buyer_character_id == act["actor_id"]
              and purchase.buyer_organization_id is None and purchase.quantity == 1
              and purchase.idempotency_key == "economy-b-buy:" + aid
              and purchase.received_stack_id == d.get("received_stack_id")
              and purchase.transaction_id == d.get("transaction_id")
              and purchase.amount_minor == d.get("amount_minor")
              and purchase.occurred_at == at
              and at - _at(act["started_at"]) == timedelta(seconds=300)
              and accepted.world_id == intent["world_id"] == world_id
              and accepted.offer_id == offer.offer_id
              and accepted.stack_id == offer.stack_id
              and accepted.seller_organization_id == offer.seller_organization_id
              and accepted.location_id == intent["location_id"] == offer.location_id
              and accepted.currency == offer.currency
              and accepted.unit_price_minor == purchase.amount_minor
              and accepted.resource_type == "flour" and accepted.unit == "units",
              "Forged purchase/delivered stack/accepted price")
        seller = c.execute("SELECT * FROM organizations WHERE organization_id=?",
                           (offer.seller_organization_id,)).fetchone()
        _need(seller is not None and seller["world_id"] == world_id,
              "Missing real seller")
        org = Organization.model_validate_json(seller["organization_json"])
        _need(org.organization_id == seller["organization_id"]
              and org.world_id == world_id and org.currency == accepted.currency,
              "Sale seller organization/currency not authoritative")
        tx = txs.get(purchase.transaction_id)
        _need(tx is not None and tx.reference_id == offer.offer_id
              and tx.currency == accepted.currency
              and accounts[tx.debit_account_id].owner_id == act["actor_id"]
              and tx.credit_account_id == org.treasury_account_id,
              "Purchase debit/treasury not linked to buyer and seller")
        _paid_transfer(txs, accounts, purchase.transaction_id, world_id,
                       purchase.amount_minor, org.organization_id, "enterprise_sale", at)
        _need(purchase.received_stack_id not in purchases,
              "Two purchases claim same delivered stack")
        livelihood(aid, "buy", [rid], at, d)
        purchases[purchase.received_stack_id] = (purchase, aid)
        b = day_for(at)
        b["completed_paid_purchases"] += 1
        b["purchased_flour_units"] += purchase.quantity
        b["paid_purchase_minor"] += purchase.amount_minor
        evidence["purchase_receipt_ids"].append(rid)
    _need(sum(r["kind"] == "buy" for r, _, _ in completed.values()) ==
          len(purchases), "Completed purchase lacks settled owned-stock receipt")

    eaten_by_stack = Counter()
    eaten_people_by_day = defaultdict(set)
    for row in _rows(c, "economy_b_eat_debits_v1", world_id):
        d = _object(row["receipt_json"])
        aid = row["action_id"]
        rid = "economy:b-eaten:" + aid
        act, at = done(aid, "eat", rid)
        stack_id = row["stack_id"]
        p = purchases.get(stack_id)
        _need(p is not None and row["actor_id"] == act["actor_id"]
              and d.get("debit_receipt_id") == rid
              and d.get("world_id") == world_id
              and d.get("actor_id") == act["actor_id"]
              and d.get("action_id") == aid
              and d.get("stack_id") == stack_id
              and d.get("purchase_id") == p[0].purchase_id
              and d.get("purchase_transaction_id") == p[0].transaction_id
              and d.get("consumed_units") == 1
              and type(d.get("quantity_before_units")) is int
              and d.get("quantity_after_units") == d["quantity_before_units"] - 1
              and _at(d.get("completed_at")) == at,
              "Owned-food debit not matched to genuine paid delivery")
        b = c.execute("SELECT * FROM core_activity_livelihood_receipts_v1 WHERE action_id=?",
                      (aid,)).fetchone()
        _need(b is not None and b["world_id"] == world_id,
              "Biology completion absent: purchase is not a meal")
        record = livelihood(
            aid, "eat", [rid, "biology:b-owned-food:" + aid], at, d)
        bio = record.get("biology")
        _need(record.get("kind") == "eat"
              and record.get("domain_receipt_ids") == [rid, "biology:b-owned-food:" + aid]
              and isinstance(bio, dict)
              and bio.get("action_id") == aid and bio.get("actor_id") == act["actor_id"]
              and bio.get("purchase_id") == p[0].purchase_id
              and bio.get("debit_receipt_id") == rid
              and bio.get("consumed_units") == 1
              and _at(bio.get("completed_at")) == at
              and isinstance(bio.get("hunger_before"), (int, float))
              and isinstance(bio.get("hunger_after"), (int, float))
              and bio["hunger_after"] <= bio["hunger_before"],
              "Economy debit lacks genuine Biology eaten-body effect")
        eaten_by_stack[stack_id] += 1
        eaten_people_by_day[(int((at - start).total_seconds()) - 1) // 86400].add(act["actor_id"])
        day_for(at)["genuine_eaten_flour_units"] += 1
        evidence["food_debit_receipt_ids"].append(rid)
    _need(sum(r["kind"] == "eat" for r, _, _ in completed.values()) ==
          sum(eaten_by_stack.values()), "Missing or duplicate Biology meal")
    current_stacks = {}
    for row in _rows(c, "resource_stacks", world_id):
        if row["stack_id"] not in purchases:
            continue
        s = ResourceStack.model_validate_json(row["stack_json"])
        _need(s.stack_id == row["stack_id"] and s.world_id == world_id
              and s.owner_character_id == row["owner_character_id"]
              and s.resource_type == row["resource_type"]
              and s.quantity == row["quantity"] and s.unit == "units"
              and s.resource_type == "flour"
              and s.owner_character_id == purchases[s.stack_id][0].buyer_character_id,
              "Current purchased stock ownership/quantity mismatch")
        current_stacks[s.stack_id] = s.quantity
    for sid, (purchase, _) in purchases.items():
        remaining = purchase.quantity - eaten_by_stack[sid]
        _need(remaining >= 0 and current_stacks.get(sid, 0) == remaining,
              "Paid stock missing, overconsumed or doubled")

    # Finished output: authoritative completed order + persistent cost/stack
    # identity. Recipe inputs are NOT immutable consumed-input receipts in v1.
    output = []
    for r in _rows(c, "organization_production_orders", world_id):
        o = OrganizationProductionOrder.model_validate_json(r["order_json"])
        _need(o.order_id == r["order_id"] and o.world_id == world_id
              and o.organization_id == r["organization_id"]
              and o.status.value == r["status"], "Corrupted production order")
        if o.status.value != "completed" or not start < o.completed_at <= head:
            continue
        cost = c.execute(
            "SELECT * FROM organization_production_costs WHERE order_id=?",
            (o.order_id,)).fetchone()
        _need(cost is not None and cost["world_id"] == world_id
              and cost["organization_id"] == o.organization_id
              and bool(cost["output_stack_id"]), "Completed output missing production provenance")
        events = c.execute(
            "SELECT * FROM world_events WHERE world_id=? AND event_type=? AND occurred_at=?",
            (world_id, EventType.ORGANIZATION_PRODUCTION_COMPLETED.value,
             o.completed_at.isoformat())).fetchall()
        matched = []
        for event_row in events:
            event = WorldEvent.model_validate_json(event_row["event_json"])
            _need(event.event_id == event_row["event_id"]
                  and event.world_id == world_id
                  and event.event_type == EventType.ORGANIZATION_PRODUCTION_COMPLETED
                  and event.occurred_at == o.completed_at,
                  "Production completion event SQL/JSON mismatch")
            if event.payload.get("order_id") == o.order_id:
                matched.append(event)
        _need(len(matched) == 1
              and matched[0].payload.get("output_stack_id") == cost["output_stack_id"]
              and matched[0].payload.get("quantity") == o.recipe.output_quantity
              and matched[0].payload.get("resource_type") == o.recipe.output_resource_type,
              "Production output absent or forged completion event")
        count = o.recipe.output_quantity
        day_for(o.completed_at)["completed_production_orders"] += 1
        day_for(o.completed_at)["produced_output_units"] += count
        output.append({"order_id": o.order_id, "output_stack_id": cost["output_stack_id"],
                       "resource_type": o.recipe.output_resource_type,
                       "quantity": count, "unit": o.recipe.output_unit,
                       "material_cost_minor": cost["material_cost_minor"],
                       "labor_cost_minor": cost["labor_cost_minor"],
                       "consumed_input_receipt_status": "unverified",
                       "consumed_input_units": None})
    # Current public listings are NOT historical opportunity at each prior day.
    offers = []
    for r in _rows(c, "enterprise_offers", world_id):
        o = _sql_reconciled_offer(r, world_id)
        offers.append({"offer_id": o.offer_id, "created_at": o.created_at.isoformat(),
                       "current_status": o.status.value, "remaining_units": o.remaining_quantity,
                       "resource_type": o.resource_type, "price_minor": o.unit_price_minor,
                       "historical_availability": "unverified"})

    daily = []
    for i, checkpoint in enumerate(check_ends):
        b = per_day[i]
        severe = sum(p.body.hunger > 0.9 for p in grouped[checkpoint].values())
        daily.append({
            "day": i + 1, "day_end_utc": checkpoint, "residents": 12,
            "verified_resident_seconds": 12 * 86400,
            "day_end_severe_hunger_gt_0_9": severe,
            "completed_work_actions": b["completed_work_actions"],
            "completed_work_seconds": b["completed_work_seconds"],
            "paid_work_wages_minor": b["paid_work_wages_minor"],
            "production_labor_seconds": b["production_labor_seconds"],
            "completed_harvest_actions": b["completed_harvest_actions"],
            "harvest_seconds": b["harvest_seconds"],
            "harvest_units": b["harvest_units"],
            "harvest_wages_minor": b["harvest_wages_minor"],
            "completed_production_orders": b["completed_production_orders"],
            "produced_output_units": b["produced_output_units"],
            "completed_paid_purchases": b["completed_paid_purchases"],
            "paid_purchase_minor": b["paid_purchase_minor"],
            "purchased_flour_units": b["purchased_flour_units"],
            "genuine_eaten_flour_units": b["genuine_eaten_flour_units"],
            "paid_and_eaten_person_days": len(eaten_people_by_day[i]),
            "no_completed_economic_activity": not any(
                b[k] for k in ("completed_work_actions", "completed_harvest_actions",
                               "completed_paid_purchases", "genuine_eaten_flour_units",
                               "completed_production_orders")),
        })
    last_work = max((d["day"] for d in daily if d["completed_work_actions"]
                     or d["completed_harvest_actions"]), default=None)
    last_econ = max((d["day"] for d in daily if not d["no_completed_economic_activity"]),
                    default=None)
    report = {
        "schema_version": CONTRACT, "measurement_status": "engineering_only_not_science",
        "world_id": world_id,
        "provenance": {
            "source_sha_claimed": source_sha,
            "source_sha_authenticity": "external_runner_attestation_required",
            "world_id": world_id,
            "core_coverage_contract": coverage["contract_version"],
            "core_horizon_contract": coverage.get("horizon_contract") or "signed_b_30_v1",
            "biology_physical_contract": coverage.get("biology_contract"),
            "physical_effect_contract": effect["contract_version"],
            "physical_effect_profile_sha256": effect["profile_sha256"],
            "physical_effect_measurement_status": effect["measurement_status"],
            "world_checkpoint_utc": head.isoformat(),
            "economy_record_policy": "strict_read_only_verified_joins",
        },
        "scenario": scenario.copy(),
        "population": {"residents": 12, "horizon_days": days,
                       "day_end_samples_denominator": 12 * days,
                       "actual_full_interval_person_seconds": 12 * days * 86400,
                       "severe_hunger_threshold": ">0.9 at actual UTC day end",
                       "time_above_threshold_seconds": None},
        "finance": finance,
        "materials": {"natural_sources": natural, "completed_outputs": output,
                      "production_input_consumption_status": "unverified_without_immutable_input_receipts",
                      "current_received_personal_flour_units": sum(current_stacks.values())},
        "offers": {"current_offer_records": offers,
                   "historical_daily_opportunity_status": "unverified"},
        "totals": {key: sum(d[key] for d in daily) for key in (
            "completed_work_actions", "completed_work_seconds",
            "paid_work_wages_minor", "completed_harvest_actions", "harvest_seconds",
            "harvest_units", "harvest_wages_minor", "produced_output_units",
            "completed_paid_purchases", "paid_purchase_minor",
            "purchased_flour_units", "genuine_eaten_flour_units",
            "paid_and_eaten_person_days")},
        "no_economic_activity_days": [d["day"] for d in daily
                                      if d["no_completed_economic_activity"]],
        "last_work_day": last_work, "last_economic_activity_day": last_econ,
        "last_ten_days": daily[-10:], "daily": daily,
        "receipt_ids": {k: sorted(v) for k, v in sorted(evidence.items())},
    }
    report["report_sha256"] = sha256(json.dumps(report, sort_keys=True,
        ensure_ascii=False, separators=(",", ":")).encode("utf-8")).hexdigest()
    return report


def certify_b_economic_report_v1(store: SQLiteStore, world_id: str, *,
                                 source_sha: str, scenario: dict) -> dict:
    """Strict public API. Do NOT accept observer-generated coverage.

    Both the signed v1 UTC coverage and the independent authoritative v2
    Biology-effect replay are mandatory for D30/D90. Neither alone is enough.
    No external certificate can be supplied via this public API.
    """
    days = scenario.get("days") if isinstance(scenario, dict) else None
    _need(type(days) is int and days in (30, 90), "Unsupported B horizon")
    try:
        from app.simulation.core_b_time_coverage_v1 import (
            certify_b_physical_time_v1,
        )
        from app.simulation.core_b_physical_effect_verify_v2 import (
            certify_b_physical_effect_v2,
        )
    except ImportError as exc:
        raise BEconomicReportUnverified(
            "Both Core v1 UTC witness and Biology physical-effect v2 verifier are required") from exc
    # All three independent audits must view the very same committed SQLite
    # snapshot. Once BEGIN has pinned it, a concurrent world writer cannot
    # mix a past Biology body with future economic postings in this report.
    # No certificate is supplied by the caller or written into world state.
    with store._connect() as c:
        c.execute("PRAGMA query_only=ON")
        c.execute("BEGIN")
        try:
            coverage = certify_b_physical_time_v1(
                store, world_id, required_days=days, connection=c)
            effect = certify_b_physical_effect_v2(
                store, world_id, required_days=days, connection=c)
            return _assemble(c, world_id, coverage, effect, source_sha, scenario)
        except (ValueError, KeyError, TypeError, sqlite3.DatabaseError) as exc:
            if isinstance(exc, BEconomicReportUnverified):
                raise
            raise BEconomicReportUnverified(
                "Pinned Core UTC, Biology v2 or economic provenance invalid") from exc

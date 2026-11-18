"""Conditional verified management compensation on the caller-owned Core writer.

Legacy VerifiedManagerServicePay.pay_completed_order is intentionally unchanged;
B never calls its after-commit _transfer route.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime
import json
import sqlite3

from app.domain.models import WorldEvent, EventType
from app.simulation.production_starter import (
    load_production_starter_in_transaction,
    verify_production_starter_in_transaction,
    ProductionStarterProvenanceError,
)
from app.domain.labor import WorkRecord
from app.domain.economy import EconomicTransaction, EconomicLedgerEntry, EconomicAccountType
from app.domain.organization import (
    OrganizationProductionOrder, OrganizationProductionStatus,
    OrganizationLaborContribution, OrganizationFacility,
)
from app.simulation.organizations import OrganizationEngine, OrganizationError
from app.simulation.economic_reservations import (
    ActionReservationError, _account, available_cash_in_transaction,
    _signed_employment_contract)
from app.simulation.enterprise import EnterpriseEngine


@dataclass(frozen=True)
class ManagerFeeOutcome:
    world_id: str
    order_id: str
    manager_id: str
    fee_minor: int
    paid: bool
    reason: str | None
    transaction_id: str | None
    occurred_at: datetime



def _verified_production_wages(c: sqlite3.Connection,
                               order: OrganizationProductionOrder,
                               treasury_account_id: str, currency: str) -> int:
    """Fail closed on ANY forged attribution; an attribution is not a wage.

    The two signed payroll legs, their parent transaction, the work record,
    the originating employment contract/job, and the physical contribution
    must describe the same worker, workplace, world, time and paid amount.
    Read all of them through the caller's uncommitted SQLite writer so actual
    completion and the conditional fee remain atomic.
    """
    rows = c.execute("""SELECT * FROM production_payroll_attributions
        WHERE order_id=? AND world_id=? ORDER BY work_record_id""",
        (order.order_id, order.world_id)).fetchall()
    if not rows:
        return 0
    facility_row = c.execute("""SELECT * FROM organization_facilities
        WHERE facility_id=?""",(order.facility_id,)).fetchone()
    if facility_row is None:
        return 0
    facility = OrganizationFacility.model_validate_json(facility_row["facility_json"])
    if (facility.facility_id != facility_row["facility_id"]
        or facility.world_id != facility_row["world_id"]
        or facility.organization_id != facility_row["organization_id"]
        or facility.location_id != facility_row["location_id"]
        or facility.world_id != order.world_id
        or facility.organization_id != order.organization_id):
        return 0
    total = 0
    for a in rows:
        if (a["organization_id"] != order.organization_id
            or type(a["paid_minor"]) is not int or a["paid_minor"] < 0):
            return 0
        work_row = c.execute("""SELECT * FROM work_records
            WHERE work_record_id=?""",(a["work_record_id"],)).fetchone()
        labor_row = c.execute("""SELECT * FROM organization_labor_contributions
            WHERE contribution_id=?""",(a["contribution_id"],)).fetchone()
        if work_row is None or labor_row is None:
            return 0
        work = WorkRecord.model_validate_json(work_row["record_json"])
        labor = OrganizationLaborContribution.model_validate_json(
            labor_row["contribution_json"])
        if (work.work_record_id != work_row["work_record_id"]
            or work.world_id != work_row["world_id"]
            or work.contract_id != work_row["contract_id"]
            or work.idempotency_key != work_row["idempotency_key"]
            or labor.contribution_id != labor_row["contribution_id"]
            or labor.world_id != labor_row["world_id"]
            or labor.order_id != labor_row["order_id"]
            or labor.idempotency_key != labor_row["idempotency_key"]
            or work.world_id != order.world_id
            or labor.world_id != order.world_id
            or labor.organization_id != order.organization_id
            or labor.order_id != order.order_id
            or work.worker_character_id != labor.character_id
            or work.location_id != facility.location_id
            or work.duration_seconds != labor.duration_seconds
            or work.occurred_at != labor.occurred_at
            or work.wage_paid_minor != a["paid_minor"]):
            return 0
        try:
            contract = _signed_employment_contract(
                c, work.contract_id, order.world_id)
        except (ActionReservationError, ValueError):
            return 0
        if (contract.worker_character_id != work.worker_character_id
            or contract.employer_organization_id != order.organization_id
            or contract.employer_account_id != treasury_account_id
            or contract.worker_account_id == treasury_account_id
            or contract.location_id != work.location_id
            or contract.currency != currency
            or work.occurred_at < contract.started_at):
            return 0
        # Zero-wage work is real work but cannot independently finance a fee.
        if a["paid_minor"] == 0:
            if work.transaction_id is not None:
                return 0
            continue
        if not work.transaction_id:
            return 0
        tx_row = c.execute("""SELECT * FROM economic_transactions
            WHERE transaction_id=?""",(work.transaction_id,)).fetchone()
        if tx_row is None:
            return 0
        tx = EconomicTransaction.model_validate_json(tx_row["transaction_json"])
        if (tx.transaction_id != tx_row["transaction_id"]
            or tx.world_id != tx_row["world_id"]
            or tx.idempotency_key != tx_row["idempotency_key"]
            or tx.created_at.isoformat() != tx_row["created_at"]
            or tx.world_id != order.world_id
            or tx.kind != "wage_payment"
            or tx.currency != currency
            or tx.amount_minor != a["paid_minor"]
            or tx.debit_account_id != treasury_account_id
            or tx.credit_account_id != contract.worker_account_id
            or tx.reference_id != contract.contract_id
            or tx.idempotency_key != "payroll:" + work.idempotency_key
            or tx.created_at != work.occurred_at):
            return 0
        legs = c.execute("""SELECT * FROM economic_ledger_entries
            WHERE transaction_id=?""",(tx.transaction_id,)).fetchall()
        if len(legs) != 2:
            return 0
        signed = []
        for leg_row in legs:
            leg = EconomicLedgerEntry.model_validate_json(leg_row["entry_json"])
            if (leg.entry_id != leg_row["entry_id"]
                or leg.transaction_id != leg_row["transaction_id"]
                or leg.world_id != leg_row["world_id"]
                or leg.account_id != leg_row["account_id"]
                or leg.amount_minor != leg_row["amount_minor"]
                or leg.currency != leg_row["currency"]
                or leg.transaction_id != tx.transaction_id
                or leg.world_id != order.world_id
                or leg.currency != currency
                or leg.occurred_at != work.occurred_at):
                return 0
            signed.append((leg.account_id, leg.amount_minor))
        if sorted(signed) != sorted((
            (treasury_account_id, -a["paid_minor"]),
            (contract.worker_account_id, a["paid_minor"]),
        )):
            return 0
        total += a["paid_minor"]
    return total


def settle_verified_manager_service_in_transaction(
    store, c: sqlite3.Connection, *, order_id: str, manager_id: str,
    occurred_at: datetime, fee_minor: int = 20,
) -> ManagerFeeOutcome:
    """Returns one *durable* paid or explicit not-paid receipt.

    Called after real work, attributed payroll, production completion and before
    discrete loan dues, all within Core's single BEGIN IMMEDIATE.
    """
    if type(fee_minor) is not int or not 1 <= fee_minor <= 100 or not order_id or not manager_id:
        raise ActionReservationError("Unsupported management compensation terms.")
    c.execute("""CREATE TABLE IF NOT EXISTS verified_manager_fee_results_v1(
        order_id TEXT PRIMARY KEY, world_id TEXT NOT NULL,
        manager_id TEXT NOT NULL, fee_minor INTEGER NOT NULL,
        outcome_json TEXT NOT NULL)""")
    row=c.execute("""SELECT * FROM organization_production_orders
        WHERE order_id=?""",(order_id,)).fetchone()
    if row is None:
        raise ActionReservationError("Manager compensation requires an actual production order.")
    order=OrganizationProductionOrder.model_validate_json(row["order_json"])
    if (order.order_id != row["order_id"] or order.world_id != row["world_id"]
        or order.organization_id != row["organization_id"]
        or order.facility_id != row["facility_id"]
        or order.status.value != row["status"]):
        raise ActionReservationError("Management production SQL/JSON provenance mismatch.")
    if (order.status != OrganizationProductionStatus.COMPLETED or order.completed_at is None
        or order.completed_at > occurred_at):
        raise ActionReservationError("Management fee requires completed physical production.")
    # V1 binding is minted only at the accepted start; a historical order
    # cannot obtain a binding by trusting its unprotected event JSON.
    binding=load_production_starter_in_transaction(
        c,world_id=order.world_id,order_id=order_id)
    proven_manager_id=binding.starter_character_id if binding is not None else manager_id
    reason=None
    if binding is None:
        reason="unbound_legacy_order"
    else:
        try:
            verify_production_starter_in_transaction(
                c,world_id=order.world_id,order_id=order_id)
        except ProductionStarterProvenanceError:
            # Retain real starter identity for a durable *unpaid* audit receipt.
            # Never substitute the event actor (which Core may have supplied).
            reason="unverified_start_provenance"
        else:
            if manager_id != proven_manager_id:
                raise ActionReservationError("Requested manager is not the accepted production starter.")
    prior=c.execute("SELECT * FROM verified_manager_fee_results_v1 WHERE order_id=?",
                    (order_id,)).fetchone()
    if prior is not None:
        saved=json.loads(prior["outcome_json"])
        receipt=ManagerFeeOutcome(**{
            **saved,"occurred_at":datetime.fromisoformat(saved["occurred_at"])})
        if (receipt.paid and reason is not None):
            raise ActionReservationError("Cannot replay a paid fee with damaged starter provenance.")
        if (receipt.manager_id != proven_manager_id or receipt.fee_minor != fee_minor
            or receipt.occurred_at != occurred_at or receipt.world_id != prior["world_id"]
            or receipt.order_id != order_id
            or (manager_id != proven_manager_id
                and reason != "unverified_start_provenance")):
            raise ActionReservationError("Manager receipt replay changed terms or provenance.")
        return receipt
    org=OrganizationEngine._org(c,order.organization_id)
    if org.world_id != order.world_id:
        raise ActionReservationError("Manager claim has foreign-world organization.")
    # Sender is now the authoritative accepted manager, never mutable event JSON.
    manager_id=proven_manager_id
    wages=_verified_production_wages(
        c,order,org.treasury_account_id,org.currency)
    if reason is None and wages<fee_minor:
        reason="unverified_paid_labor"
    if reason is None:
        try:
            OrganizationEngine._manager(c,order.organization_id,manager_id)
        except OrganizationError:
            reason="manager_not_eligible"
    wallet=c.execute("""SELECT account_id FROM economic_accounts
        WHERE world_id=? AND account_type='character' AND owner_id=?
            AND currency=?""",(order.world_id,manager_id,org.currency)).fetchone()
    if reason is None and wallet is None:
        reason="manager_wallet_missing"
    if reason is None:
        treasury=_account(c,org.treasury_account_id)
        recipient=_account(c,wallet["account_id"])
        if (treasury.account_type.value!="organization"
            or treasury.owner_id!=org.organization_id
            or treasury.currency!=org.currency
            or recipient.account_type.value!="character"
            or recipient.owner_id!=manager_id
            or recipient.currency!=org.currency):
            raise ActionReservationError("Verified management payment account provenance mismatch.")
        if available_cash_in_transaction(c,order.world_id,treasury.account_id)<fee_minor:
            reason="insufficient_unreserved_cash"
    transaction=None
    if reason is None:
        # Do not initialize a second service/connection. EnterpriseEngine._settle
        # posts both journal legs and SQL/JSON balance updates on this writer.
        enterprise=object.__new__(EnterpriseEngine)
        enterprise.store=store
        transaction=enterprise._settle(
            c,order.world_id,treasury.account_id,recipient.account_id,
            fee_minor,"enterprise_operating_expense",
            f"verified-management:{order_id}",occurred_at,order_id)
        store._insert_event(c,WorldEvent(
            world_id=order.world_id,
            event_type=EventType.ECONOMIC_TRANSACTION_COMPLETED,
            occurred_at=occurred_at,actor_character_id=manager_id,
            payload={"transaction_id":transaction.transaction_id,
                     "kind":"enterprise_operating_expense",
                     "order_id":order_id,"fee_minor":fee_minor}))
    outcome=ManagerFeeOutcome(
        world_id=order.world_id,order_id=order_id,manager_id=manager_id,
        fee_minor=fee_minor,paid=transaction is not None,
        reason=reason, transaction_id=transaction.transaction_id if transaction else None,
        occurred_at=occurred_at)
    c.execute("""INSERT INTO verified_manager_fee_results_v1 VALUES(?,?,?,?,?)""",
        (order_id,order.world_id,manager_id,fee_minor,
         json.dumps({**asdict(outcome),"occurred_at":occurred_at.isoformat()},
                    sort_keys=True)))
    return outcome

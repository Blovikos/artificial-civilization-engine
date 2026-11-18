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
from app.domain.organization import OrganizationProductionOrder, OrganizationProductionStatus
from app.simulation.organizations import OrganizationEngine, OrganizationError
from app.simulation.economic_reservations import (
    ActionReservationError, _account, available_cash_in_transaction)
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
    prior = c.execute("SELECT * FROM verified_manager_fee_results_v1 WHERE order_id=?",
                      (order_id,)).fetchone()
    if prior is not None:
        receipt=ManagerFeeOutcome(**{
            **json.loads(prior["outcome_json"]),
            "occurred_at":datetime.fromisoformat(
                json.loads(prior["outcome_json"])["occurred_at"])})
        if (receipt.manager_id != manager_id or receipt.fee_minor != fee_minor
            or receipt.occurred_at != occurred_at or receipt.world_id != prior["world_id"]):
            raise ActionReservationError("Manager receipt replay changed terms.")
        return receipt
    row=c.execute("""SELECT order_json FROM organization_production_orders
        WHERE order_id=?""",(order_id,)).fetchone()
    if row is None:
        raise ActionReservationError("Manager compensation requires an actual production order.")
    order=OrganizationProductionOrder.model_validate_json(row["order_json"])
    if order.status != OrganizationProductionStatus.COMPLETED or order.completed_at is None:
        raise ActionReservationError("Management fee requires completed physical production.")
    org=OrganizationEngine._org(c,order.organization_id)
    if org.world_id != order.world_id:
        raise ActionReservationError("Manager claim has foreign-world organization.")
    # An order's actual starter, NOT any founder, must be the beneficiary.
    starter=False
    for e in c.execute("""SELECT event_json FROM world_events
        WHERE world_id=? AND event_type=?""",
        (order.world_id,EventType.ORGANIZATION_PRODUCTION_STARTED.value)):
        event=WorldEvent.model_validate_json(e["event_json"])
        if event.payload.get("order_id")==order_id and event.actor_character_id==manager_id:
            starter=True
            break
    if not starter:
        raise ActionReservationError("Manager did not personally start this production order.")
    reason=None
    wages=c.execute("""SELECT COALESCE(SUM(paid_minor),0) AS paid
        FROM production_payroll_attributions WHERE world_id=? AND order_id=?""",
        (order.world_id,order_id)).fetchone()["paid"]
    if int(wages)<fee_minor:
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

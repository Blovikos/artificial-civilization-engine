"""Verified firm-private operating cash history and conservative pricing signals.

Transactions and treasury balances come only from existing authoritative ledgers.
A snapshot is an observer record, never a new transfer, bankruptcy, or profit.
"""
from __future__ import annotations

import json
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.domain.economy import EconomicTransaction
from app.domain.enterprise import EnterpriseRequest, EnterpriseDecision
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.enterprise import EnterpriseEngine
from app.simulation.enterprise_cash_bridge import enterprise_cash_bridge
from app.simulation.local_adaptive_economy import AdaptiveEnterpriseProvider


class FirmCashClose(BaseModel):
    model_config = ConfigDict(extra="forbid")
    world_id: str
    organization_id: str
    day: int = Field(ge=0)
    treasury_minor: int = Field(ge=0)
    sales_minor: int = Field(ge=0)
    payroll_minor: int = Field(ge=0)
    other_operating_net_minor: int
    operating_net_minor: int
    financing_net_minor: int
    unclassified_net_minor: int
    total_net_minor: int
    changes_since_previous_minor: int
    cash_reconciles: bool
    # A cash warning is NOT negative net profit or legal insolvency.
    cash_pressure: bool


class FirmCashHistory:
    """A single firm's cumulative cash closes, idempotent per simulated day."""

    def __init__(self, store: SQLiteStore):
        self.store = store
        self.engine = EnterpriseEngine(store)
        with store._connect() as c:
            c.execute("""CREATE TABLE IF NOT EXISTS firm_cash_daily_closes(
                world_id TEXT NOT NULL,organization_id TEXT NOT NULL,
                local_day INTEGER NOT NULL,close_json TEXT NOT NULL,
                PRIMARY KEY(world_id,organization_id,local_day))""")

    def prior(self, world_id: str, organization_id: str, day: int) -> FirmCashClose | None:
        with self.store._connect() as c:
            row = c.execute("""SELECT close_json FROM firm_cash_daily_closes
                WHERE world_id=? AND organization_id=? AND local_day<?
                ORDER BY local_day DESC LIMIT 1""",(world_id,organization_id,day)).fetchone()
        return FirmCashClose.model_validate_json(row["close_json"]) if row else None

    def close(self, world_id: str, organization_id: str, day: int) -> FirmCashClose:
        if not world_id or not organization_id or type(day) is not int or day < 0:
            raise ValueError("Invalid firm cash close identifiers.")
        with self.store._connect() as c:
            old=c.execute("""SELECT close_json FROM firm_cash_daily_closes
                WHERE world_id=? AND organization_id=? AND local_day=?""",
                (world_id,organization_id,day)).fetchone()
            if old:
                return FirmCashClose.model_validate_json(old["close_json"])
            org=self.engine._org(c,organization_id)
            if org.world_id != world_id:
                raise ValueError("Firm cash history cannot cross worlds.")
            account=self.engine._account(c,org.treasury_account_id)
            rows=c.execute("""SELECT t.transaction_json FROM economic_ledger_entries e
                JOIN economic_transactions t ON t.transaction_id=e.transaction_id
                WHERE e.account_id=? ORDER BY t.created_at,t.transaction_id""",
                (account.account_id,)).fetchall()
        sales=payroll=other_operating=financing=unclassified=0
        from app.simulation.enterprise_cash_bridge import OPERATING_KINDS, FINANCING_KINDS
        for row in rows:
            tx=EconomicTransaction.model_validate_json(row["transaction_json"])
            if tx.world_id!=world_id or tx.currency!=org.currency:
                raise ValueError("Cross-world treasury entry.")
            if tx.credit_account_id==account.account_id:
                amount=tx.amount_minor
            elif tx.debit_account_id==account.account_id:
                amount=-tx.amount_minor
            else:
                raise ValueError("Unrelated treasury ledger entry.")
            if tx.kind=="enterprise_sale" and amount>0:
                sales+=amount
            elif tx.kind=="wage_payment" and amount<0:
                payroll+=-amount
            elif tx.kind in OPERATING_KINDS:
                other_operating+=amount
            elif tx.kind in FINANCING_KINDS:
                financing+=amount
            else:
                unclassified+=amount
        operating=sales-payroll+other_operating
        total=operating+financing+unclassified
        # Cross-check the same authoritative ledger against the shared cash bridge.
        audited=enterprise_cash_bridge(self.engine,organization_id)
        if (not audited.reconciles or total!=audited.net_flow_minor
                or operating!=audited.operating_net_minor
                or financing!=audited.financing_net_minor
                or unclassified!=audited.unclassified_net_minor
                or account.balance_minor!=audited.treasury_balance_minor):
            raise ValueError("Firm daily cash did not reconcile.")
        previous=self.prior(world_id,organization_id,day)
        delta=total-(previous.total_net_minor if previous is not None else 0)
        # Reserve sensitivity is a *liquidity warning* using real recent paid
        # wages, not an assertion that future payroll is owed or profitable.
        wage_window=payroll-(previous.payroll_minor if previous else 0)
        warning=(account.balance_minor < 2*wage_window
                 if wage_window>0 else account.balance_minor<100)
        snapshot=FirmCashClose(world_id=world_id,organization_id=organization_id,
            day=day,treasury_minor=account.balance_minor,sales_minor=sales,
            payroll_minor=payroll,other_operating_net_minor=other_operating,
            operating_net_minor=operating,financing_net_minor=financing,
            unclassified_net_minor=unclassified,total_net_minor=total,
            changes_since_previous_minor=delta,cash_reconciles=True,
            cash_pressure=warning)
        with self.store._connect() as c:
            c.execute("BEGIN IMMEDIATE")
            c.execute("""INSERT OR IGNORE INTO firm_cash_daily_closes
                VALUES(?,?,?,?)""",(world_id,organization_id,day,
                                      snapshot.model_dump_json()))
            record=c.execute("""SELECT close_json FROM firm_cash_daily_closes
                WHERE world_id=? AND organization_id=? AND local_day=?""",
                (world_id,organization_id,day)).fetchone()
        return FirmCashClose.model_validate_json(record["close_json"])


class OwnCashAdaptiveProvider:
    """Offer-price proposal depends only on own *previously closed* cash data."""

    def __init__(self, history: FirmCashHistory, world_id: str,
                 output_resource_type: str, initial_price_minor: int=95,
                 price_step_minor: int=5, *, paired_order=None):
        if type(price_step_minor) is not int or not 1<=price_step_minor<=20:
            raise ValueError("Price adjustment step must be 1-20 minor units.")
        self.history=history
        self.world_id=world_id
        self.output_resource_type=output_resource_type
        self.initial_price_minor=initial_price_minor
        self.price_step_minor=price_step_minor
        self.paired_order=paired_order

    def decide(self, request: EnterpriseRequest) -> EnterpriseDecision:
        if request.organization_status!="active":
            return EnterpriseDecision(action="no_action",rationale="Inactive organization.")
        # The firm sees only its own prior closes and current local public demand.
        # Never inspect a foreign company, household wallet or today's future sales.
        with self.history.store._connect() as c:
            row=c.execute("SELECT 1 FROM organizations WHERE organization_id=? AND world_id=?",
                          (request.organization_id,self.world_id)).fetchone()
            if row is None:
                raise ValueError("Firm provider world does not match request.")
        # Query only this firm's last two completed daily closes, never a
        # different firm's ledger or today's uncommitted trading outcome.
        with self.history.store._connect() as c:
            rows=c.execute("""SELECT close_json FROM firm_cash_daily_closes
                WHERE world_id=? AND organization_id=?
                ORDER BY local_day DESC LIMIT 2""",
                (self.world_id,request.organization_id)).fetchall()
        closes=[FirmCashClose.model_validate_json(row["close_json"]) for row in rows]
        prev=closes[0] if closes else None
        previous_sales=(closes[1].sales_minor if len(closes)>1 else 0)
        recent_sales=(prev.sales_minor-previous_sales if prev else 0)
        if recent_sales<0:
            raise ValueError("Cumulative firm sales cannot decrease.")
        stagnant=(prev is not None and recent_sales==0)
        # Only reduce the *asking* quote; do not assert positive margins or
        # guarantee that discounts will clear the market.
        quote=(max(1,self.initial_price_minor-self.price_step_minor)
               if prev is not None and prev.cash_pressure and stagnant
               else self.initial_price_minor)
        # Under an evidenced dry spell, adjust even an existing own offer:
        # the legacy low-liquidity quote could otherwise remain unchanged.
        if prev is not None and prev.cash_pressure and stagnant and request.facility_ids:
            ceilings=[int(d["max_unit_price_minor"]) for d in request.local_demand
                      if d["resource_type"]==self.output_resource_type]
            if ceilings:
                price=max(1,min(quote,min(ceilings)))
                own=[o for o in request.owned_active_offers
                     if o["resource_type"]==self.output_resource_type
                     and o["remaining_quantity"]>0]
                ordered_own = (
                    self.paired_order.sort_owned_offer_views(own, request.local_offers)
                    if self.paired_order is not None
                    else sorted(own,key=lambda o:o["offer_id"])
                )
                for offer in ordered_own:
                    if offer["unit_price_minor"]!=price:
                        return EnterpriseDecision(action="reprice",
                            offer_id=offer["offer_id"],unit_price_minor=price,
                            rationale="Own cash pressure and sale-free close: bounded price cut.")
        baseline=AdaptiveEnterpriseProvider(
            self.output_resource_type,quote,paired_order=self.paired_order)
        decision=baseline.decide(request)
        if prev is not None and prev.cash_pressure and stagnant and decision.action in ("list","reprice"):
            ceilings=[int(d["max_unit_price_minor"]) for d in request.local_demand
                      if d["resource_type"]==self.output_resource_type]
            price=max(1,min(quote,min(ceilings))) if ceilings else quote
            decision=decision.model_copy(update={"unit_price_minor":price,
                "rationale":"Own cash pressure and sale-free close: bounded local quote."})
        return decision

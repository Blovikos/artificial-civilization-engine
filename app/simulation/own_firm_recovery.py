"""Private, evidence-backed anti-crisis strategy for an operating ACE firm.

Decisions remain proposals. The authoritative engine validates manager identity,
time, production pauses, real trades, debt and cash settlements.
"""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from app.domain.enterprise import EnterpriseDecision, EnterpriseRequest
from app.simulation.firm_cash_resilience import FirmCashClose, FirmCashHistory, OwnCashAdaptiveProvider


class OwnRecoveryEvidence(BaseModel):
    model_config=ConfigDict(extra="forbid")
    organization_id: str
    completed_closes: int=Field(ge=0,le=3)
    last_period_sales_minor: int=Field(ge=0)
    last_period_operating_net_minor: int
    consecutive_negative_operating_periods: int=Field(ge=0,le=3)
    latest_cash_pressure: bool
    manager_paused: bool
    unpaid_default: bool
    recommended_action: str


class OwnFirmRecoveryProvider:
    """Uses at most three *own* completed closes, never other firms' data.

    Two successive operating cash deficits plus cash-pressure allow a manager
    to pause NEW production. Recovery requires cash-pressure relief, real
    recent receipts and two nonnegative operating periods. During pause the
    firm still markets its own inventory; this policy cannot mint recovery.
    """

    def __init__(self, history: FirmCashHistory, world_id: str,
                 output_resource_type: str, initial_price_minor: int=95,
                 *, paired_order=None):
        self.history=history
        self.world_id=world_id
        self.markets=OwnCashAdaptiveProvider(
            history,world_id,output_resource_type,initial_price_minor,
            paired_order=paired_order)

    def _own_closes(self, organization_id: str) -> list[FirmCashClose]:
        with self.history.store._connect() as c:
            row=c.execute("""SELECT 1 FROM organizations
                WHERE world_id=? AND organization_id=?""",
                (self.world_id,organization_id)).fetchone()
            if row is None:
                raise ValueError("A manager cannot read another world's firm history.")
            rows=c.execute("""SELECT close_json FROM firm_cash_daily_closes
                WHERE world_id=? AND organization_id=?
                ORDER BY local_day DESC LIMIT 3""",
                (self.world_id,organization_id)).fetchall()
        closes=[FirmCashClose.model_validate_json(row["close_json"])
                for row in rows]
        if any(not c.cash_reconciles for c in closes):
            raise ValueError("A strategy cannot consume unaudited firm cash.")
        return closes

    def evidence(self, request: EnterpriseRequest) -> OwnRecoveryEvidence:
        closes=self._own_closes(request.organization_id)
        periods=[]
        for idx,close in enumerate(closes):
            prior=closes[idx+1] if idx+1<len(closes) else None
            if prior is None:
                # The first close contains genuine opening financing; its
                # cumulative operating net is observable but not a verified
                # full daily difference if earlier closes were not retained.
                break
            if close.day<=prior.day:
                raise ValueError("Firm closes must be chronologically increasing.")
            sale_delta=close.sales_minor-prior.sales_minor
            operating_delta=close.operating_net_minor-prior.operating_net_minor
            if sale_delta<0:
                raise ValueError("Cumulative sales cannot go backwards.")
            periods.append((sale_delta,operating_delta))
        negative=0
        for _,operating in periods:
            if operating<0:
                negative+=1
            else:
                break
        cash_pressure=closes[0].cash_pressure if closes else False
        paused=bool(request.own_production_continuity.get("manager_paused",False))
        defaulted=bool(request.own_debt_exposure.get("credit_frozen",False))
        sales=periods[0][0] if periods else 0
        operating=periods[0][1] if periods else 0
        action="market"
        if paused:
            if (not defaulted and not cash_pressure
                    and len(periods)>=2 and sales>0
                    and all(delta>=0 for _,delta in periods[:2])):
                action="resume_production"
        elif (not defaulted and cash_pressure and negative>=2):
            action="pause_production"
        return OwnRecoveryEvidence(
            organization_id=request.organization_id,
            completed_closes=len(closes),
            last_period_sales_minor=sales,
            last_period_operating_net_minor=operating,
            consecutive_negative_operating_periods=negative,
            latest_cash_pressure=cash_pressure,
            manager_paused=paused,unpaid_default=defaulted,
            recommended_action=action)

    def decide(self, request: EnterpriseRequest) -> EnterpriseDecision:
        if request.organization_status!="active":
            return EnterpriseDecision(action="no_action",
                                      rationale="No active operational authority.")
        signal=self.evidence(request)
        if signal.recommended_action=="pause_production":
            return EnterpriseDecision(action="pause_production",
                production_policy_reason="Own committed cash closes show recurring outflows and low liquidity.",
                rationale="Limit new production while allowing sales and debt service.")
        if signal.recommended_action=="resume_production":
            return EnterpriseDecision(action="resume_production",
                production_policy_reason="Own paid sales and operating cash have stabilized.",
                rationale="Resume optional new orders; transaction authority still applies.")
        # A paused or defaulted firm can still sell owned merchandise.
        return self.markets.decide(request)

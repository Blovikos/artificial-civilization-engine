"""Verified completed-production management compensation, not invented profit.

A founder/manager may earn a fixed small service fee only for a physical
production order they demonstrably started which was completed by real paid
labor. The company treasury funds it. No project cash, input or wages are minted.
"""
from __future__ import annotations
from datetime import datetime

from app.domain.models import WorldEvent, EventType
from app.domain.organization import OrganizationProductionOrder, OrganizationProductionStatus, OrganizationRole, OrganizationMembership, Organization
from app.domain.economy import EconomicAccountType
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.organizations import OrganizationEngine
from app.simulation.economy import EconomicEngine, EconomicError


class ManagerServiceError(ValueError):
    pass


class VerifiedManagerServicePay:
    """Verified completed production compensation, ledger-idempotent.

    Default fee stays 20; counterfactual fee cannot exceed verified paid labor
    on that particular completed production order.
    """

    FEE_MINOR=20

    def __init__(self,store: SQLiteStore, *, fee_minor: int=20):
        if type(fee_minor) is not int or not 1 <= fee_minor <= 100:
            raise ValueError("Management fee must be 1–100 minor units.")
        self.FEE_MINOR=fee_minor
        self.store=store
        self.economy=EconomicEngine(store)

    def pay_completed_order(self,order_id: str,manager_id: str,at: datetime):
        with self.store._connect() as c:
            row=c.execute("SELECT order_json FROM organization_production_orders WHERE order_id=?",
                          (order_id,)).fetchone()
            if row is None:
                raise ManagerServiceError("Production order does not exist.")
            order=OrganizationProductionOrder.model_validate_json(row["order_json"])
            if order.status!=OrganizationProductionStatus.COMPLETED:
                raise ManagerServiceError("Only completed production can pay a management fee.")
            # A domain-completed order is insufficient: it might have received
            # only unpaid manual labor contributions. Require actual money paid
            # to its workers, durably attributed to this exact order.
            wages=c.execute("""SELECT COALESCE(SUM(paid_minor),0) AS paid
                FROM production_payroll_attributions WHERE order_id=? AND world_id=?""",
                (order_id,order.world_id)).fetchone()
            if wages is None or int(wages["paid"])<self.FEE_MINOR:
                raise ManagerServiceError("Production lacks verified paid labor.")
            organization=OrganizationEngine._org(c,order.organization_id)
            membership=OrganizationEngine._manager(c,order.organization_id,manager_id)
            # The actual starter is documented by a committed domain event;
            # founder status alone is not a right to claim another manager's fee.
            recorded=False
            for eventrow in c.execute("""SELECT event_json FROM world_events WHERE
                    world_id=? AND event_type=?""",
                    (order.world_id,EventType.ORGANIZATION_PRODUCTION_STARTED.value)):
                event=WorldEvent.model_validate_json(eventrow["event_json"])
                if (event.actor_character_id==manager_id
                        and event.payload.get("order_id")==order_id):
                    recorded=True
                    break
            if not recorded:
                raise ManagerServiceError("Manager did not start this production order.")
            if organization.world_id!=order.world_id:
                raise ManagerServiceError("Mismatched world in management claim.")
            wallet=c.execute("""SELECT account_id FROM economic_accounts
                WHERE world_id=? AND account_type='character' AND owner_id=?
                AND currency=?""",(order.world_id,manager_id,organization.currency)).fetchone()
            if wallet is None:
                raise ManagerServiceError("Manager has no personal wallet in company currency.")
        # Invariant checks above concern immutable completed order/event identity.
        # The economic transfer itself is one atomic, replay-safe double-entry
        # transaction; if interrupted, retry returns that same transaction.
        return self.economy._transfer(order.world_id,organization.treasury_account_id,
            wallet["account_id"],self.FEE_MINOR,
            f"verified-management:{order_id}","enterprise_operating_expense",at)

"""Local enterprise commerce, expenses, solvency and provider-gated operations.

All market and money mutations run under one SQLite IMMEDIATE transaction.
Organization managers decide; provider output is only a candidate.
"""
from datetime import datetime
from contextlib import nullcontext
from uuid import uuid4

from app.domain.economy import (
    EconomicAccount, EconomicAccountType, EconomicLedgerEntry, EconomicTransaction,
)
from app.domain.enterprise import (
    EnterpriseOffer, EnterpriseOfferStatus, EnterprisePurchase, EnterpriseCashFlow,
    EnterpriseDecision, EnterpriseRequest, EnterpriseDecisionProvider, EnterpriseCostReport,
)
from app.domain.inventory import ResourceStack
from app.domain.models import CharacterState, EventType, WorldEvent
from app.domain.organization import (
    Organization, OrganizationStatus, OrganizationResourceStack,
    OrganizationProductionOrder, OrganizationProductionStatus,
)
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.organizations import OrganizationEngine, OrganizationError


class EnterpriseError(ValueError):
    """Authoritative domain failure with a non-sensitive stable code."""

    def __init__(self, message: str, code: str = "domain_rejection"):
        super().__init__(message)
        self.code = code


class EnterpriseEngine:
    """Persistent enterprise market and operational accounting."""

    def __init__(self, store: SQLiteStore):
        self.store = store
        with store._connect() as c:
            c.execute("""CREATE TABLE IF NOT EXISTS enterprise_offers(
                offer_id TEXT PRIMARY KEY, world_id TEXT NOT NULL,
                seller_organization_id TEXT NOT NULL, stack_id TEXT NOT NULL,
                location_id TEXT NOT NULL, status TEXT NOT NULL, offer_json TEXT NOT NULL, idempotency_key TEXT)""")
            columns={row["name"] for row in c.execute("PRAGMA table_info(enterprise_offers)")}
            if "idempotency_key" not in columns:
                c.execute("ALTER TABLE enterprise_offers ADD COLUMN idempotency_key TEXT")
            c.execute("""CREATE UNIQUE INDEX IF NOT EXISTS idx_enterprise_offer_key
                ON enterprise_offers(world_id,idempotency_key) WHERE idempotency_key IS NOT NULL""")
            c.execute("""CREATE INDEX IF NOT EXISTS idx_enterprise_offers_location
                ON enterprise_offers(world_id,location_id,status)""")
            c.execute("""CREATE TABLE IF NOT EXISTS enterprise_purchases(
                purchase_id TEXT PRIMARY KEY, world_id TEXT NOT NULL, offer_id TEXT NOT NULL,
                idempotency_key TEXT NOT NULL, purchase_json TEXT NOT NULL,
                UNIQUE(world_id,idempotency_key))""")
            c.execute("""CREATE TABLE IF NOT EXISTS enterprise_reserve_policies(
                organization_id TEXT PRIMARY KEY, reserve_target_minor INTEGER NOT NULL CHECK(reserve_target_minor>=0))""")

    @staticmethod
    def _org(c, organization_id):
        return OrganizationEngine._org(c, organization_id)

    @staticmethod
    def _manager(c, organization_id, actor_id):
        OrganizationEngine._manager(c, organization_id, actor_id)

    @staticmethod
    def _account(c, account_id):
        row = c.execute("SELECT account_json FROM economic_accounts WHERE account_id=?", (account_id,)).fetchone()
        if row is None:
            raise EnterpriseError("Economic account does not exist.")
        return EconomicAccount.model_validate_json(row["account_json"])

    @staticmethod
    def _stack(c, stack_id):
        row = c.execute("SELECT stack_json FROM organization_resources WHERE stack_id=?", (stack_id,)).fetchone()
        if row is None:
            raise EnterpriseError("Organization stock does not exist.")
        return OrganizationResourceStack.model_validate_json(row["stack_json"])

    @staticmethod
    def _offer(c, offer_id):
        row = c.execute("SELECT offer_json FROM enterprise_offers WHERE offer_id=?", (offer_id,)).fetchone()
        if row is None:
            raise EnterpriseError("Enterprise offer does not exist.")
        return EnterpriseOffer.model_validate_json(row["offer_json"])

    @staticmethod
    def _active_reservations(c, stack_id):
        production = c.execute(
            "SELECT COALESCE(SUM(quantity),0) AS q FROM organization_production_reservations WHERE stack_id=?",
            (stack_id,),
        ).fetchone()["q"]
        offers = c.execute(
            "SELECT offer_json FROM enterprise_offers WHERE stack_id=? AND status='active'",
            (stack_id,),
        ).fetchall()
        freight=0
        if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='freight_agreements'").fetchone():
            from app.domain.freight import FreightAgreement, FreightStatus
            contracts=c.execute(
                "SELECT agreement_json FROM freight_agreements WHERE status IN ('offered','funded')",
            ).fetchall()
            freight=sum(a.quantity for row in contracts
                if (a:=FreightAgreement.model_validate_json(row["agreement_json"])).stack_id==stack_id)
        held = 0
        if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='economic_action_materials_v1'").fetchone():
            held = c.execute("""SELECT COALESCE(SUM(quantity),0) AS q
                FROM economic_action_materials_v1 WHERE kind='organization' AND stack_id=? AND state='active'""",
                (stack_id,)).fetchone()["q"]
        return int(production) + freight + int(held) + sum(
            EnterpriseOffer.model_validate_json(row["offer_json"]).remaining_quantity
            for row in offers
        )

    def _audit(self, c, org, event, actor_id, at, payload, location_id=None):
        self.store._insert_event(c, WorldEvent(
            world_id=org.world_id, event_type=event, occurred_at=at,
            actor_character_id=actor_id, location_id=location_id,
            payload={"organization_id":org.organization_id, **payload},
        ))

    def list_offers(self, world_id, location_id=None, active_only=True):
        query = "SELECT offer_json FROM enterprise_offers WHERE world_id=?"
        params = [world_id]
        if location_id is not None:
            query += " AND location_id=?"
            params.append(location_id)
        if active_only:
            query += " AND status='active'"
        query += " ORDER BY rowid"
        with self.store._connect() as c:
            return [EnterpriseOffer.model_validate_json(row["offer_json"]) for row in c.execute(query, params)]

    def get_offer(self, offer_id):
        with self.store._connect() as c:
            row = c.execute("SELECT offer_json FROM enterprise_offers WHERE offer_id=?", (offer_id,)).fetchone()
            return EnterpriseOffer.model_validate_json(row["offer_json"]) if row else None

    def post_offer(self, organization_id, actor_id, stack_id, quantity, unit_price_minor, occurred_at, idempotency_key=None):
        if type(quantity) is not int or quantity <= 0 or type(unit_price_minor) is not int or unit_price_minor <= 0:
            raise EnterpriseError("Quantity and unit price must be positive integers.")
        with self.store._connect() as c:
            c.execute("BEGIN IMMEDIATE")
            org = self._org(c, organization_id)
            self._manager(c, organization_id, actor_id)
            if idempotency_key is not None:
                if not idempotency_key or len(idempotency_key)>200:
                    raise EnterpriseError("Invalid offer idempotency key.")
                row=c.execute("SELECT offer_json FROM enterprise_offers WHERE world_id=? AND idempotency_key=?",
                    (org.world_id,idempotency_key)).fetchone()
                if row:
                    old=EnterpriseOffer.model_validate_json(row["offer_json"])
                    if (old.seller_organization_id,old.stack_id,old.quantity,old.unit_price_minor)!=(
                            organization_id,stack_id,quantity,unit_price_minor):
                        raise EnterpriseError("Offer idempotency key reused with different details.")
                    return old
            if org.status == OrganizationStatus.DISSOLVED:
                raise EnterpriseError("Dissolved organizations cannot trade.")
            stack = self._stack(c, stack_id)
            if stack.organization_id != org.organization_id or stack.world_id != org.world_id:
                raise EnterpriseError("Seller does not own the stock.")
            facility = c.execute(
                "SELECT 1 FROM organization_facilities WHERE organization_id=? AND location_id=? AND active=1",
                (organization_id,stack.location_id),
            ).fetchone()
            if facility is None:
                raise EnterpriseError("Stock must be held at an active seller facility.")
            if quantity > stack.quantity - self._active_reservations(c,stack_id):
                raise EnterpriseError("Insufficient unreserved stock.", code="stock_reserved")
            offer = EnterpriseOffer(world_id=org.world_id,seller_organization_id=organization_id,
                stack_id=stack.stack_id,location_id=stack.location_id,resource_type=stack.resource_type,
                name=stack.name,unit=stack.unit,quantity=quantity,remaining_quantity=quantity,
                unit_price_minor=unit_price_minor,currency=org.currency,created_at=occurred_at,updated_at=occurred_at,
                idempotency_key=idempotency_key)
            c.execute("INSERT INTO enterprise_offers VALUES(?,?,?,?,?,?,?,?)",
                (offer.offer_id,org.world_id,organization_id,stack_id,stack.location_id,offer.status.value,offer.model_dump_json(),idempotency_key))
            self._audit(c,org,EventType.ENTERPRISE_OFFER_POSTED,actor_id,occurred_at,
                {"offer_id":offer.offer_id,"stack_id":stack_id,"quantity":quantity,
                 "unit_price_minor":unit_price_minor},stack.location_id)
            return offer

    def cancel_offer(self, offer_id, actor_id, occurred_at):
        with self.store._connect() as c:
            c.execute("BEGIN IMMEDIATE")
            offer=self._offer(c,offer_id)
            org=self._org(c,offer.seller_organization_id)
            self._manager(c,org.organization_id,actor_id)
            if offer.status != EnterpriseOfferStatus.ACTIVE:
                raise EnterpriseError("Only active offers can be cancelled.",code="offer_inactive")
            changed=offer.model_copy(update={"status":EnterpriseOfferStatus.CANCELLED,"updated_at":occurred_at})
            c.execute("UPDATE enterprise_offers SET status=?,offer_json=? WHERE offer_id=?",
                (changed.status.value,changed.model_dump_json(),offer_id))
            self._audit(c,org,EventType.ENTERPRISE_OFFER_CANCELLED,actor_id,occurred_at,
                {"offer_id":offer_id},offer.location_id)
            return changed

    def reprice_offer(self, offer_id, actor_id, unit_price_minor, occurred_at):
        """Transactional public price update; existing stock reservation is unchanged."""
        if type(unit_price_minor) is not int or unit_price_minor<=0:
            raise EnterpriseError("Offer price must be a positive integer.", code="invalid_price")
        with self.store._connect() as c:
            c.execute("BEGIN IMMEDIATE")
            offer=self._offer(c,offer_id)
            org=self._org(c,offer.seller_organization_id)
            self._manager(c,org.organization_id,actor_id)
            if offer.status!=EnterpriseOfferStatus.ACTIVE:
                raise EnterpriseError("Only active offers can be repriced.",code="offer_inactive")
            changed=offer.model_copy(update={
                "unit_price_minor":unit_price_minor,"updated_at":occurred_at,
            })
            c.execute("UPDATE enterprise_offers SET offer_json=? WHERE offer_id=?",
                      (changed.model_dump_json(),offer_id))
            self._audit(c,org,EventType.ENTERPRISE_OFFER_REPRICED,actor_id,occurred_at,
                        {"offer_id":offer.offer_id,"old_price_minor":offer.unit_price_minor,
                         "unit_price_minor":unit_price_minor},offer.location_id)
            return changed

    def _settle(self,c,world_id,debit_id,credit_id,amount,kind,key,at,reference_id):
        if type(amount) is not int or amount<=0 or not key or len(key)>200:
            raise EnterpriseError("Payment requires a positive integer amount and valid idempotency key.")
        if debit_id==credit_id:
            raise EnterpriseError("Economic transfer cannot pay the same account.")
        debit=self._account(c,debit_id)
        credit=self._account(c,credit_id)
        if debit.world_id!=world_id or credit.world_id!=world_id or debit.currency!=credit.currency:
            raise EnterpriseError("Payment accounts must belong to one world and currency.")
        if not debit.allow_overdraft:
            from app.simulation.economic_reservations import available_cash_in_transaction
            if available_cash_in_transaction(c,world_id,debit_id)<amount:
                raise EnterpriseError("Insufficient unreserved treasury or buyer funds.")
        if debit.balance_minor<amount and not debit.allow_overdraft:
            raise EnterpriseError("Insufficient treasury or buyer funds.")
        if c.execute("SELECT 1 FROM economic_transactions WHERE world_id=? AND idempotency_key=?", (world_id,key)).fetchone():
            raise EnterpriseError("Economic transaction key already exists without matching operation.")
        tx=EconomicTransaction(world_id=world_id,kind=kind,currency=debit.currency,
            amount_minor=amount,debit_account_id=debit_id,credit_account_id=credit_id,
            reference_id=reference_id,idempotency_key=key,created_at=at)
        for account,delta in ((debit,-amount),(credit,amount)):
            account.balance_minor+=delta
            c.execute("UPDATE economic_accounts SET balance_minor=?,account_json=? WHERE account_id=?",
                (account.balance_minor,account.model_dump_json(),account.account_id))
            entry=EconomicLedgerEntry(transaction_id=tx.transaction_id,world_id=world_id,
                account_id=account.account_id,amount_minor=delta,currency=tx.currency,occurred_at=at)
            c.execute("INSERT INTO economic_ledger_entries VALUES(?,?,?,?,?,?,?)",
                (entry.entry_id,tx.transaction_id,world_id,account.account_id,delta,tx.currency,entry.model_dump_json()))
        c.execute("INSERT INTO economic_transactions VALUES(?,?,?,?,?)",
            (tx.transaction_id,world_id,key,at.isoformat(),tx.model_dump_json()))
        return tx

    def purchase(self, offer_id, buyer_character_id, quantity, occurred_at, idempotency_key,
                 buyer_organization_id=None, facility_id=None, *, _connection=None):
        if type(quantity) is not int or quantity<=0 or not idempotency_key or len(idempotency_key)>175:
            raise EnterpriseError("Purchase requires a positive integer quantity and valid idempotency key.")
        with (nullcontext(_connection) if _connection is not None
              else self.store._connect()) as c:
            if _connection is None:
                c.execute("BEGIN IMMEDIATE")
            elif not c.in_transaction:
                raise EnterpriseError("Shared-writer purchase needs active Core transaction.")
            offer=self._offer(c,offer_id)
            old=c.execute("SELECT purchase_json FROM enterprise_purchases WHERE world_id=? AND idempotency_key=?",
                (offer.world_id,idempotency_key)).fetchone()
            if old:
                purchase=EnterprisePurchase.model_validate_json(old["purchase_json"])
                if (purchase.offer_id,purchase.buyer_character_id,purchase.buyer_organization_id,purchase.receiving_facility_id,purchase.quantity)!=(
                        offer_id,buyer_character_id,buyer_organization_id,facility_id,quantity):
                    raise EnterpriseError("Idempotency key reused for different purchase.")
                return purchase
            seller=self._org(c,offer.seller_organization_id)
            if seller.status==OrganizationStatus.DISSOLVED or offer.status!=EnterpriseOfferStatus.ACTIVE:
                raise EnterpriseError("Offer is no longer available.")
            if quantity>offer.remaining_quantity:
                raise EnterpriseError("Purchase exceeds available offer quantity.")
            buyer_row=c.execute(
                "SELECT state_json FROM character_snapshots WHERE world_id=? AND character_id=?",
                (offer.world_id,buyer_character_id)).fetchone()
            if not buyer_row:
                raise EnterpriseError("Buyer must exist in this world.")
            buyer=CharacterState.model_validate_json(buyer_row["state_json"])
            if buyer.body.location_id!=offer.location_id:
                raise EnterpriseError("Buyer must be at the offer location.")
            if buyer_organization_id:
                if buyer_organization_id==seller.organization_id:
                    raise EnterpriseError("An organization cannot purchase its own offer.")
                purchaser=self._org(c,buyer_organization_id)
                self._manager(c,buyer_organization_id,buyer_character_id)
                if purchaser.world_id!=offer.world_id or purchaser.status!=OrganizationStatus.ACTIVE:
                    raise EnterpriseError("Buying organization must be active in this world.")
                # The loan-default restriction is checked in this very
                # purchase transaction, after replay lookup and before settlement.
                # Do not block ongoing own sales, wages, or contracted repayments.
                from app.simulation.enterprise_debt_exposure import own_debt_exposure
                if own_debt_exposure(c,offer.world_id,buyer_organization_id,
                                     occurred_at).discretionary_procurement_frozen:
                    raise EnterpriseError(
                        "Defaulted firm cannot place discretionary new procurement.",
                        code="default_procurement_frozen")
                facility_row=c.execute(
                    "SELECT location_id FROM organization_facilities WHERE facility_id=? AND organization_id=? AND active=1",
                    (facility_id,buyer_organization_id)).fetchone()
                if facility_row is None or facility_row["location_id"]!=offer.location_id:
                    raise EnterpriseError("Procurement requires an active co-located buyer facility.")
                buyer_account_id=purchaser.treasury_account_id
            else:
                if facility_id is not None:
                    raise EnterpriseError("Personal purchases cannot specify an organization facility.")
                row=c.execute("""SELECT account_id FROM economic_accounts
                    WHERE world_id=? AND account_type='character' AND owner_id=? AND currency=?""",
                    (offer.world_id,buyer_character_id,offer.currency)).fetchone()
                if row is None:
                    raise EnterpriseError("Buyer must have a wallet in the offer currency.")
                buyer_account_id=row["account_id"]
            stack=self._stack(c,offer.stack_id)
            if stack.organization_id!=seller.organization_id or stack.quantity<quantity:
                raise EnterpriseError("Seller inventory is insufficient.")
            if stack.location_id!=offer.location_id:
                raise EnterpriseError("Seller inventory has moved.")
            remaining=offer.remaining_quantity-quantity
            if stack.quantity-quantity<self._active_reservations(c,stack.stack_id)-quantity:
                raise EnterpriseError("Sale would consume other reserved stock.")
            amount=quantity*offer.unit_price_minor
            tx=self._settle(c,offer.world_id,buyer_account_id,seller.treasury_account_id,
                amount,"enterprise_sale",f"enterprise-sale:{idempotency_key}",occurred_at,offer_id)
            left=stack.quantity-quantity
            sold_cost=(stack.inventory_cost_minor*quantity//stack.quantity
                if left else stack.inventory_cost_minor) if stack.inventory_cost_minor is not None else None
            if left:
                modified=stack.model_copy(update={"quantity":left,"updated_at":occurred_at,
                    "inventory_cost_minor":(stack.inventory_cost_minor-sold_cost
                        if sold_cost is not None else None)})
                c.execute("UPDATE organization_resources SET quantity=?,stack_json=? WHERE stack_id=?",
                    (left,modified.model_dump_json(),stack.stack_id))
            else:
                c.execute("DELETE FROM organization_resources WHERE stack_id=?", (stack.stack_id,))
            if buyer_organization_id:
                received=OrganizationResourceStack(world_id=offer.world_id,
                    organization_id=buyer_organization_id,location_id=offer.location_id,
                    resource_type=stack.resource_type,name=stack.name,quantity=quantity,unit=stack.unit,
                    inventory_cost_minor=amount,created_at=occurred_at,updated_at=occurred_at)
                c.execute("INSERT INTO organization_resources VALUES(?,?,?,?,?,?,?)",
                    (received.stack_id,received.world_id,received.organization_id,received.location_id,
                     received.resource_type,quantity,received.model_dump_json()))
            else:
                received=ResourceStack(world_id=offer.world_id,location_id=offer.location_id,
                    resource_type=stack.resource_type,name=stack.name,quantity=quantity,
                    unit=stack.unit,owner_character_id=buyer_character_id,is_carried=True,
                    created_at=occurred_at,updated_at=occurred_at)
                c.execute("""INSERT INTO resource_stacks(
                    stack_id,world_id,location_id,owner_character_id,is_carried,
                    resource_type,quantity,stack_json) VALUES(?,?,?,?,?,?,?,?)""",
                    (received.stack_id,offer.world_id,offer.location_id,buyer_character_id,1,
                     stack.resource_type,quantity,received.model_dump_json()))
            status=EnterpriseOfferStatus.SOLD if not remaining else EnterpriseOfferStatus.ACTIVE
            changed=offer.model_copy(update={"remaining_quantity":remaining,"status":status,"updated_at":occurred_at})
            c.execute("UPDATE enterprise_offers SET status=?,offer_json=? WHERE offer_id=?",
                (status.value,changed.model_dump_json(),offer_id))
            purchase=EnterprisePurchase(world_id=offer.world_id,offer_id=offer_id,
                buyer_character_id=buyer_character_id,buyer_organization_id=buyer_organization_id,
                receiving_facility_id=facility_id,quantity=quantity,amount_minor=amount,transaction_id=tx.transaction_id,
                received_stack_id=received.stack_id,seller_inventory_cost_minor=sold_cost,
                idempotency_key=idempotency_key,occurred_at=occurred_at)
            c.execute("INSERT INTO enterprise_purchases VALUES(?,?,?,?,?)",
                (purchase.purchase_id,offer.world_id,offer_id,idempotency_key,purchase.model_dump_json()))
            self._audit(c,seller,EventType.ENTERPRISE_SALE_COMPLETED,buyer_character_id,occurred_at,
                {"offer_id":offer_id,"purchase_id":purchase.purchase_id,"buyer_organization_id":buyer_organization_id,
                 "quantity":quantity,"amount_minor":amount,"transaction_id":tx.transaction_id},offer.location_id)
            return purchase

    def pay_expense(self, organization_id, actor_id, destination_system_account_id,
                    amount_minor, reason, occurred_at, idempotency_key):
        if not idempotency_key or len(idempotency_key)>175:
            raise EnterpriseError("Operating expense requires a valid idempotency key.")
        if not reason or not reason.strip():
            raise EnterpriseError("Operating expense must have an audit reason.")
        if len(reason)>240:
            raise EnterpriseError("Operating expense reason is too long.")
        with self.store._connect() as c:
            c.execute("BEGIN IMMEDIATE")
            org=self._org(c,organization_id)
            self._manager(c,organization_id,actor_id)
            if org.status!=OrganizationStatus.ACTIVE:
                raise EnterpriseError("Only active enterprises can incur discretionary expenses.")
            old=c.execute("SELECT transaction_json FROM economic_transactions WHERE world_id=? AND idempotency_key=?",
                (org.world_id,f"enterprise-expense:{idempotency_key}")).fetchone()
            if old:
                tx=EconomicTransaction.model_validate_json(old["transaction_json"])
                if tx.debit_account_id!=org.treasury_account_id or tx.credit_account_id!=destination_system_account_id or tx.amount_minor!=amount_minor or tx.reference_id!=reason:
                    raise EnterpriseError("Expense idempotency key reused with different parameters.")
                return tx
            recipient=self._account(c,destination_system_account_id)
            if recipient.account_type!=EconomicAccountType.SYSTEM:
                raise EnterpriseError("Operating cost recipient must be a system sink.")
            tx=self._settle(c,org.world_id,org.treasury_account_id,destination_system_account_id,
                amount_minor,"enterprise_operating_expense",f"enterprise-expense:{idempotency_key}",occurred_at,reason)
            self._audit(c,org,EventType.ENTERPRISE_EXPENSE_PAID,actor_id,occurred_at,
                {"transaction_id":tx.transaction_id,"amount_minor":amount_minor,"reason":reason})
            return tx

    def inventory_cost_report(self, organization_id):
        """Inventory-only realized margin; never represents operating net profit.

        Unknown starting stock cost remains explicitly uncosted. Payroll,
        freight, interest, overhead and period expenses are excluded.
        """
        with self.store._connect() as c:
            org=self._org(c,organization_id)
            rows=c.execute("""SELECT p.purchase_json FROM enterprise_purchases p
                JOIN enterprise_offers o ON o.offer_id=p.offer_id
                WHERE o.seller_organization_id=? ORDER BY p.rowid""",
                (organization_id,)).fetchall()
        sales=[EnterprisePurchase.model_validate_json(r["purchase_json"]) for r in rows]
        known=[s for s in sales if s.seller_inventory_cost_minor is not None]
        revenue=sum(s.amount_minor for s in sales)
        costed=sum(s.amount_minor for s in known)
        cogs=sum(s.seller_inventory_cost_minor for s in known)
        return EnterpriseCostReport(organization_id=organization_id,currency=org.currency,
            total_sale_revenue_minor=revenue,costed_sale_revenue_minor=costed,
            known_inventory_cost_minor=cogs,uncosted_sale_count=len(sales)-len(known),
            known_gross_margin_minor=costed-cogs,
            complete_inventory_cost_coverage=len(sales)==len(known))

    def cash_flow(self, organization_id):
        with self.store._connect() as c:
            org=self._org(c,organization_id)
            account=self._account(c,org.treasury_account_id)
            rows=c.execute("""SELECT t.transaction_json FROM economic_ledger_entries e
                JOIN economic_transactions t ON e.transaction_id=t.transaction_id
                WHERE e.account_id=? ORDER BY t.created_at,t.transaction_id""",
                (account.account_id,)).fetchall()
        sums={"sales_minor":0,"procurement_minor":0,"operating_cost_minor":0,
              "payroll_minor":0,"other_inflow_minor":0,"other_outflow_minor":0}
        net=0
        cached_freight={}
        for row in rows:
            tx=EconomicTransaction.model_validate_json(row["transaction_json"])
            inbound=tx.credit_account_id==account.account_id
            net+=tx.amount_minor if inbound else -tx.amount_minor
            if tx.kind=="freight_escrow" and not inbound:
                # Buyer prepays goods and delivery service once; released escrow is
                # not another debit from the buyer's account.
                freight=cached_freight.get(tx.reference_id)
                if freight is None:
                    with self.store._connect() as lookup:
                        contract=lookup.execute(
                            "SELECT agreement_json FROM freight_agreements WHERE agreement_id=?",
                            (tx.reference_id,),
                        ).fetchone()
                    from app.domain.freight import FreightAgreement
                    freight=FreightAgreement.model_validate_json(contract["agreement_json"])
                    cached_freight[tx.reference_id]=freight
                sums["procurement_minor"]+=freight.goods_price_minor
                sums["other_outflow_minor"]+=freight.freight_fee_minor
                continue
            if tx.kind in {"enterprise_sale","freight_goods"} and inbound:
                label="sales_minor"
            elif tx.kind in {"enterprise_sale","freight_goods"}:
                label="procurement_minor"
            elif tx.kind=="enterprise_operating_expense" and not inbound:
                label="operating_cost_minor"
            elif tx.kind=="wage_payment" and not inbound:
                label="payroll_minor"
            else:
                label="other_inflow_minor" if inbound else "other_outflow_minor"
            sums[label]+=tx.amount_minor
        return EnterpriseCashFlow(organization_id=organization_id,currency=org.currency,
            treasury_balance_minor=account.balance_minor,net_flow_minor=net,**sums)

    def assess_liquidity(self, organization_id, actor_id, reserve_target_minor, occurred_at):
        if type(reserve_target_minor) is not int or reserve_target_minor<0:
            raise EnterpriseError("Reserve target must be a nonnegative integer.")
        with self.store._connect() as c:
            c.execute("BEGIN IMMEDIATE")
            org=self._org(c,organization_id)
            self._manager(c,organization_id,actor_id)
            if org.status==OrganizationStatus.DISSOLVED:
                raise EnterpriseError("Dissolved organization cannot be reassessed.")
            account=self._account(c,org.treasury_account_id)
            c.execute("""INSERT INTO enterprise_reserve_policies VALUES(?,?)
                ON CONFLICT(organization_id) DO UPDATE SET reserve_target_minor=excluded.reserve_target_minor""",
                (organization_id,reserve_target_minor))
            next_status=(OrganizationStatus.INSOLVENT if account.balance_minor<reserve_target_minor
                         else OrganizationStatus.ACTIVE)
            if next_status!=org.status:
                changed=org.model_copy(update={"status":next_status})
                c.execute("UPDATE organizations SET status=?,organization_json=? WHERE organization_id=?",
                    (changed.status.value,changed.model_dump_json(),organization_id))
                self._audit(c,org,EventType.ENTERPRISE_STATUS_CHANGED,actor_id,occurred_at,
                    {"previous_status":org.status.value,"status":next_status.value,
                     "reserve_target_minor":reserve_target_minor,"treasury_balance_minor":account.balance_minor})
                return changed
            return org

    def _facilities(self, organization_id, location_id):
        with self.store._connect() as c:
            return c.execute(
                "SELECT facility_id FROM organization_facilities WHERE organization_id=? AND location_id=? AND active=1",
                (organization_id,location_id),
            ).fetchall()

    def decide(self, organization_id, manager_character_id, location_id, occurred_at,
               provider: EnterpriseDecisionProvider, idempotency_key):
        """Offer bounded public operational context and validate the provider proposal."""
        if not idempotency_key or len(idempotency_key)>160:
            raise EnterpriseError("Decision requires a bounded idempotency key.")
        with self.store._connect() as c:
            org=self._org(c,organization_id)
            self._manager(c,organization_id,manager_character_id)
            row=c.execute("SELECT state_json FROM character_snapshots WHERE world_id=? AND character_id=?",
                (org.world_id,manager_character_id)).fetchone()
            if row is None or CharacterState.model_validate_json(row["state_json"]).body.location_id!=location_id:
                raise EnterpriseError("Manager must be at the decision location.")
            balance=self._account(c,org.treasury_account_id).balance_minor
            stocks=[OrganizationResourceStack.model_validate_json(x["stack_json"])
                for x in c.execute("SELECT stack_json FROM organization_resources WHERE organization_id=? AND location_id=?",
                    (organization_id,location_id))]
            active_orders=[OrganizationProductionOrder.model_validate_json(x["order_json"])
                for x in c.execute("SELECT order_json FROM organization_production_orders WHERE organization_id=? AND status='active'",
                    (organization_id,))]
        # Only demand deliberately published in this locality is observable.
        # No private buyer wallets, identities or distant market state are read.
        from app.simulation.household_market import HouseholdDemandMarket
        with self.store._connect() as c:
            local_demand=(HouseholdDemandMarket.visible_local(c,org.world_id,location_id)
                          if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='household_demand_notices'").fetchone()
                          else [])
        with self.store._connect() as c:
            visible_stocks=[]
            for stock in stocks:
                reserved=self._active_reservations(c,stock.stack_id)
                visible_stocks.append({
                    "stack_id":stock.stack_id,"resource_type":stock.resource_type,
                    "unit":stock.unit,"quantity":stock.quantity,
                    "reserved_quantity":reserved,
                    "available_quantity":max(0,stock.quantity-reserved),
                })
        visible_offers=self.list_offers(org.world_id,location_id)
        # The manager sees only own borrower obligations, never another firm.
        from app.simulation.enterprise_debt_exposure import own_debt_exposure
        with self.store._connect() as c:
            own_debt=own_debt_exposure(c,org.world_id,organization_id,occurred_at)
        from app.simulation.enterprise_production_continuity import ProductionContinuityEngine
        with self.store._connect() as c:
            continuity=ProductionContinuityEngine._status(
                c,org.world_id,organization_id,occurred_at)
        request=EnterpriseRequest(organization_id=organization_id,manager_character_id=manager_character_id,
            location_id=location_id,simulation_time=occurred_at,currency=org.currency,
            treasury_balance_minor=balance,organization_status=org.status.value,
            own_debt_exposure={key:value for key,value in own_debt.model_dump().items()
                               if key not in ('world_id','organization_id','currency')},
            own_production_continuity={
                key:value for key,value in continuity.model_dump().items()
                if key not in ('world_id','organization_id')},
            resources=visible_stocks,
            local_offers=visible_offers,active_orders=[o.order_id for o in active_orders],
            facility_ids=[row["facility_id"] for row in self._facilities(organization_id,location_id)],
            local_demand=local_demand,
            owned_active_offers=[
                {"offer_id":o.offer_id,"stack_id":o.stack_id,"resource_type":o.resource_type,
                 "remaining_quantity":o.remaining_quantity,"unit_price_minor":o.unit_price_minor}
                for o in visible_offers
                if o.seller_organization_id==organization_id
            ])
        decision=EnterpriseDecision.model_validate(provider.decide(request))
        if decision.action=="no_action":
            return None
        if decision.action in ("pause_production","resume_production"):
            from app.simulation.enterprise_production_continuity import ProductionContinuityEngine
            reason=decision.production_policy_reason or decision.rationale
            return ProductionContinuityEngine(self.store).set_paused(
                org.world_id,organization_id,manager_character_id,
                decision.action=="pause_production",reason,occurred_at,
                f"enterprise-decision:{idempotency_key}")
        if decision.action=="cancel":
            if not decision.offer_id:
                raise EnterpriseError("Cancellation requires own offer ID.",code="missing_offer_id")
            offer=self.get_offer(decision.offer_id)
            if offer is None or offer.seller_organization_id!=organization_id or offer.location_id!=location_id:
                raise EnterpriseError("Cancellation must target own local offer.",code="offer_not_owned")
            return self.cancel_offer(decision.offer_id,manager_character_id,occurred_at)
        if decision.action=="reprice":
            if not decision.offer_id or decision.unit_price_minor is None:
                raise EnterpriseError("Repricing requires offer ID and positive price.",code="invalid_reprice")
            offer=self.get_offer(decision.offer_id)
            if offer is None or offer.seller_organization_id!=organization_id or offer.location_id!=location_id:
                raise EnterpriseError("Repricing must target own local offer.",code="offer_not_owned")
            return self.reprice_offer(decision.offer_id,manager_character_id,
                                      decision.unit_price_minor,occurred_at)
        if decision.action=="list":
            if decision.stack_id is None or decision.quantity is None or decision.unit_price_minor is None:
                raise EnterpriseError("Listing needs stack, quantity and unit price.")
            return self.post_offer(organization_id,manager_character_id,decision.stack_id,decision.quantity,
                decision.unit_price_minor,occurred_at,idempotency_key=f"enterprise-decision:{idempotency_key}")
        if decision.action=="buy":
            if decision.offer_id is None or decision.quantity is None or decision.facility_id is None:
                raise EnterpriseError("Procurement needs offer, quantity and facility.")
            return self.purchase(decision.offer_id,manager_character_id,decision.quantity,occurred_at,
                f"enterprise-decision:{idempotency_key}",buyer_organization_id=organization_id,
                facility_id=decision.facility_id)
        if decision.action=="expense":
            if decision.expense_account_id is None or decision.expense_amount_minor is None or decision.expense_reason is None:
                raise EnterpriseError("Operating expense needs a payee, amount and reason.")
            return self.pay_expense(organization_id,manager_character_id,decision.expense_account_id,
                decision.expense_amount_minor,decision.expense_reason,occurred_at,
                f"enterprise-decision:{idempotency_key}")
        if decision.reserve_target_minor is None:
            raise EnterpriseError("Liquidity assessment requires a reserve target.")
        return self.assess_liquidity(organization_id,manager_character_id,decision.reserve_target_minor,occurred_at)

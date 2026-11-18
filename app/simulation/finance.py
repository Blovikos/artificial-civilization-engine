"""Accountable enterprise credit and scheduled monetary obligations.

Loan creation does not create money. Accepted loans transfer actual lender treasury
funds, repayments transfer actual borrower funds, and missed dues change contract
state without inventing balances or silently seizing unrelated assets.
"""
from contextlib import nullcontext
from datetime import timedelta
from app.domain.finance import EnterpriseLoan, LoanStatus
from app.domain.models import EventType, WorldEvent
from app.domain.organization import OrganizationStatus
from app.simulation.enterprise import EnterpriseEngine, EnterpriseError
from app.simulation.organizations import OrganizationEngine
from app.simulation.supply_chain import SupplyChainEngine
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.enterprise_debt_exposure import own_debt_exposure


class FinanceError(ValueError):
    """Loan operation rejected by authoritative organizational state."""


class EnterpriseFinanceEngine:
    def __init__(self, store: SQLiteStore, enterprise: EnterpriseEngine):
        self.store=store
        self.enterprise=enterprise
        with store._connect() as c:
            c.execute("""CREATE TABLE IF NOT EXISTS enterprise_loans(
                loan_id TEXT PRIMARY KEY, world_id TEXT NOT NULL,
                lender_organization_id TEXT NOT NULL, borrower_organization_id TEXT NOT NULL,
                status TEXT NOT NULL, idempotency_key TEXT NOT NULL,
                loan_json TEXT NOT NULL, UNIQUE(world_id,idempotency_key))""")
            c.execute("""CREATE INDEX IF NOT EXISTS idx_enterprise_loan_due
                ON enterprise_loans(world_id,status)""")

    @staticmethod
    def _loan(c, loan_id):
        row=c.execute("SELECT loan_json FROM enterprise_loans WHERE loan_id=?",(loan_id,)).fetchone()
        if row is None:
            raise FinanceError("Loan does not exist.")
        return EnterpriseLoan.model_validate_json(row["loan_json"])

    @staticmethod
    def _save(c,loan):
        c.execute("UPDATE enterprise_loans SET status=?,loan_json=? WHERE loan_id=?",
                  (loan.status.value,loan.model_dump_json(),loan.loan_id))

    def _event(self,c,loan,event,at,actor=None,extra=None):
        self.store._insert_event(c,WorldEvent(world_id=loan.world_id,
            event_type=event,occurred_at=at,actor_character_id=actor,
            payload={"loan_id":loan.loan_id,"lender_organization_id":loan.lender_organization_id,
                     "borrower_organization_id":loan.borrower_organization_id,
                     "status":loan.status.value,**(extra or {})}))

    def get(self,loan_id):
        with self.store._connect() as c:
            row=c.execute("SELECT loan_json FROM enterprise_loans WHERE loan_id=?",(loan_id,)).fetchone()
        return EnterpriseLoan.model_validate_json(row["loan_json"]) if row else None

    def borrower_exposure(self, world_id, organization_id, at):
        """Only the requesting firm's own committed liabilities, no other treasury."""
        with self.store._connect() as c:
            return own_debt_exposure(c,world_id,organization_id,at)

    def list_loans(self, world_id, organization_id=None):
        with self.store._connect() as c:
            rows=c.execute("SELECT loan_json FROM enterprise_loans WHERE world_id=? ORDER BY loan_id",
                           (world_id,)).fetchall()
        loans=[EnterpriseLoan.model_validate_json(row["loan_json"]) for row in rows]
        if organization_id:
            loans=[x for x in loans if organization_id in (x.lender_organization_id,x.borrower_organization_id)]
        return loans

    def offer(self, lender_id, lender_manager_id, borrower_id, principal_minor,
              total_due_minor, installment_minor, interval_seconds,
              installment_count, acceptance_deadline, first_due_at,
              at, idempotency_key):
        if not idempotency_key or len(idempotency_key)>180:
            raise FinanceError("Loan requires a valid idempotency key.")
        with self.store._connect() as c:
            c.execute("BEGIN IMMEDIATE")
            lender=OrganizationEngine._org(c,lender_id)
            OrganizationEngine._manager(c,lender_id,lender_manager_id)
            old=c.execute("SELECT loan_json FROM enterprise_loans WHERE world_id=? AND idempotency_key=?",
                          (lender.world_id,idempotency_key)).fetchone()
            if old:
                loan=EnterpriseLoan.model_validate_json(old["loan_json"])
                if (loan.lender_organization_id,loan.borrower_organization_id,loan.principal_minor,
                    loan.total_due_minor,loan.installment_minor,loan.interval_seconds,
                    loan.installment_count,loan.acceptance_deadline,loan.first_due_at)!=(
                    lender_id,borrower_id,principal_minor,total_due_minor,installment_minor,
                    interval_seconds,installment_count,acceptance_deadline,first_due_at):
                    raise FinanceError("Loan key reused with different terms.")
                return loan
            borrower=OrganizationEngine._org(c,borrower_id)
            if lender.world_id!=borrower.world_id or lender.currency!=borrower.currency:
                raise FinanceError("Loan counterparties must share a world and currency.")
            if lender.status!=OrganizationStatus.ACTIVE or borrower.status!=OrganizationStatus.ACTIVE:
                raise FinanceError("Both organizations must be active.")
            if own_debt_exposure(c,borrower.world_id,borrower_id,at).credit_frozen:
                raise FinanceError("Borrower with a defaulted obligation cannot seek fresh credit.")
            world=SupplyChainEngine._world(c,lender.world_id)
            if at!=world.simulation_time:
                raise FinanceError("Loan must use authoritative virtual time.")
            loan=EnterpriseLoan(world_id=lender.world_id,
                lender_organization_id=lender_id,borrower_organization_id=borrower_id,
                principal_minor=principal_minor,total_due_minor=total_due_minor,
                installment_minor=installment_minor,interval_seconds=interval_seconds,
                installment_count=installment_count,acceptance_deadline=acceptance_deadline,
                first_due_at=first_due_at,offered_at=at,idempotency_key=idempotency_key)
            c.execute("INSERT INTO enterprise_loans VALUES(?,?,?,?,?,?,?)",
                (loan.loan_id,lender.world_id,lender_id,borrower_id,loan.status.value,
                 idempotency_key,loan.model_dump_json()))
            self._event(c,loan,EventType.ENTERPRISE_LOAN_OFFERED,at,lender_manager_id)
            return loan

    def accept(self,loan_id,borrower_manager_id,at):
        with self.store._connect() as c:
            c.execute("BEGIN IMMEDIATE")
            loan=self._loan(c,loan_id)
            OrganizationEngine._manager(c,loan.borrower_organization_id,borrower_manager_id)
            if loan.status==LoanStatus.ACTIVE:
                return loan
            if loan.status!=LoanStatus.OFFERED:
                raise FinanceError("Only offered loans can be accepted.")
            if at!=SupplyChainEngine._world(c,loan.world_id).simulation_time or at>loan.acceptance_deadline:
                raise FinanceError("Acceptance is outside the valid virtual-time window.")
            lender=OrganizationEngine._org(c,loan.lender_organization_id)
            borrower=OrganizationEngine._org(c,loan.borrower_organization_id)
            if lender.status!=OrganizationStatus.ACTIVE or borrower.status!=OrganizationStatus.ACTIVE:
                raise FinanceError("Credit activation requires active enterprises.")
            if own_debt_exposure(c,borrower.world_id,borrower.organization_id,at).credit_frozen:
                raise FinanceError("Borrower with a defaulted obligation cannot activate new credit.")
            self.enterprise._settle(c,loan.world_id,lender.treasury_account_id,
                borrower.treasury_account_id,loan.principal_minor,
                "enterprise_loan_disbursement",f"loan-disbursement:{loan.loan_id}",
                at,loan.loan_id)
            active=loan.model_copy(update={"status":LoanStatus.ACTIVE,"accepted_at":at})
            self._save(c,active)
            self._event(c,active,EventType.ENTERPRISE_LOAN_ACCEPTED,at,borrower_manager_id,
                        {"principal_minor":loan.principal_minor})
            return active

    @staticmethod
    def _due(loan):
        if loan.installment_index>=loan.installment_count:
            return 0
        if loan.installment_index==loan.installment_count-1:
            return loan.outstanding_minor
        return min(loan.installment_minor,loan.outstanding_minor)

    def repay(self,loan_id,borrower_manager_id,at):
        with self.store._connect() as c:
            c.execute("BEGIN IMMEDIATE")
            loan=self._loan(c,loan_id)
            OrganizationEngine._manager(c,loan.borrower_organization_id,borrower_manager_id)
            if loan.status not in (LoanStatus.ACTIVE,LoanStatus.DEFAULTED):
                raise FinanceError("Only active or defaulted loans can be repaid.")
            if at!=SupplyChainEngine._world(c,loan.world_id).simulation_time:
                raise FinanceError("Repayment must use current virtual time.")
            return self._repay_one(c,loan,at,borrower_manager_id)

    def _repay_one(self,c,loan,at,actor=None):
        due=self._due(loan)
        if due<=0:
            raise FinanceError("Loan has no unpaid installments.")
        lender=OrganizationEngine._org(c,loan.lender_organization_id)
        borrower=OrganizationEngine._org(c,loan.borrower_organization_id)
        self.enterprise._settle(c,loan.world_id,borrower.treasury_account_id,
            lender.treasury_account_id,due,"enterprise_loan_repayment",
            f"loan-installment:{loan.loan_id}:{loan.installment_index}",at,loan.loan_id)
        paid=loan.paid_minor+due
        final=paid==loan.total_due_minor
        updated=loan.model_copy(update={
            "paid_minor":paid,"installment_index":loan.installment_index+1,
            "last_paid_at":at,"status":LoanStatus.REPAID if final else loan.status,
            "settled_at":at if final else None,
        })
        self._save(c,updated)
        self._event(c,updated,EventType.ENTERPRISE_LOAN_REPAID,at,actor,
                    {"installment_minor":due,"outstanding_minor":updated.outstanding_minor})
        return updated

    def advance_world(self,world_id,at, *, _connection=None):
        """One deterministic transaction processes due installments and missed-payment defaults."""
        results=[]
        with (self.store._connect() if _connection is None
              else nullcontext(_connection)) as c:
            if _connection is None:
                c.execute("BEGIN IMMEDIATE")
            world=SupplyChainEngine._world(c,world_id)
            if at>world.simulation_time:
                raise FinanceError("Loan scheduler cannot exceed world time.")
            rows=c.execute("SELECT loan_json FROM enterprise_loans WHERE world_id=? ORDER BY loan_id",
                           (world_id,)).fetchall()
            for row in rows:
                loan=EnterpriseLoan.model_validate_json(row["loan_json"])
                if loan.status==LoanStatus.OFFERED and at>loan.acceptance_deadline:
                    updated=loan.model_copy(update={"status":LoanStatus.CANCELLED})
                    self._save(c,updated)
                    self._event(c,updated,EventType.ENTERPRISE_LOAN_CANCELLED,at)
                    results.append(updated)
                elif loan.status==LoanStatus.ACTIVE:
                    due_at=loan.first_due_at+timedelta(
                        seconds=loan.interval_seconds*loan.installment_index)
                    if at<due_at:
                        continue
                    try:
                        updated=self._repay_one(c,loan,at)
                    except EnterpriseError as exc:
                        if "Insufficient" not in str(exc):
                            raise
                        updated=loan.model_copy(update={"status":LoanStatus.DEFAULTED,
                                                        "defaulted_at":at})
                        self._save(c,updated)
                        self._event(c,updated,EventType.ENTERPRISE_LOAN_DEFAULTED,at,
                                    extra={"outstanding_minor":updated.outstanding_minor})
                    results.append(updated)
        return results

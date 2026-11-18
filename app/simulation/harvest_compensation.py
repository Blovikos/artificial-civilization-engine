"""Economist #98: separately consented harvest service and cash wages.

The trusted timed-harvest adapter calls resolve/settle on Core's *existing*
BEGIN IMMEDIATE connection. A production employment contract alone does not
authorize harvesting; the manager's offer and the worker's acceptance are
separate persisted records. Managers/founders cannot receive service wages.
No domain method here advances a clock or opens a nested payroll transaction.
"""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import Field

from app.domain.economy import (
    EconomicAccount, EconomicAccountType, EconomicLedgerEntry,
    EconomicTransaction,
)
from app.domain.labor import EmploymentContract, EmploymentStatus
from app.domain.models import ACEModel, CharacterState, EventType, WorldEvent, new_id
from app.domain.organization import (
    OrganizationFacility, OrganizationResourceStack, OrganizationRole, OrganizationStatus,
)
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.organizations import OrganizationEngine
from app.simulation.renewable_resources import (
    RenewableHarvest, RenewableResourceEngine,
)


class HarvestServiceError(ValueError):
    """A signed service, employer, cash or material receipt is invalid."""


class HarvestServiceAgreement(ACEModel):
    agreement_id: str = Field(default_factory=new_id)
    world_id: str
    organization_id: str
    source_id: str
    facility_id: str
    manager_id: str
    worker_id: str
    employment_contract_id: str
    currency: str
    fee_minor: int = Field(ge=0, strict=True)
    status: Literal["offered", "accepted"] = "offered"
    offered_at: datetime
    accepted_at: datetime | None = None


class HarvestServicePayment(ACEModel):
    action_id: str
    harvest_id: str
    world_id: str
    organization_id: str
    agreement_id: str
    worker_id: str
    amount_minor: int = Field(ge=0, strict=True)
    transaction_id: str | None = None
    # Optional additive audit fields; historical v1 rows remain readable.
    employment_contract_id: str | None = None
    employer_account_id: str | None = None
    worker_account_id: str | None = None
    currency: str | None = None
    harvest_event_id: str | None = None
    debit_entry_id: str | None = None
    credit_entry_id: str | None = None
    occurred_at: datetime


class HarvestCompensationEngine:
    """Opt-in, no self-wages, no guaranteed work or company liquidity.

    Only the scenario's trusted labor adapter can issue the offer and ask the
    worker to accept it. A typed harvest proposal never supplies a fee, an
    agreement ID, an account, or an employment contract.
    """

    def __init__(self, store: SQLiteStore):
        self.store = store
        with store._connect() as c:
            c.execute("""CREATE TABLE IF NOT EXISTS harvest_service_agreements_v1(
                agreement_id TEXT PRIMARY KEY,
                world_id TEXT NOT NULL, organization_id TEXT NOT NULL,
                source_id TEXT NOT NULL, worker_id TEXT NOT NULL,
                status TEXT NOT NULL, agreement_json TEXT NOT NULL,
                UNIQUE(world_id,organization_id,source_id,worker_id))""")
            c.execute("""CREATE TABLE IF NOT EXISTS harvest_service_payments_v1(
                action_id TEXT PRIMARY KEY, harvest_id TEXT UNIQUE NOT NULL,
                world_id TEXT NOT NULL, agreement_id TEXT NOT NULL,
                transaction_id TEXT UNIQUE, amount_minor INTEGER NOT NULL
                    CHECK(amount_minor >= 0), receipt_json TEXT NOT NULL)""")

    @staticmethod
    def _account(c, account_id: str) -> EconomicAccount:
        row = c.execute(
            "SELECT account_json,balance_minor FROM economic_accounts WHERE account_id=?",
            (account_id,),
        ).fetchone()
        if row is None:
            raise HarvestServiceError("Harvest service account is missing.")
        account = EconomicAccount.model_validate_json(row["account_json"])
        if account.balance_minor != row["balance_minor"]:
            raise HarvestServiceError("Harvest service account and balance column disagree.")
        return account

    @staticmethod
    def _verify_prior_service_links(c, offer: HarvestServiceAgreement, day: int) -> None:
        """Fail closed on corrupted service/material linkage, not physical laws.

        Each prior accepted service of ANY worker for this firm's source is
        checked against the immutable material JSON, not merely the SQL day
        index. Biology must independently validate the full resource journal.
        """
        rows = c.execute(
            """SELECT p.action_id,p.harvest_id,p.world_id AS paid_world,
                      p.agreement_id,p.transaction_id,p.amount_minor,p.receipt_json,
                      a.agreement_json,h.source_id AS indexed_source,
                      h.organization_id AS indexed_org,h.day AS indexed_day,
                      h.harvest_json,t.transaction_json
               FROM harvest_service_payments_v1 p
               JOIN harvest_service_agreements_v1 a ON a.agreement_id=p.agreement_id
               LEFT JOIN renewable_harvests h ON h.harvest_id=p.harvest_id
               LEFT JOIN economic_transactions t ON t.transaction_id=p.transaction_id
               WHERE a.world_id=? AND a.organization_id=? AND a.source_id=?""",
            (offer.world_id, offer.organization_id, offer.source_id),
        ).fetchall()
        for row in rows:
            if row["harvest_json"] is None:
                raise HarvestServiceError("Historical service lacks physical harvest.")
            agreement = HarvestServiceAgreement.model_validate_json(row["agreement_json"])
            paid = HarvestServicePayment.model_validate_json(row["receipt_json"])
            physical = RenewableHarvest.model_validate_json(row["harvest_json"])
            if (agreement.agreement_id != row["agreement_id"]
                    or agreement.world_id != offer.world_id
                    or agreement.organization_id != offer.organization_id
                    or agreement.source_id != offer.source_id
                    or paid.action_id != row["action_id"]
                    or paid.harvest_id != row["harvest_id"]
                    or paid.world_id != row["paid_world"]
                    or paid.world_id != offer.world_id
                    or paid.organization_id != offer.organization_id
                    or paid.agreement_id != agreement.agreement_id
                    or paid.worker_id != agreement.worker_id
                    or paid.amount_minor != row["amount_minor"]
                    or paid.transaction_id != row["transaction_id"]
                    or (paid.employment_contract_id is not None
                        and paid.employment_contract_id != agreement.employment_contract_id)
                    or (paid.currency is not None
                        and paid.currency != agreement.currency)
                    or physical.harvest_id != paid.harvest_id
                    or physical.world_id != offer.world_id
                    or physical.source_id != row["indexed_source"]
                    or physical.organization_id != row["indexed_org"]
                    or physical.source_id != offer.source_id
                    or physical.organization_id != offer.organization_id
                    or physical.day != row["indexed_day"]):
                raise HarvestServiceError("Historical paid/material receipt keys disagree.")
            if paid.amount_minor:
                if row["transaction_json"] is None:
                    raise HarvestServiceError("Paid harvest has no payroll transaction.")
                tx = EconomicTransaction.model_validate_json(row["transaction_json"])
                entries = c.execute(
                    """SELECT entry_id,account_id,amount_minor,currency,entry_json
                       FROM economic_ledger_entries WHERE transaction_id=?""",
                    (paid.transaction_id,),
                ).fetchall()
                if (tx.transaction_id != paid.transaction_id
                        or (paid.employer_account_id is not None
                            and paid.employer_account_id != tx.debit_account_id)
                        or (paid.worker_account_id is not None
                            and paid.worker_account_id != tx.credit_account_id)
                        or (paid.debit_entry_id is not None
                            and paid.debit_entry_id not in {
                                r["entry_id"] for r in entries
                                if r["account_id"] == tx.debit_account_id
                                and r["amount_minor"] == -paid.amount_minor
                            })
                        or (paid.credit_entry_id is not None
                            and paid.credit_entry_id not in {
                                r["entry_id"] for r in entries
                                if r["account_id"] == tx.credit_account_id
                                and r["amount_minor"] == paid.amount_minor
                            })
                        or any(
                            (lambda signed:
                                signed.entry_id != r["entry_id"]
                                or signed.transaction_id != paid.transaction_id
                                or signed.world_id != offer.world_id
                                or signed.account_id != r["account_id"]
                                or signed.amount_minor != r["amount_minor"]
                                or signed.currency != r["currency"]
                            )(EconomicLedgerEntry.model_validate_json(r["entry_json"]))
                            for r in entries
                        )
                        or tx.world_id != offer.world_id
                        or tx.reference_id != agreement.agreement_id
                        or tx.amount_minor != paid.amount_minor
                        or len(entries) != 2
                        or sorted((r["account_id"],r["amount_minor"]) for r in entries)
                        != sorted(((tx.debit_account_id,-paid.amount_minor),
                                   (tx.credit_account_id,paid.amount_minor)))
                        or any(r["currency"] != tx.currency for r in entries)):
                    raise HarvestServiceError("Prior paid service ledger is not balanced.")
            elif paid.transaction_id is not None:
                raise HarvestServiceError("Unpaid service has phantom payroll.")
            if physical.day == day:
                raise HarvestServiceError("This firm/source/day already has a settled service.")

    @classmethod
    def _check_binding(cls, c, offer: HarvestServiceAgreement) -> tuple:
        org = OrganizationEngine._org(c, offer.organization_id)
        if org.world_id != offer.world_id or org.status != OrganizationStatus.ACTIVE:
            raise HarvestServiceError("Service organization is not active in this world.")
        manager = OrganizationEngine._manager(
            c, org.organization_id, offer.manager_id,
        )
        worker_membership = OrganizationEngine._member(
            c, org.organization_id, offer.worker_id,
        )
        if (manager.world_id != offer.world_id
                or manager.organization_id != org.organization_id
                or manager.character_id != offer.manager_id
                or worker_membership.world_id != offer.world_id
                or worker_membership.organization_id != org.organization_id
                or worker_membership.character_id != offer.worker_id
                or offer.worker_id == offer.manager_id
                or worker_membership.role != OrganizationRole.WORKER):
            raise HarvestServiceError("Manager or founder cannot award themselves harvest pay.")
        source = RenewableResourceEngine._source(c, offer.source_id)
        facility_row = c.execute(
            """SELECT facility_json FROM organization_facilities
               WHERE facility_id=? AND world_id=? AND organization_id=? AND active=1""",
            (offer.facility_id, offer.world_id, offer.organization_id),
        ).fetchone()
        if facility_row is None:
            raise HarvestServiceError("Agreed harvest facility is no longer active.")
        facility = OrganizationFacility.model_validate_json(facility_row["facility_json"])
        if (facility.facility_id != offer.facility_id
                or facility.world_id != offer.world_id
                or facility.organization_id != offer.organization_id
                or source.world_id != offer.world_id
                or source.location_id != facility.location_id):
            raise HarvestServiceError("Service source and facility are not local to this world.")
        row = c.execute(
            """SELECT contract_json FROM employment_contracts
               WHERE contract_id=? AND world_id=? AND worker_character_id=?""",
            (offer.employment_contract_id, offer.world_id, offer.worker_id),
        ).fetchone()
        if row is None:
            raise HarvestServiceError("Signed service requires a real employment agreement.")
        contract = EmploymentContract.model_validate_json(row["contract_json"])
        if (contract.status != EmploymentStatus.ACTIVE
                or contract.world_id != offer.world_id
                or contract.contract_id != offer.employment_contract_id
                or contract.worker_character_id != offer.worker_id
                or contract.employer_character_id != offer.manager_id
                or contract.employer_organization_id != offer.organization_id
                or contract.employer_account_id != org.treasury_account_id
                or contract.location_id != facility.location_id
                or contract.currency != org.currency
                or offer.currency != org.currency):
            raise HarvestServiceError("The employment contract no longer authorizes this service.")
        worker_row = c.execute(
            """SELECT state_json FROM character_snapshots
               WHERE world_id=? AND character_id=?""",
            (offer.world_id, offer.worker_id),
        ).fetchone()
        if (worker_row is None or
                CharacterState.model_validate_json(worker_row["state_json"]).body.location_id
                != facility.location_id):
            raise HarvestServiceError("Worker must physically attend the local harvest.")
        payer = cls._account(c, org.treasury_account_id)
        payee = cls._account(c, contract.worker_account_id)
        if (payer.world_id != offer.world_id or payee.world_id != offer.world_id
                or payer.account_type != EconomicAccountType.ORGANIZATION
                or payer.owner_id != offer.organization_id or payer.allow_overdraft
                or payee.account_type != EconomicAccountType.CHARACTER
                or payee.owner_id != offer.worker_id or payee.allow_overdraft
                or payer.currency != offer.currency or payee.currency != offer.currency
                or payer.account_id == payee.account_id):
            raise HarvestServiceError("Payroll accounts have wrong world, ownership or currency.")
        return org, contract, source, facility, payer, payee

    def offer(
        self, *, organization_id: str, source_id: str, facility_id: str,
        manager_id: str, worker_id: str, employment_contract_id: str,
        fee_minor: int, occurred_at: datetime,
    ) -> HarvestServiceAgreement:
        # #101's treatment is zero (voluntary unpaid) or exactly 20 minor.
        if type(fee_minor) is not int or fee_minor not in (0, 20):
            raise HarvestServiceError("Only preregistered 0/20 minor service terms are supported.")
        if worker_id == manager_id:
            raise HarvestServiceError("Manager cannot propose their own harvest compensation.")
        with self.store._connect() as c:
            c.execute("BEGIN IMMEDIATE")
            org = OrganizationEngine._org(c, organization_id)
            offer = HarvestServiceAgreement(
                world_id=org.world_id, organization_id=organization_id,
                source_id=source_id, facility_id=facility_id,
                manager_id=manager_id, worker_id=worker_id,
                employment_contract_id=employment_contract_id,
                currency=org.currency, fee_minor=fee_minor,
                offered_at=occurred_at,
            )
            self._check_binding(c, offer)
            prior = c.execute(
                """SELECT agreement_json FROM harvest_service_agreements_v1
                   WHERE world_id=? AND organization_id=? AND source_id=? AND worker_id=?""",
                (offer.world_id, organization_id, source_id, worker_id),
            ).fetchone()
            if prior is not None:
                existing = HarvestServiceAgreement.model_validate_json(prior["agreement_json"])
                if any((
                    existing.facility_id != facility_id,
                    existing.manager_id != manager_id,
                    existing.employment_contract_id != employment_contract_id,
                    existing.fee_minor != fee_minor,
                )):
                    raise HarvestServiceError("Service offer terms cannot be silently rewritten.")
                return existing
            c.execute(
                "INSERT INTO harvest_service_agreements_v1 VALUES(?,?,?,?,?,?,?)",
                (offer.agreement_id, offer.world_id, offer.organization_id,
                 offer.source_id, offer.worker_id, offer.status, offer.model_dump_json()),
            )
            return offer

    def accept(self, agreement_id: str, actor_id: str,
               occurred_at: datetime) -> HarvestServiceAgreement:
        """A worker's independent acceptance; manager cannot sign for worker."""
        with self.store._connect() as c:
            c.execute("BEGIN IMMEDIATE")
            row = c.execute(
                "SELECT agreement_json FROM harvest_service_agreements_v1 WHERE agreement_id=?",
                (agreement_id,),
            ).fetchone()
            if row is None:
                raise HarvestServiceError("Harvest agreement offer does not exist.")
            offer = HarvestServiceAgreement.model_validate_json(row["agreement_json"])
            if actor_id != offer.worker_id or actor_id == offer.manager_id:
                raise HarvestServiceError("Only the offered worker may consent to harvesting.")
            self._check_binding(c, offer)
            if occurred_at < offer.offered_at:
                raise HarvestServiceError("Service acceptance predates the offer.")
            if offer.status == "accepted":
                return offer
            accepted = offer.model_copy(update={
                "status": "accepted", "accepted_at": occurred_at,
            })
            c.execute(
                """UPDATE harvest_service_agreements_v1
                   SET status=?,agreement_json=? WHERE agreement_id=? AND status='offered'""",
                (accepted.status, accepted.model_dump_json(), agreement_id),
            )
            return accepted

    def resolve(self, c, world, actor, request) -> HarvestServiceAgreement:
        """Revalidate explicit consent, employment, local rights and real cash."""
        row = c.execute(
            """SELECT agreement_json FROM harvest_service_agreements_v1
               WHERE world_id=? AND organization_id=? AND source_id=? AND worker_id=?
               AND status='accepted'""",
            (world.world_id, request.organization_id, request.source_id, actor.character_id),
        ).fetchone()
        if row is None:
            raise HarvestServiceError("Worker has no accepted harvest-specific service agreement.")
        offer = HarvestServiceAgreement.model_validate_json(row["agreement_json"])
        if (offer.status != "accepted" or offer.accepted_at is None
                or offer.accepted_at > world.simulation_time
                or offer.facility_id != request.facility_id
                or offer.world_id != actor.world_id):
            raise HarvestServiceError("Agreement does not authorize this action and world.")
        _, contract, source, facility, treasury, _ = self._check_binding(c, offer)
        if (actor.character_id != offer.worker_id
                or actor.body.location_id != source.location_id
                or source.location_id != facility.location_id
                or world.simulation_time < contract.started_at):
            raise HarvestServiceError("Worker is not employed and local at action time.")
        self._verify_prior_service_links(c, offer, request.local_day)
        if treasury.balance_minor < offer.fee_minor:
            raise HarvestServiceError("Employer cannot fund the agreed harvest compensation.")
        return offer

    def settle(self, c, world, actor, request, offer: HarvestServiceAgreement,
               material: RenewableHarvest, event: WorldEvent, action_id: str,
               occurred_at: datetime) -> HarvestServicePayment:
        """Run after real finite transfer, before Core commits any action state."""
        terms = self.resolve(c, world, actor, request)
        if terms != offer:
            raise HarvestServiceError("Harvest consent or service terms changed before settlement.")
        from uuid import NAMESPACE_URL, uuid5
        expected_harvest_id = str(uuid5(
            NAMESPACE_URL, f"ace:harvest:receipt:{world.world_id}:{action_id}",
        ))
        material_row = c.execute(
            """SELECT source_id,organization_id,day,harvest_json FROM renewable_harvests
               WHERE harvest_id=?""", (material.harvest_id,),
        ).fetchone()
        stack_row = c.execute(
            """SELECT world_id,organization_id,location_id,resource_type,quantity,stack_json
               FROM organization_resources WHERE stack_id=?""",
            (material.resulting_stack_id,),
        ).fetchone()
        recorded = (RenewableHarvest.model_validate_json(material_row["harvest_json"])
                    if material_row is not None else None)
        stack = (OrganizationResourceStack.model_validate_json(stack_row["stack_json"])
                 if stack_row is not None else None)
        _, _, source, _, _, _ = self._check_binding(c, offer)
        if (material.harvest_id != expected_harvest_id
                or material.world_id != world.world_id
                or material.organization_id != offer.organization_id
                or material.source_id != offer.source_id
                or material.facility_id != offer.facility_id
                or material.quantity != request.quantity
                or material.day != request.local_day
                or material.occurred_at != occurred_at
                or recorded != material
                or material_row["source_id"] != material.source_id
                or material_row["organization_id"] != material.organization_id
                or material_row["day"] != material.day
                or stack is None
                or stack.stack_id != material.resulting_stack_id
                or stack.world_id != world.world_id
                or stack.organization_id != offer.organization_id
                or stack.location_id != source.location_id
                or stack.resource_type != source.resource_type
                or stack.unit != source.unit
                or stack.quantity != material.quantity
                or stack_row["world_id"] != stack.world_id
                or stack_row["organization_id"] != stack.organization_id
                or stack_row["location_id"] != stack.location_id
                or stack_row["resource_type"] != stack.resource_type
                or stack_row["quantity"] != stack.quantity
                or event.world_id != world.world_id
                or event.occurred_at != occurred_at
                or event.location_id != source.location_id
                or event.event_type != EventType.NATURAL_RESOURCE_HARVESTED
                or event.correlation_id != action_id
                or event.actor_character_id != offer.worker_id
                or event.payload.get("harvest_id") != material.harvest_id
                or event.payload.get("source_id") != material.source_id
                or event.payload.get("organization_id") != material.organization_id
                or event.payload.get("day") != material.day
                or event.payload.get("quantity") != material.quantity
                or event.payload.get("stack_id") != material.resulting_stack_id
                or c.execute(
                    """SELECT 1 FROM renewable_harvests WHERE harvest_id=?
                       AND source_id=? AND organization_id=?""",
                    (material.harvest_id, offer.source_id, offer.organization_id),
                ).fetchone() is None
                or c.execute(
                    """SELECT 1 FROM organization_resources
                       WHERE stack_id=? AND world_id=? AND organization_id=?""",
                    (material.resulting_stack_id, world.world_id, offer.organization_id),
                ).fetchone() is None):
            raise HarvestServiceError("Compensation requires committed, same-action owned grain.")
        if c.execute(
            """SELECT 1 FROM harvest_service_payments_v1
               WHERE action_id=? OR harvest_id=?""",
            (action_id, material.harvest_id),
        ).fetchone():
            raise HarvestServiceError("Harvest compensation has already been settled.")
        org, contract, _, facility, payer, payee = self._check_binding(c, offer)
        amount = offer.fee_minor
        transaction = None
        entries = ()
        if amount:
            for account in (payer, payee):
                signed = c.execute(
                    """SELECT COALESCE(SUM(amount_minor),0) AS amount
                       FROM economic_ledger_entries WHERE account_id=? AND world_id=?""",
                    (account.account_id, world.world_id),
                ).fetchone()["amount"]
                if signed != account.balance_minor:
                    raise HarvestServiceError("Account does not reconcile to signed ledger.")
            from app.simulation.economic_reservations import (
                available_cash_in_transaction, consume_cash_claim_in_transaction)
            claim=c.execute("""SELECT fingerprint,kind,contract_id,worker_id,state
                FROM economic_action_claims_v1 WHERE world_id=? AND action_id=?""",
                (world.world_id,action_id)).fetchone()
            if claim is not None:
                if claim["kind"]!="harvest":
                    raise HarvestServiceError("Non-harvest claim cannot settle harvesting.")
                consume_cash_claim_in_transaction(
                    c,world_id=world.world_id,action_id=action_id,
                    fingerprint=claim["fingerprint"],contract_id=contract.contract_id,
                    worker_id=offer.worker_id,amount_minor=amount,occurred_at=occurred_at)
            elif available_cash_in_transaction(c,world.world_id,payer.account_id)<amount:
                raise HarvestServiceError("No unreserved company liquidity for service.")
            if payer.balance_minor < amount:
                raise HarvestServiceError("No company liquidity for the verified service.")
            key = f"harvest-pay:{action_id}"
            if c.execute(
                "SELECT 1 FROM economic_transactions WHERE world_id=? AND idempotency_key=?",
                (world.world_id, key),
            ).fetchone():
                raise HarvestServiceError("Harvest payroll key already exists without a receipt.")
            transaction = EconomicTransaction(
                world_id=world.world_id, kind="wage_payment",
                currency=offer.currency, amount_minor=amount,
                debit_account_id=payer.account_id, credit_account_id=payee.account_id,
                reference_id=offer.agreement_id, idempotency_key=key,
                created_at=occurred_at,
            )
            for account, delta in ((payer, -amount), (payee, amount)):
                account.balance_minor += delta
                c.execute(
                    """UPDATE economic_accounts SET balance_minor=?,account_json=?
                       WHERE account_id=?""",
                    (account.balance_minor, account.model_dump_json(), account.account_id),
                )
            c.execute(
                "INSERT INTO economic_transactions VALUES(?,?,?,?,?)",
                (transaction.transaction_id, world.world_id, key,
                 occurred_at.isoformat(), transaction.model_dump_json()),
            )
            entries = (
                EconomicLedgerEntry(
                    transaction_id=transaction.transaction_id, world_id=world.world_id,
                    account_id=payer.account_id, amount_minor=-amount,
                    currency=offer.currency, occurred_at=occurred_at,
                ),
                EconomicLedgerEntry(
                    transaction_id=transaction.transaction_id, world_id=world.world_id,
                    account_id=payee.account_id, amount_minor=amount,
                    currency=offer.currency, occurred_at=occurred_at,
                ),
            )
            if sum(entry.amount_minor for entry in entries) != 0:
                raise HarvestServiceError("Harvest wage ledger is unbalanced.")
            for entry in entries:
                c.execute(
                    """INSERT INTO economic_ledger_entries
                       (entry_id,transaction_id,world_id,account_id,amount_minor,currency,entry_json)
                       VALUES(?,?,?,?,?,?,?)""",
                    (entry.entry_id, entry.transaction_id, entry.world_id,
                     entry.account_id, entry.amount_minor, entry.currency,
                     entry.model_dump_json()),
                )
            self.store._insert_event(c, WorldEvent(
                world_id=world.world_id, event_type=EventType.WAGE_PAID,
                occurred_at=occurred_at, actor_character_id=offer.worker_id,
                location_id=facility.location_id, correlation_id=action_id,
                payload={
                    "service": "timed_renewable_harvest",
                    "agreement_id": offer.agreement_id,
                    "contract_id": contract.contract_id,
                    "harvest_id": material.harvest_id,
                    "transaction_id": transaction.transaction_id,
                    "amount_minor": amount, "currency": offer.currency,
                    "organization_id": org.organization_id,
                },
            ))
        receipt = HarvestServicePayment(
            action_id=action_id, harvest_id=material.harvest_id,
            world_id=world.world_id, organization_id=offer.organization_id,
            agreement_id=offer.agreement_id, worker_id=offer.worker_id,
            amount_minor=amount,
            transaction_id=transaction.transaction_id if transaction else None,
            employment_contract_id=contract.contract_id,
            employer_account_id=payer.account_id,
            worker_account_id=payee.account_id,
            currency=offer.currency, harvest_event_id=event.event_id,
            debit_entry_id=entries[0].entry_id if entries else None,
            credit_entry_id=entries[1].entry_id if entries else None,
            occurred_at=occurred_at,
        )
        c.execute(
            """INSERT INTO harvest_service_payments_v1
               (action_id,harvest_id,world_id,agreement_id,
                transaction_id,amount_minor,receipt_json) VALUES(?,?,?,?,?,?,?)""",
            (action_id, receipt.harvest_id, world.world_id,
             offer.agreement_id, receipt.transaction_id,
             amount, receipt.model_dump_json()),
        )
        return receipt

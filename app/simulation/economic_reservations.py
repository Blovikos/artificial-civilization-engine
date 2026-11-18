"""Economist #186: B-only pre-funded action claims on the Core SQLite writer.

No clock, no second connection, and no journal entry at reservation time.
SQL guards also constrain *legacy* debit paths while an opt-in claim is active.
Only the trusted Core dispatcher may use these writer functions; resident
decision providers must never receive a connection or other actors' accounts.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
import sqlite3

from app.domain.economy import EconomicAccount, EconomicAccountType
from app.domain.labor import EmploymentContract, EmploymentStatus, JobPosting
from app.domain.organization import OrganizationResourceStack
from app.domain.inventory import ResourceStack


class ActionReservationError(ValueError):
    """Invalid/unauthorized action claim or insufficient unencumbered assets."""


@dataclass(frozen=True)
class MaterialClaim:
    kind: str  # 'organization' or 'personal'
    stack_id: str
    quantity: int


@dataclass(frozen=True)
class FundedActionReceipt:
    world_id: str
    action_id: str
    fingerprint: str
    contract_id: str
    worker_id: str
    organization_id: str | None
    debit_account_id: str
    credit_account_id: str
    amount_minor: int
    currency: str
    starts_at: datetime
    ends_at: datetime
    kind: str
    state: str


def install_cash_claim_guards(c: sqlite3.Connection) -> None:
    """Additive schema, installed after economic_accounts exists."""
    c.execute("""CREATE TABLE IF NOT EXISTS economic_action_claims_v1(
        world_id TEXT NOT NULL, action_id TEXT NOT NULL,
        fingerprint TEXT NOT NULL, kind TEXT NOT NULL
            CHECK(kind IN ('work','harvest')),
        contract_id TEXT NOT NULL, worker_id TEXT NOT NULL,
        organization_id TEXT, debit_account_id TEXT NOT NULL,
        credit_account_id TEXT NOT NULL,
        amount_minor INTEGER NOT NULL CHECK(amount_minor>0),
        currency TEXT NOT NULL, starts_at TEXT NOT NULL, ends_at TEXT NOT NULL,
        state TEXT NOT NULL CHECK(state IN ('active','consumed','cancelled')),
        PRIMARY KEY(world_id,action_id))""")
    c.execute("""CREATE INDEX IF NOT EXISTS idx_action_cash_claims_v1
        ON economic_action_claims_v1(world_id,debit_account_id,state)""")
    c.execute("""CREATE UNIQUE INDEX IF NOT EXISTS idx_action_actor_v1
        ON economic_action_claims_v1(world_id,worker_id) WHERE state='active'""")
    c.execute("""CREATE TABLE IF NOT EXISTS economic_action_materials_v1(
        world_id TEXT NOT NULL, action_id TEXT NOT NULL,
        kind TEXT NOT NULL CHECK(kind IN ('organization','personal')),
        stack_id TEXT NOT NULL, quantity INTEGER NOT NULL CHECK(quantity>0),
        state TEXT NOT NULL CHECK(state IN ('active','consumed','cancelled')),
        PRIMARY KEY(world_id,action_id,kind,stack_id),
        FOREIGN KEY(world_id,action_id)
            REFERENCES economic_action_claims_v1(world_id,action_id))""")
    c.execute("""CREATE INDEX IF NOT EXISTS idx_action_materials_v1
        ON economic_action_materials_v1(kind,stack_id,state)""")
    # Enforces every direct economic_accounts debit, including legacy payments,
    # freight, payroll, credit, purchases and future owner service paths.
    c.execute("""CREATE TRIGGER IF NOT EXISTS guard_reserved_cash_update_v1
        BEFORE UPDATE ON economic_accounts
        WHEN OLD.allow_overdraft=0 AND NEW.balance_minor <
            COALESCE((SELECT SUM(amount_minor) FROM economic_action_claims_v1
                WHERE world_id=OLD.world_id AND debit_account_id=OLD.account_id
                  AND state='active'),0)
        BEGIN SELECT RAISE(ABORT,'reserved cash cannot be spent'); END""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS guard_reserved_cash_delete_v1
        BEFORE DELETE ON economic_accounts
        WHEN EXISTS(SELECT 1 FROM economic_action_claims_v1
            WHERE world_id=OLD.world_id AND debit_account_id=OLD.account_id
              AND state='active')
        BEGIN SELECT RAISE(ABORT,'reserved cash account cannot be deleted'); END""")


def install_stock_claim_guards(c: sqlite3.Connection, kind: str) -> None:
    """Install physical conservation triggers once the owner table exists."""
    if kind not in ('organization', 'personal'):
        raise ActionReservationError("Unknown material owner kind.")
    table = 'organization_resources' if kind == 'organization' else 'resource_stacks'
    owner = 'organization_id' if kind == 'organization' else 'owner_character_id'
    # A material claim protects quantity AND provenance/owner/location.
    c.execute(f"""CREATE TRIGGER IF NOT EXISTS guard_action_{kind}_stock_update_v1
        BEFORE UPDATE ON {table}
        WHEN (NEW.quantity < COALESCE((
                SELECT SUM(quantity) FROM economic_action_materials_v1
                WHERE kind='{kind}' AND stack_id=OLD.stack_id
                    AND world_id=OLD.world_id AND state='active'),0))
            OR (EXISTS(SELECT 1 FROM economic_action_materials_v1
                WHERE kind='{kind}' AND stack_id=OLD.stack_id
                    AND world_id=OLD.world_id AND state='active')
                AND (NEW.world_id != OLD.world_id OR
                     NEW.{owner} IS NOT OLD.{owner} OR
                     NEW.location_id != OLD.location_id OR
                     NEW.resource_type != OLD.resource_type))
        BEGIN SELECT RAISE(ABORT,'reserved material cannot move or be spent'); END""")
    c.execute(f"""CREATE TRIGGER IF NOT EXISTS guard_action_{kind}_stock_delete_v1
        BEFORE DELETE ON {table}
        WHEN EXISTS(SELECT 1 FROM economic_action_materials_v1
                WHERE kind='{kind}' AND stack_id=OLD.stack_id
                    AND world_id=OLD.world_id AND state='active')
        BEGIN SELECT RAISE(ABORT,'reserved material cannot be deleted'); END""")


def _account(c: sqlite3.Connection, account_id: str) -> EconomicAccount:
    row = c.execute("SELECT * FROM economic_accounts WHERE account_id=?",
                    (account_id,)).fetchone()
    if row is None:
        raise ActionReservationError("Actual account does not exist.")
    a = EconomicAccount.model_validate_json(row["account_json"])
    if any((a.account_id != row["account_id"], a.world_id != row["world_id"],
            a.account_type.value != row["account_type"],
            a.owner_id != row["owner_id"], a.currency != row["currency"],
            a.balance_minor != row["balance_minor"],
            int(a.allow_overdraft) != row["allow_overdraft"])):
        raise ActionReservationError("Actual account SQL/JSON registry mismatch.")
    if a.allow_overdraft or a.balance_minor < 0:
        raise ActionReservationError("Action cannot pledge an overdraft account.")
    # Existing initial balances must have an auditable journal; no hidden cash.
    signed = c.execute("""SELECT COALESCE(SUM(amount_minor),0) AS v
        FROM economic_ledger_entries WHERE account_id=? AND world_id=?""",
        (a.account_id, a.world_id)).fetchone()["v"]
    if signed != a.balance_minor:
        raise ActionReservationError("Actual account and double-entry ledger differ.")
    return a


def available_cash_in_transaction(c: sqlite3.Connection, world_id: str,
                                  account_id: str) -> int:
    account = _account(c, account_id)
    if account.world_id != world_id:
        raise ActionReservationError("Foreign-world treasury.")
    held = c.execute("""SELECT COALESCE(SUM(amount_minor),0) AS v
        FROM economic_action_claims_v1 WHERE world_id=?
        AND debit_account_id=? AND state='active'""",
        (world_id,account_id)).fetchone()["v"]
    return account.balance_minor - int(held)


def _material_owner(c: sqlite3.Connection, world_id: str,
                    claim: MaterialClaim, org_id: str | None, worker_id: str,
                    workplace_id: str) -> int:
    if type(claim.quantity) is not int or claim.quantity < 1:
        raise ActionReservationError("Material quantity must be a positive integer.")
    if claim.kind == "organization":
        row = c.execute("""SELECT * FROM organization_resources
            WHERE stack_id=? AND world_id=?""",(claim.stack_id,world_id)).fetchone()
        if row is None or row["organization_id"] != org_id or org_id is None:
            raise ActionReservationError("Unowned/foreign organizational stock.")
        item = OrganizationResourceStack.model_validate_json(row["stack_json"])
        if (item.stack_id,item.world_id,item.organization_id,item.location_id,
            item.resource_type,item.quantity) != (
                row["stack_id"],row["world_id"],row["organization_id"],
                row["location_id"],row["resource_type"],row["quantity"]):
            raise ActionReservationError("Stock SQL/JSON mismatch.")
        if row["location_id"] != workplace_id:
            raise ActionReservationError("Reserved organization stock is not at the contracted workplace.")
        # Existing production/offer/freight reservations are senior commitments.
        other = 0
        if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='organization_production_reservations'").fetchone():
            other += int(c.execute("""SELECT COALESCE(SUM(quantity),0) AS q
                FROM organization_production_reservations WHERE stack_id=?""",
                (claim.stack_id,)).fetchone()["q"])
        if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='enterprise_offers'").fetchone():
            from app.domain.enterprise import EnterpriseOffer
            rows=c.execute("""SELECT offer_json FROM enterprise_offers
                WHERE stack_id=? AND status='active'""",(claim.stack_id,)).fetchall()
            other += sum(EnterpriseOffer.model_validate_json(r["offer_json"]).remaining_quantity
                         for r in rows)
        if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='freight_agreements'").fetchone():
            from app.domain.freight import FreightAgreement
            rows=c.execute("""SELECT agreement_json FROM freight_agreements
                WHERE status IN ('offered','funded')""").fetchall()
            other += sum(a.quantity for r in rows
                         if (a:=FreightAgreement.model_validate_json(r["agreement_json"])).stack_id==claim.stack_id)
    elif claim.kind == "personal":
        row = c.execute("""SELECT * FROM resource_stacks
            WHERE stack_id=? AND world_id=?""",(claim.stack_id,world_id)).fetchone()
        if row is None or row["owner_character_id"] != worker_id:
            raise ActionReservationError("Unowned/foreign personal stock.")
        item = ResourceStack.model_validate_json(row["stack_json"])
        if (item.stack_id,item.world_id,item.owner_character_id,item.location_id,
            item.is_carried,item.resource_type,item.quantity) != (
                row["stack_id"],row["world_id"],row["owner_character_id"],
                row["location_id"],bool(row["is_carried"]),row["resource_type"],
                row["quantity"]):
            raise ActionReservationError("Personal stock SQL/JSON mismatch.")
        if row["location_id"] != workplace_id:
            raise ActionReservationError("Reserved personal stock is not at the contracted workplace.")
        from app.simulation.economy import EconomicEngine
        other = EconomicEngine._reserved_by_production(c,claim.stack_id)
        if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='resource_offers'").fetchone():
            from app.domain.inventory import ResourceOffer
            offers = c.execute("""SELECT offer_json FROM resource_offers
                WHERE stack_id=? AND status='active'""",(claim.stack_id,)).fetchall()
            other += sum(ResourceOffer.model_validate_json(r["offer_json"]).quantity
                         for r in offers)
    else:
        raise ActionReservationError("Unknown material owner kind.")
    held = c.execute("""SELECT COALESCE(SUM(quantity),0) AS q
        FROM economic_action_materials_v1
        WHERE world_id=? AND kind=? AND stack_id=? AND state='active'""",
        (world_id,claim.kind,claim.stack_id)).fetchone()["q"]
    return int(row["quantity"]) - int(other) - int(held)



def _signed_employment_contract(c: sqlite3.Connection, contract_id: str,
                                world_id: str) -> EmploymentContract:
    """Reconcile persisted SQL registry, signed contract and originating job.

    SQL columns must not silently override the actual worker, status or world.
    The posting anchors the organization, workplace, wage and payer: none of
    these identities is supplied by a resident or an attribution row.
    """
    row = c.execute("SELECT * FROM employment_contracts WHERE contract_id=?",
                    (contract_id,)).fetchone()
    if row is None or row["world_id"] != world_id:
        raise ActionReservationError("No signed contract in this world.")
    contract = EmploymentContract.model_validate_json(row["contract_json"])
    if (contract.contract_id != row["contract_id"]
        or contract.world_id != row["world_id"]
        or contract.job_id != row["job_id"]
        or contract.employer_character_id != row["employer_character_id"]
        or contract.worker_character_id != row["worker_character_id"]
        or contract.status.value != row["status"]):
        raise ActionReservationError("Employment contract SQL/JSON registry mismatch.")
    job_row = c.execute("SELECT * FROM job_postings WHERE job_id=?",
                        (contract.job_id,)).fetchone()
    if job_row is None:
        raise ActionReservationError("Employment contract has no authoritative job.")
    job = JobPosting.model_validate_json(job_row["job_json"])
    if (job.job_id != job_row["job_id"] or job.world_id != job_row["world_id"]
        or job.location_id != job_row["location_id"]
        or job.status.value != job_row["status"]
        or contract.world_id != job.world_id
        or contract.employer_character_id != job.employer_character_id
        or contract.employer_organization_id != job.employer_organization_id
        or contract.employer_account_id != job.employer_account_id
        or contract.location_id != job.location_id
        or contract.currency != job.currency
        or contract.hourly_wage_minor != job.hourly_wage_minor
        or contract.work_schedule != job.work_schedule):
        raise ActionReservationError("Employment job/contract provenance mismatch.")
    return contract


def _receipt(row) -> FundedActionReceipt:
    return FundedActionReceipt(
        world_id=row["world_id"], action_id=row["action_id"],
        fingerprint=row["fingerprint"], kind=row["kind"],
        contract_id=row["contract_id"], worker_id=row["worker_id"],
        organization_id=row["organization_id"],
        debit_account_id=row["debit_account_id"],
        credit_account_id=row["credit_account_id"],
        amount_minor=row["amount_minor"], currency=row["currency"],
        starts_at=datetime.fromisoformat(row["starts_at"]),
        ends_at=datetime.fromisoformat(row["ends_at"]),state=row["state"])


def reserve_paid_action_in_transaction(
    c: sqlite3.Connection, *, world_id: str, action_id: str, fingerprint: str,
    contract_id: str, worker_id: str, starts_at: datetime,
    duration_seconds: int, kind: str = "work",
    service_agreement_id: str | None = None,
    materials: tuple[MaterialClaim, ...] = (),
) -> FundedActionReceipt:
    """Start inside Core BEGIN IMMEDIATE, after actor consent/occupancy CAS.

    Core orders same-head contenders by (phase_order, actor_id, contract_id)
    before invoking the writer. No action UUID / thread race is a tie-breaker.
    """
    if (not world_id or not action_id or not fingerprint or len(fingerprint)>200
        or kind not in ("work","harvest") or type(duration_seconds) is not int
        or not 0 < duration_seconds <= 86400 or starts_at.tzinfo is None):
        raise ActionReservationError("Malformed start or unsupported action.")
    if kind == "work" and service_agreement_id is not None:
        raise ActionReservationError("Work start cannot supply harvest agreement.")
    row=c.execute("""SELECT * FROM economic_action_claims_v1
        WHERE world_id=? AND action_id=?""",(world_id,action_id)).fetchone()
    contract=_signed_employment_contract(c,contract_id,world_id)
    if (contract.status != EmploymentStatus.ACTIVE or
        contract.worker_character_id != worker_id or
        contract.contract_id != contract_id or contract.world_id != world_id or
        starts_at < contract.started_at or
        contract.employer_character_id == worker_id):
        raise ActionReservationError("Worker lacks active, independent employment.")
    if row is not None:
        old = _receipt(row)
        if (old.fingerprint != fingerprint or old.contract_id != contract_id
            or old.worker_id != worker_id or old.starts_at != starts_at
            or old.ends_at != starts_at+timedelta(seconds=duration_seconds)
            or old.kind != kind):
            raise ActionReservationError("Action ID replay has changed terms.")
        committed = c.execute("""SELECT kind,stack_id,quantity
            FROM economic_action_materials_v1 WHERE world_id=? AND action_id=?
            ORDER BY kind,stack_id""",(world_id,action_id)).fetchall()
        requested = sorted((m.kind,m.stack_id,m.quantity) for m in materials)
        if [(m["kind"],m["stack_id"],m["quantity"]) for m in committed] != requested:
            raise ActionReservationError("Action ID replay changed material terms.")
        return old
    char=c.execute("""SELECT state_json FROM character_snapshots
        WHERE world_id=? AND character_id=?""",(world_id,worker_id)).fetchone()
    if char is None:
        raise ActionReservationError("Worker is not persisted in this world.")
    from app.domain.models import CharacterState
    if CharacterState.model_validate_json(char["state_json"]).body.location_id != contract.location_id:
        raise ActionReservationError("Worker is absent from the workplace.")
    org_id=contract.employer_organization_id
    if org_id is not None:
        from app.simulation.organizations import OrganizationEngine
        org=OrganizationEngine._org(c,org_id)
        if (org.world_id != world_id or org.treasury_account_id != contract.employer_account_id
            or org.currency != contract.currency or org.status.value != "active"):
            raise ActionReservationError("Treasury is not the contracting organization.")
    payer=_account(c,contract.employer_account_id)
    payee=_account(c,contract.worker_account_id)
    if (payer.world_id != world_id or payee.world_id != world_id
        or payer.account_type != (EconomicAccountType.ORGANIZATION if org_id
                                  else EconomicAccountType.CHARACTER)
        or payer.owner_id != (org_id or contract.employer_character_id)
        or payee.account_type != EconomicAccountType.CHARACTER
        or payee.owner_id != worker_id or payer.account_id == payee.account_id
        or payer.currency != contract.currency or payee.currency != contract.currency):
        raise ActionReservationError("Payroll actual account ownership mismatch.")
    if kind == "work":
        amount=(contract.hourly_wage_minor *
                (contract.accrued_work_seconds+duration_seconds)//3600
                - contract.paid_amount_minor)
    else:
        if not service_agreement_id:
            raise ActionReservationError("Harvest requires an accepted specific agreement.")
        from app.simulation.harvest_compensation import (
            HarvestServiceAgreement, HarvestCompensationEngine)
        agreement_row=c.execute("""SELECT agreement_json FROM harvest_service_agreements_v1
            WHERE agreement_id=? AND world_id=?""",
            (service_agreement_id,world_id)).fetchone()
        if agreement_row is None:
            raise ActionReservationError("Harvest agreement does not exist.")
        agreement=HarvestServiceAgreement.model_validate_json(agreement_row["agreement_json"])
        if (agreement.status != "accepted" or agreement.accepted_at is None
            or agreement.accepted_at > starts_at
            or agreement.worker_id != worker_id or
            agreement.employment_contract_id != contract_id
            or agreement.organization_id != org_id):
            raise ActionReservationError("Unaccepted or mismatched harvest agreement.")
        HarvestCompensationEngine._check_binding(c,agreement)
        amount=agreement.fee_minor
    if type(amount) is not int or amount <= 0:
        raise ActionReservationError("Paid claim requires a strictly positive owed wage.")
    if available_cash_in_transaction(c,world_id,payer.account_id)<amount:
        raise ActionReservationError("Insufficient unreserved cash for paid action.")
    seen=set()
    for claim in materials:
        if (claim.kind,claim.stack_id) in seen:
            raise ActionReservationError("Duplicate material claim in one action.")
        seen.add((claim.kind,claim.stack_id))
        if _material_owner(c,world_id,claim,org_id,worker_id,contract.location_id)<claim.quantity:
            raise ActionReservationError("Insufficient unreserved owned material.")
    try:
        c.execute("""INSERT INTO economic_action_claims_v1
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,'active')""",
            (world_id,action_id,fingerprint,kind,contract_id,worker_id,org_id,
             payer.account_id,payee.account_id,amount,contract.currency,
             starts_at.isoformat(),(starts_at+timedelta(seconds=duration_seconds)).isoformat()))
        for claim in materials:
            c.execute("""INSERT INTO economic_action_materials_v1 VALUES(?,?,?,?,?,'active')""",
                      (world_id,action_id,claim.kind,claim.stack_id,claim.quantity))
    except sqlite3.IntegrityError as exc:
        raise ActionReservationError("Actor/action already holds a competing reservation.") from exc
    return _receipt(c.execute("""SELECT * FROM economic_action_claims_v1
        WHERE world_id=? AND action_id=?""",(world_id,action_id)).fetchone())


def consume_cash_claim_in_transaction(c: sqlite3.Connection, *,
    world_id: str, action_id: str, fingerprint: str, contract_id: str,
    worker_id: str, amount_minor: int, occurred_at: datetime,
) -> FundedActionReceipt:
    """Called immediately before a proven matching payroll debit in SAME writer.

    A rollback of that debit also rolls back this consumption. No free release.
    """
    row=c.execute("""SELECT * FROM economic_action_claims_v1
        WHERE world_id=? AND action_id=?""",(world_id,action_id)).fetchone()
    if row is None:
        raise ActionReservationError("No prefunded action reservation.")
    receipt=_receipt(row)
    if (receipt.state != "active" or receipt.fingerprint != fingerprint
        or receipt.contract_id != contract_id or receipt.worker_id != worker_id
        or receipt.amount_minor != amount_minor or receipt.ends_at != occurred_at):
        raise ActionReservationError("Reservation does not match proven completed payroll.")
    result=c.execute("""UPDATE economic_action_claims_v1 SET state='consumed'
        WHERE world_id=? AND action_id=? AND state='active'""",
        (world_id,action_id))
    if result.rowcount != 1:
        raise ActionReservationError("Reservation was consumed concurrently.")
    return receipt


def release_action_claim_in_transaction(c: sqlite3.Connection, *,
    world_id: str, action_id: str, fingerprint: str,
    outcome: str, at: datetime) -> FundedActionReceipt:
    """Caller must validate Core-owned cancellation/terminal receipt first."""
    if outcome not in ("cancel","complete"):
        raise ActionReservationError("Unknown terminal outcome.")
    row=c.execute("""SELECT * FROM economic_action_claims_v1
        WHERE world_id=? AND action_id=?""",(world_id,action_id)).fetchone()
    if row is None:
        raise ActionReservationError("Action claim not found.")
    receipt=_receipt(row)
    if receipt.fingerprint != fingerprint:
        raise ActionReservationError("Claim fingerprint changed on replay.")
    if outcome=="cancel" and receipt.state=="active":
        c.execute("""UPDATE economic_action_claims_v1 SET state='cancelled'
            WHERE world_id=? AND action_id=? AND state='active'""",(world_id,action_id))
        c.execute("""UPDATE economic_action_materials_v1 SET state='cancelled'
            WHERE world_id=? AND action_id=? AND state='active'""",(world_id,action_id))
    elif outcome=="complete" and receipt.state=="consumed" and receipt.ends_at==at:
        c.execute("""UPDATE economic_action_materials_v1 SET state='consumed'
            WHERE world_id=? AND action_id=? AND state='active'""",(world_id,action_id))
    elif not ((outcome=="cancel" and receipt.state=="cancelled")
               or (outcome=="complete" and receipt.state=="consumed")):
        raise ActionReservationError("Cannot release unpaid/incomplete action as completed.")
    return _receipt(c.execute("""SELECT * FROM economic_action_claims_v1
        WHERE world_id=? AND action_id=?""",(world_id,action_id)).fetchone())


def reserve_paid_actions_batch_in_transaction(c: sqlite3.Connection, *,
        starts: tuple[dict, ...]) -> tuple[FundedActionReceipt | None, ...]:
    """Deterministic competing same-head admission: one SQLite boundary writer.

    Returns the receipt or None for insufficient funds/stock. Any authority
    rejection aborts the entire batch; no UUID is an ordering tie-breaker.
    """
    indexed=list(enumerate(starts))
    if len({(s["world_id"],s["action_id"]) for _,s in indexed})!=len(indexed):
        raise ActionReservationError("Duplicate batch action identity.")
    ordered=sorted(indexed,key=lambda p:(p[1]["starts_at"],p[1]["worker_id"],
                    p[1]["contract_id"]))
    results=[None]*len(indexed)
    for index,params in ordered:
        try:
            results[index]=reserve_paid_action_in_transaction(c,**params)
        except ActionReservationError as exc:
            if not ("Insufficient unreserved" in str(exc)
                    or "Actor/action already holds" in str(exc)):
                raise
    return tuple(results)

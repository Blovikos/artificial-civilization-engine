"""Core #178 shared-writer production binding of signed Biology #183 and Economy #188.

No independent clock, no autonomous choice, no forged payroll/material amounts.
The Core BEGIN IMMEDIATE transaction owns every SQL write and all twelve bodies.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from hashlib import sha256
import json
import sqlite3

from app.domain.models import CharacterState, WorldState, WorldEvent, EventType
from app.domain.organization import OrganizationProductionOrder, OrganizationProductionStatus
from app.domain.labor import EmploymentContract
from app.domain.finance import EnterpriseLoan
from app.domain.freight import FreightAgreement
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.resident_activity_lifecycle import _start_fingerprint
from app.simulation.resident_activity_biology_v1 import (
    BiologyActivityCompletionV1, BiologyResourcesV1,
)
from app.simulation.economic_reservations import (
    reserve_paid_action_in_transaction, release_action_claim_in_transaction,
    install_cash_claim_guards, install_stock_claim_guards,
)
from app.simulation.employment import record_work_in_transaction
from app.simulation.organizations import OrganizationEngine
from app.simulation.manager_writer import settle_verified_manager_service_in_transaction
from app.simulation.production_starter import (
    ProductionStarterProvenanceError,
    load_production_starter_in_transaction,
    verify_production_starter_in_transaction,
)
from app.simulation.finance import EnterpriseFinanceEngine
from app.simulation.enterprise import EnterpriseEngine
from app.simulation.supply_chain import SupplyChainEngine
from app.simulation.freight import FreightEngine


def _table(c: sqlite3.Connection, name: str) -> bool:
    return c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                     (name,)).fetchone() is not None


class BiologyEconomyResourcesV1(BiologyResourcesV1):
    contract_version = "core.biology_economy_resources.v1"

    def authorize(self, c, world, actor, kind, claims):
        if kind == "work":
            if (claims or actor.world_id != world.world_id
                    or actor.body.location_id not in world.locations):
                raise ValueError("Work cannot assert unsupported stock or foreign location")
            return
        return super().authorize(c, world, actor, kind, claims)


class BiologyEconomyCompletionV1(BiologyActivityCompletionV1):
    """Owned work authorization and physical payroll, without a second writer."""

    contract_version = "core.biology_economy_completion.v1"

    def __init__(self, store: SQLiteStore, *, manager_fee_minor: int = 20):
        if type(manager_fee_minor) is not int or not 1 <= manager_fee_minor <= 100:
            raise ValueError("Unapproved manager fee configuration")
        self.store = store
        # Existing owner-defined fee. This is trusted DI configuration, not a
        # proposal parameter or resident choice.
        self.manager_fee_minor = manager_fee_minor

    def install_schema(self, c: sqlite3.Connection, world: WorldState) -> None:
        super().install_schema(c, world)
        if not _table(c, "economic_accounts") or not _table(c, "employment_contracts"):
            raise ValueError("Economy must be installed before B migration")
        install_cash_claim_guards(c)
        for kind, name in (("organization", "organization_resources"),
                           ("personal", "resource_stacks")):
            if _table(c, name):
                install_stock_claim_guards(c, kind)
        c.execute("""CREATE TABLE IF NOT EXISTS core_activity_paid_work_v1(
            action_id TEXT PRIMARY KEY, world_id TEXT NOT NULL,
            contract_id TEXT NOT NULL, production_order_id TEXT,
            fingerprint TEXT NOT NULL,
            manager_fee_minor INTEGER NOT NULL CHECK(manager_fee_minor BETWEEN 1 AND 100))""")
        c.execute("""CREATE TABLE IF NOT EXISTS core_activity_paid_receipts_v1(
            action_id TEXT PRIMARY KEY, world_id TEXT NOT NULL,
            receipt_id TEXT UNIQUE NOT NULL, receipt_json TEXT NOT NULL)""")

    @staticmethod
    def _signed_order(c, world, actor, contract_id, order_id):
        cr = c.execute("""SELECT contract_json FROM employment_contracts
            WHERE contract_id=? AND world_id=?""",
            (contract_id, world.world_id)).fetchone()
        if cr is None:
            raise ValueError("Unknown signed employment contract")
        contract = EmploymentContract.model_validate_json(cr["contract_json"])
        if contract.worker_character_id != actor.character_id:
            raise ValueError("Worker identity does not belong to signed contract")
        if order_id is None:
            return None
        row = c.execute("""SELECT order_json FROM organization_production_orders
            WHERE order_id=? AND world_id=?""",
            (order_id, world.world_id)).fetchone()
        if row is None:
            raise ValueError("Unknown same-world physical production order")
        order = OrganizationProductionOrder.model_validate_json(row["order_json"])
        if (order.status != OrganizationProductionStatus.ACTIVE
                or order.organization_id != contract.employer_organization_id
                or order.world_id != world.world_id):
            raise ValueError("Production order is not live for actual employer")
        facility = c.execute("""SELECT facility_json FROM organization_facilities
            WHERE facility_id=? AND organization_id=? AND active=1""",
            (order.facility_id, order.organization_id)).fetchone()
        if facility is None:
            raise ValueError("No active production workplace")
        from app.domain.organization import OrganizationFacility
        f = OrganizationFacility.model_validate_json(facility["facility_json"])
        if f.location_id != actor.body.location_id or contract.location_id != f.location_id:
            raise ValueError("Worker is not at assigned physical production facility")
        OrganizationEngine._member(c, order.organization_id, actor.character_id)
        return order

    def authorize_start(self, c, world, actor, req):
        if req.kind != "work":
            return super().authorize_start(c, world, actor, req)
        if req.paid_work is None or req.claims:
            raise ValueError("Unfunded work request or unsupported Core material assertion")
        self._signed_order(c, world, actor, req.paid_work.contract_id,
                           req.paid_work.production_order_id)
        fingerprint = _start_fingerprint(req)
        reserve_paid_action_in_transaction(
            c, world_id=world.world_id, action_id=req.action_id,
            fingerprint=fingerprint, contract_id=req.paid_work.contract_id,
            worker_id=actor.character_id, starts_at=req.started_at,
            duration_seconds=req.duration_seconds, kind="work", materials=(),
        )
        c.execute("""INSERT INTO core_activity_paid_work_v1
            (action_id,world_id,contract_id,production_order_id,fingerprint,manager_fee_minor)
            VALUES(?,?,?,?,?,?)""",
            (req.action_id, world.world_id, req.paid_work.contract_id,
             req.paid_work.production_order_id, fingerprint, self.manager_fee_minor))
        return None

    def _work_terms(self, c, world, action):
        row = c.execute("""SELECT * FROM core_activity_paid_work_v1
            WHERE action_id=? AND world_id=?""",
            (action["action_id"], world.world_id)).fetchone()
        if (row is None or row["fingerprint"] != action["fingerprint"]
                or row["manager_fee_minor"] != self.manager_fee_minor):
            raise ValueError("Lost or changed Core paid-work binding or owner fee configuration")
        claim = c.execute("""SELECT * FROM economic_action_claims_v1
            WHERE action_id=? AND world_id=?""",
            (action["action_id"], world.world_id)).fetchone()
        if (claim is None or claim["state"] != "active"
                or claim["fingerprint"] != action["fingerprint"]
                or claim["contract_id"] != row["contract_id"]
                or claim["worker_id"] != action["actor_id"]
                or claim["kind"] != "work"
                or claim["starts_at"] != action["started_at"]
                or claim["ends_at"] != action["ends_at"]):
            raise ValueError("Unfunded or mutated active payroll claim")
        return row

    def validate_active(self, c, world, actor, action):
        if action["kind"] != "work":
            return super().validate_active(c, world, actor, action)
        terms = self._work_terms(c, world, action)
        # Owner must still have an actual same-world active employment and
        # production assignment; otherwise the boundary fails atomically.
        self._signed_order(c, world, actor, terms["contract_id"],
                           terms["production_order_id"])

    @staticmethod
    def _starter(c, world_id: str, order_id: str) -> str:
        """Select only an independently recorded accepted starter, never a JSON actor.

        The strict owner verifier must pass for payment eligibility. The sole
        recoverable exception is an *actor-only* mutation in the original event
        JSON: reconstructing that one field must reproduce the stored start
        digest exactly, while the SQL event identity remains intact. Returning
        the SQL starter in that case lets the owner writer durably deny the
        manager fee without undoing genuine physical work and payroll.
        """
        binding = load_production_starter_in_transaction(
            c, world_id=world_id, order_id=order_id)
        if binding is None:
            # The owner API requires a nonempty claim for a fee attempt, but
            # a legacy order has NO proven manager. This audit-only marker
            # is not a character ID; the owner writer records unpaid legacy.
            return "unbound-legacy-order:" + order_id
        try:
            verified = verify_production_starter_in_transaction(
                c, world_id=world_id, order_id=order_id)
            return verified.starter_character_id
        except ProductionStarterProvenanceError:
            event_row = c.execute(
                "SELECT * FROM world_events WHERE event_id=?",
                (binding.start_event_id,)).fetchone()
            if (event_row is None
                or event_row["world_id"] != binding.world_id
                or event_row["event_id"] != binding.start_event_id
                or event_row["event_type"] != EventType.ORGANIZATION_PRODUCTION_STARTED.value
                or event_row["occurred_at"] != binding.started_at):
                raise
            # Do not broadly reinterpret corrupt order/binding/SQL evidence
            # as a recoverable event attack. A single forged JSON actor may
            # not invalidate unrelated paid labor or elapsed-time physics.
            altered = WorldEvent.model_validate_json(event_row["event_json"])
            if altered.actor_character_id == binding.starter_character_id:
                raise
            original = altered.model_copy(
                update={"actor_character_id": binding.starter_character_id})
            if (sha256(original.model_dump_json().encode("utf-8")).hexdigest()
                    != binding.event_json_sha256):
                raise
            return binding.starter_character_id

    def complete(self, c, world, actor, action):
        if action["kind"] != "work":
            return super().complete(c, world, actor, action)
        if world.simulation_time != datetime.fromisoformat(action["ends_at"]):
            raise ValueError("Payroll cannot precede real completed duration")
        terms = self._work_terms(c, world, action)
        elapsed = int((datetime.fromisoformat(action["ends_at"]) -
                       datetime.fromisoformat(action["started_at"])).total_seconds())
        if elapsed <= 0:
            raise ValueError("No free compensated labor")
        self._signed_order(c, world, actor, terms["contract_id"],
                           terms["production_order_id"])
        paid = record_work_in_transaction(
            self.store, c, terms["contract_id"], actor.character_id, elapsed,
            world.simulation_time, action["action_id"],
            reservation_action_id=action["action_id"],
            reservation_fingerprint=action["fingerprint"])
        output = None
        contribution = None
        fee = None
        if terms["production_order_id"] is not None:
            org = object.__new__(OrganizationEngine)
            org.store = self.store
            output, contribution = org.contribute_labor_in_transaction(
                c, terms["production_order_id"], actor.character_id, elapsed,
                world.simulation_time, "physical:" + action["action_id"],
                paid_wage_minor=paid.wage_paid_minor)
            c.execute("""INSERT INTO production_payroll_attributions
                VALUES(?,?,?,?,?,?)""",
                (paid.work_record_id, world.world_id, output.organization_id,
                 output.order_id, contribution.contribution_id, paid.wage_paid_minor))
            if output.status == OrganizationProductionStatus.COMPLETED:
                manager_id = self._starter(c, world.world_id, output.order_id)
                fee = settle_verified_manager_service_in_transaction(
                    self.store, c, order_id=output.order_id,
                    manager_id=manager_id, occurred_at=world.simulation_time,
                    fee_minor=self.manager_fee_minor)
        release_action_claim_in_transaction(
            c, world_id=world.world_id, action_id=action["action_id"],
            fingerprint=action["fingerprint"], outcome="complete",
            at=world.simulation_time)
        receipt_id = "economy:paid-work:" + action["action_id"]
        c.execute("""INSERT INTO core_activity_paid_receipts_v1 VALUES(?,?,?,?)""",
            (action["action_id"], world.world_id, receipt_id,
             json.dumps({"receipt_id": receipt_id, "world_id": world.world_id,
                         "action_id": action["action_id"],
                         "paid_minor": paid.wage_paid_minor,
                         "work_record_id": paid.work_record_id,
                         "transaction_id": paid.transaction_id,
                         "order_id": output.order_id if output is not None else None,
                         "production_completed": (output.status == OrganizationProductionStatus.COMPLETED) if output else False,
                         "contribution_id": contribution.contribution_id if contribution else None,
                         "manager_paid": fee.paid if fee else None,
                         "manager_reason": fee.reason if fee else None,
                         "manager_transaction_id": fee.transaction_id if fee else None},
                        sort_keys=True)))
        return (receipt_id,)

    def cancel(self, c, world, action):
        if action["kind"] != "work":
            return super().cancel(c, world, action)
        self._work_terms(c, world, action)
        release_action_claim_in_transaction(
            c, world_id=world.world_id, action_id=action["action_id"],
            fingerprint=action["fingerprint"], outcome="cancel",
            at=world.simulation_time)


class EconomyDueV1:
    """Finance/shipment/freight calendar, sharing Core's already-open writer."""

    contract_version = "core.economy_due.v1"

    def __init__(self, store: SQLiteStore):
        self.store = store
        enterprise = object.__new__(EnterpriseEngine)
        enterprise.store = store
        self.finance = object.__new__(EnterpriseFinanceEngine)
        self.finance.store, self.finance.enterprise = store, enterprise
        self.shipments = object.__new__(SupplyChainEngine)
        self.shipments.store, self.shipments.enterprise = store, enterprise
        self.freight = object.__new__(FreightEngine)
        self.freight.store, self.freight.enterprise = store, enterprise

    @staticmethod
    def _obligations(c, world):
        dates = []
        if _table(c, "enterprise_loans"):
            for row in c.execute("SELECT loan_json FROM enterprise_loans WHERE world_id=?",
                                 (world.world_id,)):
                loan = EnterpriseLoan.model_validate_json(row["loan_json"])
                if loan.status.value == "active":
                    dates.append(loan.first_due_at + timedelta(
                        seconds=loan.interval_seconds * loan.installment_index))
                elif loan.status.value == "offered":
                    dates.append(loan.acceptance_deadline + timedelta(seconds=1))
        if _table(c, "organization_shipments"):
            for row in c.execute("""SELECT arrives_at FROM organization_shipments
                WHERE world_id=? AND status='in_transit'""",(world.world_id,)):
                dates.append(datetime.fromisoformat(row["arrives_at"]))
        if _table(c, "freight_agreements"):
            for row in c.execute("SELECT agreement_json FROM freight_agreements WHERE world_id=?",
                                 (world.world_id,)):
                a = FreightAgreement.model_validate_json(row["agreement_json"])
                if a.status.value == "offered":
                    dates.append(a.acceptance_deadline + timedelta(seconds=1))
                elif a.status.value == "funded":
                    dates.append(a.dispatch_deadline + timedelta(seconds=1))
                elif a.status.value == "in_transit":
                    dates.append(a.arrives_at)
        return dates

    def next_due_at(self, c, world):
        instants = self._obligations(c, world)
        return min(instants) if instants else None

    def next_opportunity_at(self, c, world):
        return None

    def settle_progress(self, c, world, end_utc, seconds, boundary_id):
        # Legacy autonomous production is not silently run as paid labor in B.
        if _table(c, "production_orders") and c.execute(
                "SELECT 1 FROM production_orders WHERE world_id=? AND status='active' LIMIT 1",
                (world.world_id,)).fetchone():
            raise ValueError("Legacy automatic production has no B paid-work attribution")
        return ()

    def settle_due(self, c, world, end_utc, boundary_id):
        receipts = []
        if _table(c, "organization_shipments"):
            for item in self.shipments.advance_world(world.world_id, end_utc, _connection=c):
                receipts.append("shipment:delivered:" + item.shipment_id)
        if _table(c, "freight_agreements"):
            for item in self.freight.advance_world(world.world_id, end_utc, _connection=c):
                receipts.append("freight:delivered:" + item.agreement_id)
        if _table(c, "enterprise_loans"):
            for item in self.finance.advance_world(world.world_id, end_utc, _connection=c):
                receipts.append("loan:" + item.loan_id + ":" + item.status.value +
                                ":" + str(item.installment_index))
        return tuple(receipts)

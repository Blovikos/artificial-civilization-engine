"""Economist #211: B-only in-connection livelihood owners (NO second clock/writer).

Core owns active action admission, elapsed time, one BEGIN IMMEDIATE and replay.
Biology owns finite harvest physics and any eaten-body effect.  These methods
only move real, verified economic assets in Core's existing transaction.
Neither an LLM nor an ordinary actor should receive the SQLite connection.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from hashlib import sha256
import json
import sqlite3

from app.domain.economy import EconomicTransaction
from app.domain.enterprise import EnterpriseOffer, EnterpriseOfferStatus, EnterprisePurchase
from app.domain.inventory import ResourceStack
from app.domain.labor import EmploymentContract, EmploymentStatus
from app.domain.models import CharacterState, WorldState
from app.domain.organization import OrganizationMembership, OrganizationRole
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.economic_reservations import (
    _account, _signed_employment_contract, reserve_paid_action_in_transaction,
    release_action_claim_in_transaction,
)
from app.simulation.enterprise import EnterpriseEngine
from app.simulation.harvest_compensation import (
    HarvestCompensationEngine, HarvestServicePayment,
)
from app.simulation.timed_harvest import (
    TimedHarvestAuthorization, TimedHarvestReceipt, TimedHarvestRequest,
)
from app.simulation.timed_renewable_harvest import TimedRenewableHarvestAuthority


CONTRACT_VERSION = "economy.b_livelihood_owner.v1"
BUYER_ORDER_PROPERTY = "economy_b_buyer_order_experiment_v1"
BUYER_ORDER_MODES = frozenset(("manager_first", "worker_first"))
# New opt-in economic duration, not the instantaneous RC3 slot or Biology eat.
B_BUY_DURATION_CONTRACT = "economy.b_local_purchase_duration.v1"
B_BUY_DURATION_SECONDS = 300
B_BUY_MIN_SECONDS = 300
B_BUY_MAX_SECONDS = 300


class LivelihoodEconomicError(ValueError):
    """Authoritative denial of a B livelihood economic operation."""


def _hash(value: str) -> str:
    return sha256(value.encode("utf-8")).hexdigest()


def _json(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def _writer(c: sqlite3.Connection) -> None:
    if not c.in_transaction:
        raise LivelihoodEconomicError("B economy requires Core's existing transaction.")


def _action(c, world: WorldState, actor_id: str, action_id: str,
            kind: str, *, terminal: bool = False):
    """Use Core's durable occupancy, not a provider's claimed elapsed seconds."""
    _writer(c)
    row = c.execute("""SELECT * FROM core_activity_actions_v1
        WHERE action_id=? AND world_id=?""", (action_id, world.world_id)).fetchone()
    if (row is None or row["actor_id"] != actor_id or row["kind"] != kind
            or row["status"] != ("completed" if terminal else "active")):
        raise LivelihoodEconomicError("Missing same-world signed Core activity.")
    start, end = datetime.fromisoformat(row["started_at"]), datetime.fromisoformat(row["ends_at"])
    if (start.tzinfo is None or end.tzinfo is None
            or start >= end or world.simulation_time != end
            or not row["fingerprint"]):
        raise LivelihoodEconomicError("B owner requires completed positive physical duration.")
    return row


def _signed_person(c, world: WorldState, actor: CharacterState) -> None:
    if (actor.world_id != world.world_id
            or actor.body.location_id not in world.locations):
        raise LivelihoodEconomicError("Foreign or inaccessible resident.")
    row = c.execute("""SELECT state_json FROM character_snapshots
        WHERE world_id=? AND character_id=?""",
        (world.world_id, actor.character_id)).fetchone()
    if row is None:
        raise LivelihoodEconomicError("Resident is not persisted in this world.")
    saved = CharacterState.model_validate_json(row["state_json"])
    if saved.body.location_id != actor.body.location_id:
        raise LivelihoodEconomicError("Actual resident location changed.")


@dataclass(frozen=True)
class PaidHarvestBindingV1:
    action_id: str
    world_id: str
    actor_id: str
    duration_seconds: int
    agreement_id: str
    amount_minor: int


@dataclass(frozen=True)
class PaidHarvestCompletionV1:
    receipt_id: str
    harvest_id: str
    stock_id: str
    wage_transaction_id: str
    amount_minor: int


@dataclass(frozen=True)
class PaidLocalPurchaseStartV1:
    action_id: str
    world_id: str
    actor_id: str
    offer_id: str
    location_id: str
    duration_contract: str
    duration_seconds: int
    unit_price_minor: int
    currency: str


@dataclass(frozen=True)
class PaidLocalPurchaseV1:
    receipt_id: str
    purchase_id: str
    transaction_id: str
    received_stack_id: str
    amount_minor: int


@dataclass(frozen=True)
class OwnedFoodClaimV1:
    """Authoritative personal resource and original paid purchase for Biology."""
    stack: ResourceStack
    purchase: EnterprisePurchase
    duration_seconds: int


@dataclass(frozen=True)
class EatenStockDebitV1:
    """Fields align with Biology #210 TrustedOwnedFoodDebitV1."""
    world_id: str
    action_id: str
    actor_id: str
    location_id: str
    stack_id: str
    purchase_id: str
    purchase_transaction_id: str
    debit_receipt_id: str
    resource_type: str
    unit: str
    consumed_units: int
    quantity_before_units: int
    quantity_after_units: int
    completed_at: datetime


def order_local_buyer_opportunities_v1(
    c: sqlite3.Connection, world: WorldState, location_id: str,
    eligible_actor_ids: tuple[str, ...],
) -> tuple[str, ...]:
    """Trusted ordering ONLY. Core independently decides lawful invitations.

    One world-property experimental factor; no filtering on funds, price, need,
    worker motivation, inventory or private cognition. Equal-role tie: stable ID.
    Non-eligible candidates and remote/foreign identities fail, not reclassified.
    """
    mode = world.properties.get(BUYER_ORDER_PROPERTY, "manager_first")
    if mode not in BUYER_ORDER_MODES:
        raise LivelihoodEconomicError("Unknown experimental buyer-order factor.")
    if (location_id not in world.locations or not isinstance(eligible_actor_ids, tuple)
            or len(set(eligible_actor_ids)) != len(eligible_actor_ids)):
        raise LivelihoodEconomicError("Malformed local buyer opportunity set.")
    ranks = {}
    for actor_id in eligible_actor_ids:
        row = c.execute("""SELECT state_json FROM character_snapshots
            WHERE world_id=? AND character_id=?""",
            (world.world_id, actor_id)).fetchone()
        if row is None or CharacterState.model_validate_json(
                row["state_json"]).body.location_id != location_id:
            raise LivelihoodEconomicError("Opportunity contains remote or foreign buyer.")
        is_manager, is_worker = False, False
        for m in c.execute("""SELECT * FROM organization_memberships
            WHERE world_id=? AND character_id=? AND left_at IS NULL""",
            (world.world_id, actor_id)):
            member = OrganizationMembership.model_validate_json(m["membership_json"])
            if (member.membership_id != m["membership_id"]
                    or member.world_id != m["world_id"]
                    or member.organization_id != m["organization_id"]
                    or member.character_id != m["character_id"]
                    or member.left_at is not None):
                raise LivelihoodEconomicError("Unreconciled buyer membership.")
            is_manager |= member.role in (OrganizationRole.FOUNDER, OrganizationRole.MANAGER)
            is_worker |= member.role == OrganizationRole.WORKER
        for contract_row in c.execute("""SELECT contract_id FROM employment_contracts
            WHERE world_id=? AND worker_character_id=? AND status='active'""",
            (world.world_id, actor_id)):
            signed = _signed_employment_contract(
                c, contract_row["contract_id"], world.world_id)
            is_worker |= signed.status == EmploymentStatus.ACTIVE
        role = 0 if is_manager else 1 if is_worker else 2
        if mode == "worker_first":
            role = 0 if (is_worker and not is_manager) else 1 if is_manager else 2
        ranks[actor_id] = role
    return tuple(sorted(eligible_actor_ids, key=lambda aid: (ranks[aid], aid)))


class EconomyBLivelihoodOwnerV1:
    """Trusted, opt-in owner functions for Core #212 and Biology #210.

    Core must register economic action kinds and preserve the single writer.
    Local purchases and food debits intentionally do NOT advance the clock or
    award nutrition. Core/Biology do that only at real action completion.
    """

    contract_version = CONTRACT_VERSION

    def __init__(self, store: SQLiteStore):
        self.store = store
        # Avoid side-effectful constructors opening an independent connection.
        self.enterprise = object.__new__(EnterpriseEngine)
        self.enterprise.store = store
        self.compensation = object.__new__(HarvestCompensationEngine)
        self.compensation.store = store
        self.harvest = TimedRenewableHarvestAuthority(self.compensation)

    @staticmethod
    def install_schema(c: sqlite3.Connection) -> None:
        _writer(c)
        c.execute("""CREATE TABLE IF NOT EXISTS economy_b_harvest_bindings_v1(
            world_id TEXT NOT NULL, action_id TEXT NOT NULL PRIMARY KEY,
            actor_id TEXT NOT NULL, fingerprint TEXT NOT NULL,
            contract_id TEXT NOT NULL, agreement_id TEXT NOT NULL,
            starts_at TEXT NOT NULL, ends_at TEXT NOT NULL,
            start_world_sha256 TEXT NOT NULL, start_actor_sha256 TEXT NOT NULL,
            request_json TEXT NOT NULL, authorization_json TEXT NOT NULL,
            state TEXT NOT NULL CHECK(state IN ('active','completed','cancelled')))""")
        c.execute("""CREATE TABLE IF NOT EXISTS economy_b_harvest_receipts_v1(
            world_id TEXT NOT NULL, action_id TEXT NOT NULL PRIMARY KEY,
            receipt_json TEXT NOT NULL)""")
        c.execute("""CREATE TABLE IF NOT EXISTS economy_b_purchase_intents_v1(
            world_id TEXT NOT NULL, action_id TEXT NOT NULL PRIMARY KEY,
            actor_id TEXT NOT NULL, fingerprint TEXT NOT NULL,
            offer_id TEXT NOT NULL, location_id TEXT NOT NULL,
            started_at TEXT NOT NULL, ends_at TEXT NOT NULL,
            duration_contract TEXT NOT NULL, listing_json TEXT NOT NULL,
            state TEXT NOT NULL CHECK(state IN ('active','completed','cancelled')))""")
        c.execute("""CREATE TABLE IF NOT EXISTS economy_b_purchase_receipts_v1(
            world_id TEXT NOT NULL, action_id TEXT NOT NULL PRIMARY KEY,
            actor_id TEXT NOT NULL, offer_id TEXT NOT NULL,
            receipt_json TEXT NOT NULL)""")
        c.execute("""CREATE TABLE IF NOT EXISTS economy_b_eat_claims_v1(
            world_id TEXT NOT NULL, action_id TEXT NOT NULL PRIMARY KEY,
            actor_id TEXT NOT NULL, stack_id TEXT NOT NULL,
            purchase_id TEXT NOT NULL, fingerprint TEXT NOT NULL,
            started_at TEXT NOT NULL, ends_at TEXT NOT NULL,
            state TEXT NOT NULL CHECK(state IN ('active','consumed','cancelled')))""")
        c.execute("""CREATE INDEX IF NOT EXISTS idx_economy_b_eat_claim_stock_v1
            ON economy_b_eat_claims_v1(world_id,stack_id,state)""")
        # Protect *all* legacy and new stock modifications while B eat has
        # an outstanding hold, not just the new owner completion path.
        c.execute("""CREATE TRIGGER IF NOT EXISTS guard_b_eat_stock_update_v1
            BEFORE UPDATE ON resource_stacks
            WHEN NEW.quantity < (SELECT COUNT(*) FROM economy_b_eat_claims_v1
                WHERE world_id=OLD.world_id AND stack_id=OLD.stack_id
                  AND state='active')
              OR (EXISTS(SELECT 1 FROM economy_b_eat_claims_v1
                WHERE world_id=OLD.world_id AND stack_id=OLD.stack_id
                  AND state='active') AND (
                NEW.world_id!=OLD.world_id OR NEW.owner_character_id!=OLD.owner_character_id
                OR NEW.location_id!=OLD.location_id OR NEW.resource_type!=OLD.resource_type
                OR NEW.is_carried!=OLD.is_carried))
            BEGIN SELECT RAISE(ABORT,'reserved B food cannot move or be spent'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS guard_b_eat_stock_delete_v1
            BEFORE DELETE ON resource_stacks
            WHEN EXISTS(SELECT 1 FROM economy_b_eat_claims_v1
                WHERE world_id=OLD.world_id AND stack_id=OLD.stack_id
                  AND state='active')
            BEGIN SELECT RAISE(ABORT,'reserved B food cannot be deleted'); END""")
        c.execute("""CREATE TABLE IF NOT EXISTS economy_b_eat_debits_v1(
            world_id TEXT NOT NULL, action_id TEXT NOT NULL PRIMARY KEY,
            actor_id TEXT NOT NULL, stack_id TEXT NOT NULL,
            receipt_json TEXT NOT NULL)""")

    def authorize_harvest_start(
        self, c: sqlite3.Connection, world: WorldState, actor: CharacterState,
        *, action_id: str, fingerprint: str, contract_id: str,
        request: TimedHarvestRequest, duration_seconds: int,
    ) -> PaidHarvestBindingV1:
        """Before Core inserts active action; must share Core's CAS/transaction."""
        _writer(c)
        if (not action_id or not fingerprint or len(fingerprint) > 200
                or type(duration_seconds) is not int or duration_seconds <= 0):
            raise LivelihoodEconomicError("Harvest lacks signed physical start.")
        _signed_person(c, world, actor)
        # Biology verifies real source stock, place, finite duration and body.
        authorized = self.harvest._inspect(c, world, actor, request)
        agreement = self.compensation.resolve(c, world, actor, request)
        if (authorized.duration_seconds != duration_seconds
                or agreement.employment_contract_id != contract_id
                or agreement.fee_minor <= 0):
            raise LivelihoodEconomicError("Unfunded or physically mismatched harvest.")
        # B start claims share the actual finite source. Two pending actions
        # cannot reserve the same source quantity, even with different actors.
        # Legacy/other-authority extraction must still be rechecked at settle.
        active = c.execute("""SELECT request_json FROM economy_b_harvest_bindings_v1
            WHERE world_id=? AND state='active'""",
            (world.world_id,)).fetchall()
        held = 0
        for binding in active:
            earlier = TimedHarvestRequest.model_validate_json(binding["request_json"])
            if earlier.source_id == request.source_id:
                held += earlier.quantity
                if (earlier.organization_id == request.organization_id
                        and earlier.local_day == request.local_day):
                    raise LivelihoodEconomicError("This organization has pending source extraction.")
        from app.simulation.renewable_resources import RenewableResourceEngine
        source = RenewableResourceEngine._source(c, request.source_id)
        if held + request.quantity > source.available_quantity:
            raise LivelihoodEconomicError("Finite shared harvest stock already reserved.")
        reservation = reserve_paid_action_in_transaction(
            c, world_id=world.world_id, action_id=action_id,
            fingerprint=fingerprint, contract_id=contract_id,
            worker_id=actor.character_id, starts_at=world.simulation_time,
            duration_seconds=duration_seconds, kind="harvest",
            service_agreement_id=agreement.agreement_id)
        if reservation.amount_minor != agreement.fee_minor:
            raise LivelihoodEconomicError("Cash hold differs from accepted wage.")
        c.execute("""INSERT INTO economy_b_harvest_bindings_v1
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,'active')""",
            (world.world_id, action_id, actor.character_id, fingerprint,
             contract_id, agreement.agreement_id, world.simulation_time.isoformat(),
             (world.simulation_time + timedelta(seconds=duration_seconds)).isoformat(),
             _hash(world.model_dump_json()), _hash(actor.model_dump_json()),
             request.model_dump_json(), authorized.model_dump_json()))
        return PaidHarvestBindingV1(
            action_id, world.world_id, actor.character_id,
            duration_seconds, agreement.agreement_id, agreement.fee_minor)

    def complete_harvest(
        self, c: sqlite3.Connection, start_world: WorldState,
        start_actor: CharacterState, end_world: WorldState, *,
        action_id: str,
    ) -> PaidHarvestCompletionV1:
        """Material+service wage once. Core/Biology apply exertion separately.

        START snapshots are Core-authoritative copies; hashes compare to the
        immutable start stored with the accepted claim, NOT editable event JSON.
        """
        _writer(c)
        row = c.execute("SELECT * FROM economy_b_harvest_bindings_v1 WHERE action_id=?",
                        (action_id,)).fetchone()
        if row is None or row["world_id"] != end_world.world_id or row["state"] != "active":
            raise LivelihoodEconomicError("Harvest start binding absent or already settled.")
        action = _action(c, end_world, row["actor_id"], action_id, "harvest")
        if (action["fingerprint"] != row["fingerprint"]
                or action["started_at"] != row["starts_at"]
                or action["ends_at"] != row["ends_at"]
                or start_world.world_id != end_world.world_id
                or start_world.simulation_time.isoformat() != row["starts_at"]
                or _hash(start_world.model_dump_json()) != row["start_world_sha256"]
                or _hash(start_actor.model_dump_json()) != row["start_actor_sha256"]
                or start_actor.character_id != row["actor_id"]):
            raise LivelihoodEconomicError("Harvest provenance or start-state CAS changed.")
        request = TimedHarvestRequest.model_validate_json(row["request_json"])
        authorization = TimedHarvestAuthorization.model_validate_json(row["authorization_json"])
        # Biology's original adapter expects the validated START snapshot and
        # end_at; it reconciles the real source, owned material and signed wage.
        physical = self.harvest.settle(
            c, start_world, start_actor, request, authorization,
            end_world.simulation_time, action_id)
        proof = c.execute("""SELECT * FROM harvest_service_payments_v1
            WHERE action_id=? AND world_id=?""",
            (action_id, end_world.world_id)).fetchone()
        if proof is None or not proof["transaction_id"]:
            raise LivelihoodEconomicError("Paid harvest lacks genuine payroll.")
        payment = HarvestServicePayment.model_validate_json(proof["receipt_json"])
        if (payment.action_id != action_id or payment.harvest_id != physical.harvest_id
                or payment.agreement_id != row["agreement_id"]
                or payment.employment_contract_id != row["contract_id"]
                or payment.worker_id != row["actor_id"]
                or payment.transaction_id != proof["transaction_id"]
                or payment.amount_minor <= 0):
            raise LivelihoodEconomicError("Harvest material/payroll identity mismatch.")
        release_action_claim_in_transaction(
            c, world_id=end_world.world_id, action_id=action_id,
            fingerprint=row["fingerprint"], outcome="complete",
            at=end_world.simulation_time)
        receipt = PaidHarvestCompletionV1(
            "economy:b-harvest:" + action_id, physical.harvest_id,
            physical.resulting_stack_id, payment.transaction_id,
            payment.amount_minor)
        c.execute("UPDATE economy_b_harvest_bindings_v1 SET state='completed' WHERE action_id=?",
                  (action_id,))
        c.execute("INSERT INTO economy_b_harvest_receipts_v1 VALUES(?,?,?)",
                  (end_world.world_id, action_id, _json(receipt.__dict__)))
        return receipt

    @staticmethod
    def cancel_harvest(c: sqlite3.Connection, world: WorldState, *,
                       action_id: str, fingerprint: str) -> None:
        _writer(c)
        row = c.execute("SELECT * FROM economy_b_harvest_bindings_v1 WHERE action_id=?",
                        (action_id,)).fetchone()
        if (row is None or row["world_id"] != world.world_id
                or row["fingerprint"] != fingerprint or row["state"] != "active"):
            raise LivelihoodEconomicError("Cannot cancel unsigned harvest.")
        release_action_claim_in_transaction(
            c, world_id=world.world_id, action_id=action_id,
            fingerprint=fingerprint, outcome="cancel", at=world.simulation_time)
        c.execute("UPDATE economy_b_harvest_bindings_v1 SET state='cancelled' WHERE action_id=?",
                  (action_id,))

    @staticmethod
    def _local_flour_listing(c: sqlite3.Connection, world: WorldState,
                             actor: CharacterState, offer_id: str) -> EnterpriseOffer:
        """Reconcile public SQL/JSON, seller ownership and co-location."""
        row = c.execute("SELECT * FROM enterprise_offers WHERE offer_id=?",
                        (offer_id,)).fetchone()
        if row is None:
            raise LivelihoodEconomicError("No listed local food offer.")
        offer = EnterpriseOffer.model_validate_json(row["offer_json"])
        if (offer.offer_id != row["offer_id"] or offer.world_id != row["world_id"]
                or offer.seller_organization_id != row["seller_organization_id"]
                or offer.stack_id != row["stack_id"]
                or offer.location_id != row["location_id"]
                or offer.status.value != row["status"]
                or offer.world_id != world.world_id
                or offer.location_id != actor.body.location_id
                or offer.resource_type != "flour" or offer.unit != "units"
                or offer.status != EnterpriseOfferStatus.ACTIVE
                or offer.created_at > world.simulation_time
                or offer.remaining_quantity < 1 or offer.unit_price_minor <= 0):
            raise LivelihoodEconomicError("Offer is unavailable, foreign or not local flour.")
        seller = EnterpriseEngine._org(c, offer.seller_organization_id)
        stack = EnterpriseEngine._stack(c, offer.stack_id)
        org_row = c.execute("""SELECT * FROM organizations
            WHERE organization_id=? AND world_id=?""",
            (offer.seller_organization_id, world.world_id)).fetchone()
        stock_row = c.execute("""SELECT * FROM organization_resources
            WHERE stack_id=? AND world_id=?""",
            (offer.stack_id, world.world_id)).fetchone()
        if (org_row is None or stock_row is None
                or seller.organization_id != org_row["organization_id"]
                or seller.world_id != org_row["world_id"]
                or seller.status.value != org_row["status"]
                or stack.stack_id != stock_row["stack_id"]
                or stack.world_id != stock_row["world_id"]
                or stack.organization_id != stock_row["organization_id"]
                or stack.location_id != stock_row["location_id"]
                or stack.resource_type != stock_row["resource_type"]
                or stack.quantity != stock_row["quantity"]):
            raise LivelihoodEconomicError("Offer seller or stock SQL/JSON identity mismatch.")
        if (seller.world_id != world.world_id or seller.status.value == "dissolved"
                or seller.currency != offer.currency
                or stack.world_id != world.world_id
                or stack.organization_id != offer.seller_organization_id
                or stack.location_id != offer.location_id
                or stack.resource_type != offer.resource_type
                or stack.unit != offer.unit or stack.quantity < 1):
            raise LivelihoodEconomicError("Listed stock lacks seller-owned local inventory.")
        facility = c.execute("""SELECT 1 FROM organization_facilities
            WHERE world_id=? AND organization_id=? AND location_id=? AND active=1""",
            (world.world_id, seller.organization_id, offer.location_id)).fetchone()
        if facility is None:
            raise LivelihoodEconomicError("Listing has no active local seller facility.")
        return offer

    def authorize_purchase_start(
        self, c: sqlite3.Connection, world: WorldState, actor: CharacterState,
        *, action_id: str, fingerprint: str, offer_id: str,
        duration_seconds: int,
    ) -> PaidLocalPurchaseStartV1:
        """One signed, five-minute B local purchase attempt; NO early sale.

        Called before Core inserts active action. Core owns actor consent,
        immutable fingerprint, all-twelve-body time and the single transaction.
        """
        _writer(c)
        if (not action_id or not fingerprint or len(fingerprint) > 200
                or not offer_id or type(duration_seconds) is not int
                or duration_seconds != B_BUY_DURATION_SECONDS):
            raise LivelihoodEconomicError("B buy requires signed 300-second owner duration.")
        if (world.simulation_time.tzinfo is None
                or world.simulation_time.utcoffset() != timedelta(0)):
            raise LivelihoodEconomicError("B buy needs authoritative UTC start.")
        _signed_person(c, world, actor)
        started = world.simulation_time.isoformat()
        ends = (world.simulation_time + timedelta(seconds=B_BUY_DURATION_SECONDS)).isoformat()
        prev = c.execute("""SELECT * FROM economy_b_purchase_intents_v1
            WHERE action_id=? AND world_id=?""",
            (action_id, world.world_id)).fetchone()
        if prev is not None:
            if (prev["state"] != "active" or prev["actor_id"] != actor.character_id
                    or prev["fingerprint"] != fingerprint
                    or prev["offer_id"] != offer_id
                    or prev["location_id"] != actor.body.location_id
                    or prev["started_at"] != started or prev["ends_at"] != ends
                    or prev["duration_contract"] != B_BUY_DURATION_CONTRACT):
                raise LivelihoodEconomicError("Buy start replay changed signed intent.")
            offer = EnterpriseOffer.model_validate_json(prev["listing_json"])
        else:
            offer = self._local_flour_listing(c, world, actor, offer_id)
            wallet_row = c.execute("""SELECT account_id FROM economic_accounts
                WHERE world_id=? AND account_type='character' AND owner_id=?
                  AND currency=?""",
                (world.world_id, actor.character_id, offer.currency)).fetchone()
            if wallet_row is None:
                raise LivelihoodEconomicError("Buyer has no wallet in offer currency.")
            from app.simulation.economic_reservations import available_cash_in_transaction
            wallet = _account(c, wallet_row["account_id"])
            if (wallet.world_id != world.world_id
                    or wallet.owner_id != actor.character_id
                    or wallet.account_type.value != "character"
                    or available_cash_in_transaction(c, world.world_id,
                        wallet.account_id) < offer.unit_price_minor):
                raise LivelihoodEconomicError("Buyer cannot afford accepted public price.")
            c.execute("""INSERT INTO economy_b_purchase_intents_v1
                VALUES(?,?,?,?,?,?,?,?,?,?,'active')""",
                (world.world_id, action_id, actor.character_id, fingerprint,
                 offer_id, actor.body.location_id, started, ends,
                 B_BUY_DURATION_CONTRACT, offer.model_dump_json()))
        return PaidLocalPurchaseStartV1(
            action_id, world.world_id, actor.character_id, offer_id,
            actor.body.location_id, B_BUY_DURATION_CONTRACT,
            B_BUY_DURATION_SECONDS, offer.unit_price_minor, offer.currency)

    @staticmethod
    def cancel_purchase(c: sqlite3.Connection, world: WorldState, *,
                        action_id: str, fingerprint: str) -> None:
        """Core-approved cancellation of an intent, with no money or stock."""
        _writer(c)
        row = c.execute("""SELECT * FROM economy_b_purchase_intents_v1
            WHERE action_id=? AND world_id=?""",
            (action_id, world.world_id)).fetchone()
        if (row is None or row["state"] != "active"
                or row["fingerprint"] != fingerprint):
            raise LivelihoodEconomicError("No matching signed B buy to cancel.")
        c.execute("""UPDATE economy_b_purchase_intents_v1 SET state='cancelled'
            WHERE action_id=? AND world_id=? AND state='active'""",
            (action_id, world.world_id))

    def complete_purchase(
        self, c: sqlite3.Connection, world: WorldState, actor: CharacterState,
        *, action_id: str, offer_id: str,
    ) -> PaidLocalPurchaseV1:
        """Settle signed 300s B attempt; reprice/depletion/cancellation can fail."""
        action = _action(c, world, actor.character_id, action_id, "buy")
        _signed_person(c, world, actor)
        binding = c.execute("""SELECT * FROM economy_b_purchase_intents_v1
            WHERE action_id=? AND world_id=?""",
            (action_id, world.world_id)).fetchone()
        if (binding is None or binding["actor_id"] != actor.character_id
                or binding["offer_id"] != offer_id
                or binding["location_id"] != actor.body.location_id
                or binding["fingerprint"] != action["fingerprint"]
                or binding["started_at"] != action["started_at"]
                or binding["ends_at"] != action["ends_at"]
                or binding["duration_contract"] != B_BUY_DURATION_CONTRACT
                or datetime.fromisoformat(action["ends_at"]) -
                    datetime.fromisoformat(action["started_at"]) !=
                    timedelta(seconds=B_BUY_DURATION_SECONDS)
                or binding["state"] not in ("active", "completed")):
            raise LivelihoodEconomicError("Missing signed positive-time B buy start.")
        previous = c.execute("""SELECT * FROM economy_b_purchase_receipts_v1
            WHERE world_id=? AND action_id=?""",
            (world.world_id, action_id)).fetchone()
        if previous is not None:
            if (binding["state"] != "completed"
                    or previous["actor_id"] != actor.character_id
                    or previous["offer_id"] != offer_id):
                raise LivelihoodEconomicError("Purchase replay changed actor or listing.")
            return PaidLocalPurchaseV1(**json.loads(previous["receipt_json"]))
        if binding["state"] != "active":
            raise LivelihoodEconomicError("Completed buy is missing its settlement receipt.")
        accepted = EnterpriseOffer.model_validate_json(binding["listing_json"])
        current = self._local_flour_listing(c, world, actor, offer_id)
        # Other buyers can take stock. Seller can reprice/cancel: the old
        # consent cannot silently accept a new price; no pre-sale guarantee.
        if (accepted.offer_id != current.offer_id
                or accepted.world_id != current.world_id
                or accepted.seller_organization_id != current.seller_organization_id
                or accepted.stack_id != current.stack_id
                or accepted.location_id != current.location_id
                or accepted.resource_type != current.resource_type
                or accepted.unit != current.unit
                or accepted.currency != current.currency
                or accepted.unit_price_minor != current.unit_price_minor):
            raise LivelihoodEconomicError("Offer identity or price changed since acceptance.")
        purchase = self.enterprise.purchase(
            offer_id, actor.character_id, 1, world.simulation_time,
            "economy-b-buy:" + action_id, _connection=c)
        if (purchase.buyer_character_id != actor.character_id
                or purchase.buyer_organization_id is not None
                or purchase.offer_id != offer_id or purchase.quantity != 1
                or purchase.amount_minor != accepted.unit_price_minor
                or purchase.world_id != world.world_id):
            raise LivelihoodEconomicError("Purchase identity or price mismatch.")
        self._verify_purchase(c, world.world_id, actor.character_id, purchase)
        result = PaidLocalPurchaseV1(
            "economy:b-buy:" + action_id, purchase.purchase_id,
            purchase.transaction_id, purchase.received_stack_id,
            purchase.amount_minor)
        c.execute("INSERT INTO economy_b_purchase_receipts_v1 VALUES(?,?,?,?,?)",
                  (world.world_id, action_id, actor.character_id, offer_id,
                   _json(result.__dict__)))
        changed = c.execute("""UPDATE economy_b_purchase_intents_v1
            SET state='completed' WHERE action_id=? AND world_id=? AND state='active'""",
            (action_id, world.world_id))
        if changed.rowcount != 1:
            raise LivelihoodEconomicError("Purchase intent was concurrently closed.")
        return result

    @staticmethod
    def _verify_purchase(c: sqlite3.Connection, world_id: str,
                         actor_id: str, purchase: EnterprisePurchase) -> None:
        """Payment and purchase proof; a forged purchase row is not edible food."""
        offer_row = c.execute("""SELECT * FROM enterprise_offers WHERE offer_id=?""",
                              (purchase.offer_id,)).fetchone()
        tx_row = c.execute("""SELECT transaction_json FROM economic_transactions
            WHERE transaction_id=? AND world_id=?""",
            (purchase.transaction_id, world_id)).fetchone()
        if offer_row is None or tx_row is None:
            raise LivelihoodEconomicError("Purchase has no seller or economic transaction.")
        offer = EnterpriseOffer.model_validate_json(offer_row["offer_json"])
        tx = EconomicTransaction.model_validate_json(tx_row["transaction_json"])
        seller = c.execute("""SELECT organization_json FROM organizations
            WHERE organization_id=? AND world_id=?""",
            (offer.seller_organization_id, world_id)).fetchone()
        if seller is None:
            raise LivelihoodEconomicError("Purchased stock lacks actual seller.")
        from app.domain.organization import Organization
        org = Organization.model_validate_json(seller["organization_json"])
        debit = _account(c, tx.debit_account_id)
        credit = _account(c, tx.credit_account_id)
        if (purchase.world_id != world_id
                or purchase.buyer_character_id != actor_id
                or purchase.buyer_organization_id is not None
                or purchase.quantity != 1
                or tx.world_id != world_id or tx.kind != "enterprise_sale"
                or tx.reference_id != purchase.offer_id
                or tx.amount_minor != purchase.amount_minor
                or tx.transaction_id != purchase.transaction_id
                or debit.owner_id != actor_id or debit.account_type.value != "character"
                or credit.owner_id != org.organization_id
                or credit.account_id != org.treasury_account_id
                or tx.currency != offer.currency):
            # The listing may be legitimately repriced AFTER a paid purchase;
            # the immutable transaction amount is the historic price.
            raise LivelihoodEconomicError("Food must have a genuine paid personal transfer.")
        postings = c.execute("""SELECT account_id,amount_minor FROM economic_ledger_entries
            WHERE transaction_id=? AND world_id=?""",
            (tx.transaction_id, world_id)).fetchall()
        if (len(postings) != 2 or
                sorted((p["account_id"], p["amount_minor"]) for p in postings) !=
                sorted(((debit.account_id, -tx.amount_minor),
                        (credit.account_id, tx.amount_minor)))):
            raise LivelihoodEconomicError("Food purchase ledger must reconcile.")

    @staticmethod
    def _verified_paid_food_origin(
        c: sqlite3.Connection, world_id: str, actor_id: str,
        stack: ResourceStack, purchase: EnterprisePurchase,
    ) -> None:
        """Bind B sale, signed start, paid receipt and delivered stock identity.

        The purchase JSON alone is NOT an authoritative proof of which stack
        EnterpriseEngine.purchase created. This check runs both at eat start
        and at final debit, using the original B settlement receipt.
        Legacy non-B personal purchases retain their historical paid proof.
        """
        offer_row = c.execute(
            "SELECT * FROM enterprise_offers WHERE offer_id=? AND world_id=?",
            (purchase.offer_id, world_id),
        ).fetchone()
        if offer_row is None:
            raise LivelihoodEconomicError("Food purchase lacks original local offer.")
        offer = EnterpriseOffer.model_validate_json(offer_row["offer_json"])
        if (offer.offer_id != offer_row["offer_id"]
                or offer.world_id != offer_row["world_id"]
                or offer.seller_organization_id != offer_row["seller_organization_id"]
                or offer.stack_id != offer_row["stack_id"]
                or offer.location_id != offer_row["location_id"]
                or offer.resource_type != stack.resource_type
                or offer.unit != stack.unit or offer.resource_type != "flour"
                or offer.unit != "units"
                or stack.world_id != purchase.world_id
                or stack.owner_character_id != actor_id
                or stack.location_id != offer.location_id
                or stack.created_at != purchase.occurred_at
                or stack.quantity > purchase.quantity
                or stack.updated_at < stack.created_at):
            raise LivelihoodEconomicError("Received flour is not the original sold stock.")

        # A second proof referring to either this purchase OR this stack is
        # ambiguous, even when one of its receipts looks otherwise valid.
        proofs = []
        for row in c.execute(
            "SELECT * FROM economy_b_purchase_receipts_v1 WHERE world_id=?",
            (world_id,),
        ):
            try:
                data = json.loads(row["receipt_json"])
                if (not isinstance(data, dict)
                        or set(data) != {"receipt_id", "purchase_id",
                                        "transaction_id", "received_stack_id",
                                        "amount_minor"}):
                    raise ValueError("Malformed B purchase receipt")
                receipt = PaidLocalPurchaseV1(**data)
            except (ValueError, TypeError, KeyError) as exc:
                raise LivelihoodEconomicError("Unverifiable B purchase receipt.") from exc
            if (receipt.purchase_id == purchase.purchase_id
                    or receipt.received_stack_id == stack.stack_id):
                proofs.append((row, receipt))

        is_b = purchase.idempotency_key.startswith("economy-b-buy:")
        if not is_b:
            if proofs:
                raise LivelihoodEconomicError("B receipt conflicts with legacy purchase.")
            return

        action_id = purchase.idempotency_key[len("economy-b-buy:"):]
        if (not action_id or purchase.quantity != 1
                or len(proofs) != 1):
            raise LivelihoodEconomicError("B food lacks unique signed paid origin.")
        row, receipt = proofs[0]
        if (row["world_id"] != world_id or row["action_id"] != action_id
                or row["actor_id"] != actor_id
                or row["offer_id"] != purchase.offer_id
                or receipt.receipt_id != "economy:b-buy:" + action_id
                or receipt.purchase_id != purchase.purchase_id
                or receipt.transaction_id != purchase.transaction_id
                or receipt.received_stack_id != stack.stack_id
                or receipt.received_stack_id != purchase.received_stack_id
                or receipt.amount_minor != purchase.amount_minor):
            raise LivelihoodEconomicError("Paid B stock differs from original receipt.")

        intent = c.execute(
            "SELECT * FROM economy_b_purchase_intents_v1 "
            "WHERE world_id=? AND action_id=?", (world_id, action_id),
        ).fetchone()
        action = c.execute(
            "SELECT * FROM core_activity_actions_v1 "
            "WHERE world_id=? AND action_id=?", (world_id, action_id),
        ).fetchone()
        if (intent is None or action is None
                or intent["state"] != "completed"
                or intent["actor_id"] != actor_id
                or intent["offer_id"] != purchase.offer_id
                or intent["location_id"] != offer.location_id
                or intent["duration_contract"] != B_BUY_DURATION_CONTRACT
                or action["actor_id"] != actor_id or action["kind"] != "buy"
                or action["status"] not in ("active", "completed")
                or not action["fingerprint"]
                or action["fingerprint"] != intent["fingerprint"]
                or action["started_at"] != intent["started_at"]
                or action["ends_at"] != intent["ends_at"]):
            raise LivelihoodEconomicError("B receipt has no signed purchase action.")
        try:
            started = datetime.fromisoformat(action["started_at"])
            ended = datetime.fromisoformat(action["ends_at"])
            accepted = EnterpriseOffer.model_validate_json(intent["listing_json"])
        except (ValueError, TypeError) as exc:
            raise LivelihoodEconomicError("Unverifiable original B purchase terms.") from exc
        if (started.tzinfo is None or ended.tzinfo is None
                or ended - started != timedelta(seconds=B_BUY_DURATION_SECONDS)
                or purchase.occurred_at != ended
                or accepted.offer_id != purchase.offer_id
                or accepted.world_id != world_id
                or accepted.seller_organization_id != offer.seller_organization_id
                or accepted.stack_id != offer.stack_id
                or accepted.location_id != offer.location_id
                or accepted.resource_type != offer.resource_type
                or accepted.unit != offer.unit
                or accepted.currency != offer.currency
                or accepted.unit_price_minor != purchase.amount_minor):
            # Do not compare today's price/status/remaining stock: the seller
            # can legitimately reprice, cancel, or sell later.
            raise LivelihoodEconomicError("B receipt disagrees with original paid sale.")

    def _paid_food_source(
        self, c: sqlite3.Connection, world: WorldState, actor: CharacterState,
        stack_id: str,
    ) -> tuple[ResourceStack, EnterprisePurchase]:
        """Trusted, SQL-reconciled personal flour and one genuine paid origin."""
        _writer(c)
        _signed_person(c, world, actor)
        row = c.execute("""SELECT * FROM resource_stacks WHERE stack_id=? AND world_id=?""",
                        (stack_id, world.world_id)).fetchone()
        if row is None:
            raise LivelihoodEconomicError("Personally held food does not exist.")
        stack = ResourceStack.model_validate_json(row["stack_json"])
        if (stack.stack_id != row["stack_id"] or stack.world_id != row["world_id"]
                or stack.owner_character_id != row["owner_character_id"]
                or stack.location_id != row["location_id"]
                or stack.resource_type != row["resource_type"]
                or stack.is_carried != bool(row["is_carried"])
                or stack.quantity != row["quantity"]
                or stack.owner_character_id != actor.character_id
                or stack.location_id != actor.body.location_id
                or not stack.is_carried or stack.resource_type != "flour"
                or stack.unit != "units" or stack.quantity < 1):
            raise LivelihoodEconomicError("Personal flour ownership or SQL/JSON differs.")
        matches = []
        for r in c.execute("""SELECT * FROM enterprise_purchases
            WHERE world_id=?""", (world.world_id,)):
            p = EnterprisePurchase.model_validate_json(r["purchase_json"])
            if p.received_stack_id != stack_id:
                continue
            if (p.purchase_id != r["purchase_id"] or p.world_id != r["world_id"]
                    or p.offer_id != r["offer_id"]
                    or p.idempotency_key != r["idempotency_key"]
                    or p.buyer_character_id != actor.character_id
                    or p.buyer_organization_id is not None
                    or p.quantity < 1):
                raise LivelihoodEconomicError("Forged food purchase SQL/JSON title.")
            self._verify_purchase(c, world.world_id, actor.character_id, p)
            self._verified_paid_food_origin(c, world.world_id, actor.character_id,
                                            stack, p)
            matches.append(p)
        if len(matches) != 1:
            raise LivelihoodEconomicError("Personal flour lacks unique paid origin.")
        return stack, matches[0]

    @staticmethod
    def _unencumbered_food(c, world_id: str, stack_id: str,
                           stack_quantity: int) -> int:
        """Include legacy production/sale promises and existing B claims."""
        from app.simulation.economy import EconomicEngine
        reserved = EconomicEngine._reserved_by_production(c, stack_id)
        if c.execute("""SELECT 1 FROM sqlite_master WHERE type='table'
            AND name='resource_offers'""").fetchone():
            from app.domain.inventory import ResourceOffer
            active = c.execute("""SELECT offer_json FROM resource_offers
                WHERE stack_id=? AND status='active'""", (stack_id,)).fetchall()
            reserved += sum(ResourceOffer.model_validate_json(r["offer_json"]).quantity
                            for r in active)
        if c.execute("""SELECT 1 FROM sqlite_master WHERE type='table'
            AND name='economic_action_materials_v1'""").fetchone():
            reserved += c.execute("""SELECT COALESCE(SUM(quantity),0)
                FROM economic_action_materials_v1
                WHERE world_id=? AND kind='personal' AND stack_id=? AND state='active'""",
                (world_id, stack_id)).fetchone()[0]
        reserved += c.execute("""SELECT COUNT(*) FROM economy_b_eat_claims_v1
            WHERE world_id=? AND stack_id=? AND state='active'""",
            (world_id, stack_id)).fetchone()[0]
        return stack_quantity - int(reserved)

    def authorize_eat_start(
        self, c: sqlite3.Connection, world: WorldState, actor: CharacterState,
        *, action_id: str, fingerprint: str, stack_id: str,
        duration_seconds: int,
    ) -> OwnedFoodClaimV1:
        """Before active action insert, hold an actual paid portion for Biology.

        Core invokes Biology.authorize_owned_food on these owner-certified
        records inside this SAME transaction and persists Biology's reservation.
        """
        _writer(c)
        if (not action_id or not fingerprint or len(fingerprint)>200 or
                type(duration_seconds) is not int or not 1<=duration_seconds<=86400
                or not stack_id):
            raise LivelihoodEconomicError("Unsigned/untimed food request.")
        stack, purchase = self._paid_food_source(c, world, actor, stack_id)
        # This is the signed Biology #210 model input, not an adjustable
        # Economy parameter. Core/Biology verify it again when creating the
        # physical reservation.
        duration = world.properties.get("paid_food_duration_seconds", 1800)
        if (type(duration) is not int or duration!=duration_seconds):
            raise LivelihoodEconomicError("Food duration is not owner-defined.")
        if self._unencumbered_food(c, world.world_id, stack_id, stack.quantity) < 1:
            raise LivelihoodEconomicError("Paid portion is already reserved.")
        if c.execute("""SELECT 1 FROM economy_b_eat_claims_v1
            WHERE world_id=? AND actor_id=? AND state='active'""",
            (world.world_id, actor.character_id)).fetchone():
            raise LivelihoodEconomicError("Resident already holds another food portion.")
        c.execute("""INSERT INTO economy_b_eat_claims_v1 VALUES(?,?,?,?,?,?,?,?,'active')""",
                  (world.world_id, action_id, actor.character_id, stack_id,
                   purchase.purchase_id, fingerprint, world.simulation_time.isoformat(),
                   (world.simulation_time+timedelta(seconds=duration)).isoformat()))
        return OwnedFoodClaimV1(stack,purchase,duration)

    @staticmethod
    def cancel_eat(c: sqlite3.Connection, world: WorldState, *,
                   action_id: str, fingerprint: str) -> None:
        _writer(c)
        row = c.execute("""SELECT * FROM economy_b_eat_claims_v1
            WHERE world_id=? AND action_id=?""", (world.world_id,action_id)).fetchone()
        if (row is None or row["state"]!="active" or row["fingerprint"]!=fingerprint):
            raise LivelihoodEconomicError("No matching active food hold to cancel.")
        c.execute("""UPDATE economy_b_eat_claims_v1 SET state='cancelled'
            WHERE action_id=? AND world_id=? AND state='active'""",
            (action_id,world.world_id))

    def debit_eaten_food(
        self, c: sqlite3.Connection, world: WorldState, actor: CharacterState,
        *, action_id: str, stack_id: str,
    ) -> EatenStockDebitV1:
        """Consume an actually held paid portion. Biology owns its body effect.

        Biology #210's TrustedOwnedFoodDebitV1.model_validate(result.__dict__)
        accepts the precise fields below. Core must use its *persisted* Biology
        reservation, never a provider-constructed physical record.
        """
        action = _action(c, world, actor.character_id, action_id, "eat")
        _signed_person(c, world, actor)
        previous = c.execute("""SELECT * FROM economy_b_eat_debits_v1
            WHERE world_id=? AND action_id=?""",
            (world.world_id, action_id)).fetchone()
        if previous is not None:
            if previous["actor_id"] != actor.character_id or previous["stack_id"] != stack_id:
                raise LivelihoodEconomicError("Eaten receipt replay changed ownership.")
            old = json.loads(previous["receipt_json"])
            old["completed_at"] = datetime.fromisoformat(old["completed_at"])
            return EatenStockDebitV1(**old)
        claim = c.execute("""SELECT * FROM economy_b_eat_claims_v1
            WHERE action_id=? AND world_id=?""", (action_id,world.world_id)).fetchone()
        if (claim is None or claim["actor_id"]!=actor.character_id
                or claim["stack_id"]!=stack_id or claim["state"]!="active"
                or claim["fingerprint"]!=action["fingerprint"]
                or claim["started_at"]!=action["started_at"]
                or claim["ends_at"]!=action["ends_at"]):
            raise LivelihoodEconomicError("No matching signed eat reservation.")
        stack, purchase = self._paid_food_source(c, world, actor, stack_id)
        if claim["purchase_id"]!=purchase.purchase_id:
            raise LivelihoodEconomicError("Food purchase changed during active eat.")
        # Exclude the actor's own hold but honor all other source claims.
        if self._unencumbered_food(c, world.world_id, stack_id, stack.quantity) < 0:
            raise LivelihoodEconomicError("Other material promises exceed actual food.")
        before = stack.quantity
        after = before - 1
        # Removing the current hold *inside this transaction* permits only
        # this authorized stock movement. Rollback restores both together.
        updated = c.execute("""UPDATE economy_b_eat_claims_v1
            SET state='consumed' WHERE action_id=? AND state='active'""",(action_id,))
        if updated.rowcount!=1:
            raise LivelihoodEconomicError("Food debit already consumed by another writer.")
        if after == 0:
            c.execute("DELETE FROM resource_stacks WHERE stack_id=? AND world_id=?",
                      (stack_id, world.world_id))
        else:
            new = stack.model_copy(update={
                "quantity": after, "updated_at": world.simulation_time})
            c.execute("""UPDATE resource_stacks SET quantity=?,stack_json=?
                WHERE stack_id=? AND world_id=?""",
                (after, new.model_dump_json(), stack_id, world.world_id))
        result = EatenStockDebitV1(
            world_id=world.world_id, action_id=action_id,
            actor_id=actor.character_id,location_id=actor.body.location_id,
            stack_id=stack_id,purchase_id=purchase.purchase_id,
            purchase_transaction_id=purchase.transaction_id,
            debit_receipt_id="economy:b-eaten:" + action_id,
            resource_type=stack.resource_type,unit=stack.unit,
            consumed_units=1,quantity_before_units=before,quantity_after_units=after,
            completed_at=world.simulation_time)
        c.execute("INSERT INTO economy_b_eat_debits_v1 VALUES(?,?,?,?,?)",
                  (world.world_id, action_id, actor.character_id, stack_id,
                   _json({**result.__dict__, "completed_at":result.completed_at.isoformat()})))
        return result

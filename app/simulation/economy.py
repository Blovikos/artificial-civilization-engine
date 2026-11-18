"""Transactional economic services for the ACE prototype.

This v0 deliberately keeps economic operations behind an explicit service API.
It uses SQLite BEGIN IMMEDIATE to serialize balance and ownership changes.
"""
import sqlite3
from dataclasses import dataclass

from app.domain.economy import (
    EconomicAccount,
    EconomicAccountType,
    EconomicLedgerEntry,
    EconomicTransaction,
    MarketOffer,
    MarketOfferStatus,
)
from app.domain.models import EventType, WorldEvent, WorldState, new_id
from app.persistence.sqlite_store import SQLiteStore
from app.domain.inventory import ResourceOffer, ResourceStack


class EconomicError(ValueError):
    """An economic operation violates current account, offer, or world state."""


@dataclass(frozen=True)
class MarketPurchaseResult:
    transaction: EconomicTransaction
    world: WorldState
    idempotent_replay: bool = False


class EconomicEngine:
    """Wallet, balanced-ledger, and local whole-object market operations."""

    def __init__(self, store: SQLiteStore):
        self.store = store
        self._initialize_schema()

    def _initialize_schema(self) -> None:
        with self.store._connect() as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS economic_accounts (
                    account_id TEXT PRIMARY KEY,
                    world_id TEXT NOT NULL,
                    account_type TEXT NOT NULL,
                    owner_id TEXT NOT NULL,
                    currency TEXT NOT NULL,
                    balance_minor INTEGER NOT NULL,
                    allow_overdraft INTEGER NOT NULL,
                    account_json TEXT NOT NULL,
                    UNIQUE(world_id, account_type, owner_id, currency)
                )
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS economic_transactions (
                    transaction_id TEXT PRIMARY KEY,
                    world_id TEXT NOT NULL,
                    idempotency_key TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    transaction_json TEXT NOT NULL,
                    UNIQUE(world_id, idempotency_key)
                )
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS economic_ledger_entries (
                    entry_id TEXT PRIMARY KEY,
                    transaction_id TEXT NOT NULL,
                    world_id TEXT NOT NULL,
                    account_id TEXT NOT NULL,
                    amount_minor INTEGER NOT NULL,
                    currency TEXT NOT NULL,
                    entry_json TEXT NOT NULL
                )
            """)
            connection.execute("""
                CREATE INDEX IF NOT EXISTS idx_economic_ledger_account
                ON economic_ledger_entries(account_id, entry_id)
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS market_offers (
                    offer_id TEXT PRIMARY KEY,
                    world_id TEXT NOT NULL,
                    object_id TEXT NOT NULL,
                    location_id TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    offer_json TEXT NOT NULL
                )
            """)
            market_columns = {
                row["name"] for row in connection.execute("PRAGMA table_info(market_offers)")
            }
            if "object_id" not in market_columns:
                connection.execute("ALTER TABLE market_offers ADD COLUMN object_id TEXT")
            connection.execute("""
                CREATE INDEX IF NOT EXISTS idx_market_offers_local_status
                ON market_offers(world_id, location_id, status, created_at)
            """)
            connection.execute("""
                CREATE UNIQUE INDEX IF NOT EXISTS idx_market_offer_one_active_per_object
                ON market_offers(world_id, object_id)
                WHERE status = 'active'
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS resource_stacks (
                    stack_id TEXT PRIMARY KEY,
                    world_id TEXT NOT NULL,
                    location_id TEXT NOT NULL,
                    owner_character_id TEXT,
                    is_carried INTEGER NOT NULL DEFAULT 1,
                    resource_type TEXT NOT NULL,
                    quantity INTEGER NOT NULL CHECK(quantity > 0),
                    stack_json TEXT NOT NULL
                )
            """)
            resource_columns = {
                row["name"] for row in connection.execute("PRAGMA table_info(resource_stacks)")
            }
            if "is_carried" not in resource_columns:
                connection.execute("ALTER TABLE resource_stacks ADD COLUMN is_carried INTEGER NOT NULL DEFAULT 1")
            connection.execute("""
                CREATE INDEX IF NOT EXISTS idx_resource_inventory_owner_location
                ON resource_stacks(world_id, owner_character_id, location_id, resource_type)
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS resource_offers (
                    offer_id TEXT PRIMARY KEY,
                    world_id TEXT NOT NULL,
                    location_id TEXT NOT NULL,
                    stack_id TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    offer_json TEXT NOT NULL
                )
            """)
            connection.execute("""
                CREATE INDEX IF NOT EXISTS idx_resource_offers_local_status
                ON resource_offers(world_id, location_id, status, created_at)
            """)
            from app.simulation.economic_reservations import (
                install_cash_claim_guards, install_stock_claim_guards,
            )
            install_cash_claim_guards(connection)
            install_stock_claim_guards(connection, "personal")


    @staticmethod
    def _reserved_by_production(connection, stack_id: str) -> int:
        table = connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'production_reservations'"
        ).fetchone()
        if table is None:
            return 0
        row = connection.execute(
            "SELECT COALESCE(SUM(quantity), 0) AS total FROM production_reservations WHERE stack_id = ?",
            (stack_id,),
        ).fetchone()
        return int(row["total"])


    def create_wallet(
        self, world_id: str, character_id: str, currency: str
    ) -> EconomicAccount:
        account = EconomicAccount(
            world_id=world_id,
            account_type=EconomicAccountType.CHARACTER,
            owner_id=character_id,
            currency=currency,
            balance_minor=0,
        )
        with self.store._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            character_row = connection.execute(
                "SELECT 1 FROM character_snapshots WHERE character_id = ? AND world_id = ?",
                (character_id, world_id),
            ).fetchone()
            if character_row is None:
                raise EconomicError("A character must be persisted before creating their wallet.")
            connection.execute(
                """INSERT INTO economic_accounts(
                    account_id, world_id, account_type, owner_id, currency,
                    balance_minor, allow_overdraft, account_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (account.account_id, account.world_id, account.account_type.value,
                 account.owner_id, account.currency, 0, 0, account.model_dump_json()),
            )
            self.store._insert_event(connection, WorldEvent(
                world_id=world_id, event_type=EventType.ECONOMIC_ACCOUNT_CREATED,
                occurred_at=account.created_at, actor_character_id=character_id,
                payload={"account_id": account.account_id, "currency": currency, "account_type": "character"},
            ))
        return account

    def create_system_account(
        self, world_id: str, system_id: str, currency: str
    ) -> EconomicAccount:
        account = EconomicAccount(
            world_id=world_id,
            account_type=EconomicAccountType.SYSTEM,
            owner_id=system_id,
            currency=currency,
            balance_minor=0,
            allow_overdraft=True,
        )
        with self.store._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            world_row = connection.execute(
                "SELECT 1 FROM world_snapshots WHERE world_id = ?", (world_id,)
            ).fetchone()
            if world_row is None:
                raise EconomicError("World must be persisted before creating a system account.")
            connection.execute(
                """INSERT INTO economic_accounts(
                    account_id, world_id, account_type, owner_id, currency,
                    balance_minor, allow_overdraft, account_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (account.account_id, account.world_id, account.account_type.value,
                 account.owner_id, account.currency, 0, 1, account.model_dump_json()),
            )
            self.store._insert_event(connection, WorldEvent(
                world_id=world_id, event_type=EventType.ECONOMIC_ACCOUNT_CREATED,
                occurred_at=account.created_at,
                payload={"account_id": account.account_id, "currency": currency, "account_type": "system"},
            ))
        return account

    def get_account(self, account_id: str) -> EconomicAccount | None:
        with self.store._connect() as connection:
            row = connection.execute(
                "SELECT account_json FROM economic_accounts WHERE account_id = ?",
                (account_id,),
            ).fetchone()
        return None if row is None else EconomicAccount.model_validate_json(row["account_json"])

    def get_character_wallet(
        self, world_id: str, character_id: str, currency: str
    ) -> EconomicAccount | None:
        with self.store._connect() as connection:
            row = connection.execute(
                """SELECT account_json FROM economic_accounts
                   WHERE world_id = ? AND account_type = 'character'
                   AND owner_id = ? AND currency = ?""",
                (world_id, character_id, currency),
            ).fetchone()
        return None if row is None else EconomicAccount.model_validate_json(row["account_json"])

    def list_ledger(self, account_id: str) -> list[EconomicLedgerEntry]:
        with self.store._connect() as connection:
            rows = connection.execute(
                "SELECT entry_json FROM economic_ledger_entries WHERE account_id = ? ORDER BY rowid",
                (account_id,),
            ).fetchall()
        return [EconomicLedgerEntry.model_validate_json(row["entry_json"]) for row in rows]

    def _transfer(
        self, world_id: str, debit_account_id: str, credit_account_id: str,
        amount_minor: int, idempotency_key: str, kind: str,
        occurred_at, event_location_id: str | None = None,
    ) -> EconomicTransaction:
        if isinstance(amount_minor, bool) or not isinstance(amount_minor, int) or amount_minor <= 0:
            raise EconomicError("Transfer amount must be a positive integer in minor currency units.")
        if not idempotency_key or len(idempotency_key) > 200:
            raise EconomicError("A non-empty idempotency key of at most 200 characters is required.")
        with self.store._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            existing = connection.execute(
                "SELECT transaction_json FROM economic_transactions WHERE world_id = ? AND idempotency_key = ?",
                (world_id, idempotency_key),
            ).fetchone()
            if existing is not None:
                transaction = EconomicTransaction.model_validate_json(existing["transaction_json"])
                if (
                    transaction.kind != kind
                    or transaction.debit_account_id != debit_account_id
                    or transaction.credit_account_id != credit_account_id
                    or transaction.amount_minor != amount_minor
                ):
                    raise EconomicError("Idempotency key was already used for a different transfer.")
                return transaction
            rows = connection.execute(
                "SELECT account_id, account_json FROM economic_accounts WHERE account_id IN (?, ?)",
                (debit_account_id, credit_account_id),
            ).fetchall()
            accounts = {
                row["account_id"]: EconomicAccount.model_validate_json(row["account_json"])
                for row in rows
            }
            if len(accounts) != 2:
                raise EconomicError("Both economic accounts must exist.")
            debit, credit = accounts[debit_account_id], accounts[credit_account_id]
            if debit.world_id != world_id or credit.world_id != world_id:
                raise EconomicError("Both accounts must belong to this world.")
            if debit.currency != credit.currency:
                raise EconomicError("Transfers cannot mix currencies.")
            if not debit.allow_overdraft:
                from app.simulation.economic_reservations import available_cash_in_transaction
                if available_cash_in_transaction(connection,world_id,debit_account_id)<amount_minor:
                    raise EconomicError("Insufficient funds (reserved claims protected).")
            if debit.balance_minor < amount_minor and not debit.allow_overdraft:
                raise EconomicError("Insufficient funds.")
            transaction = EconomicTransaction(
                idempotency_key=idempotency_key, world_id=world_id, kind=kind,
                currency=debit.currency, amount_minor=amount_minor,
                debit_account_id=debit.account_id, credit_account_id=credit.account_id,
                created_at=occurred_at,
            )
            debit.balance_minor -= amount_minor
            credit.balance_minor += amount_minor
            for account in (debit, credit):
                connection.execute(
                    "UPDATE economic_accounts SET balance_minor = ?, account_json = ? WHERE account_id = ?",
                    (account.balance_minor, account.model_dump_json(), account.account_id),
                )
            entries = (
                EconomicLedgerEntry(
                    transaction_id=transaction.transaction_id, world_id=world_id,
                    account_id=debit.account_id, amount_minor=-amount_minor,
                    currency=debit.currency, occurred_at=occurred_at,
                ),
                EconomicLedgerEntry(
                    transaction_id=transaction.transaction_id, world_id=world_id,
                    account_id=credit.account_id, amount_minor=amount_minor,
                    currency=credit.currency, occurred_at=occurred_at,
                ),
            )
            if sum(entry.amount_minor for entry in entries) != 0:
                raise EconomicError("Ledger transaction is not balanced.")
            connection.execute(
                "INSERT INTO economic_transactions VALUES (?, ?, ?, ?, ?)",
                (transaction.transaction_id, world_id, idempotency_key,
                 transaction.created_at.isoformat(), transaction.model_dump_json()),
            )
            for entry in entries:
                connection.execute(
                    """INSERT INTO economic_ledger_entries(
                        entry_id, transaction_id, world_id, account_id, amount_minor, currency, entry_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)""",
                    (entry.entry_id, entry.transaction_id, entry.world_id, entry.account_id,
                     entry.amount_minor, entry.currency, entry.model_dump_json()),
                )
            event = WorldEvent(
                world_id=world_id, event_type=EventType.ECONOMIC_TRANSACTION_COMPLETED,
                occurred_at=occurred_at, location_id=event_location_id,
                payload={
                    "transaction_id": transaction.transaction_id, "kind": kind,
                    "currency": transaction.currency, "amount_minor": amount_minor,
                    "debit_account_id": debit.account_id, "credit_account_id": credit.account_id,
                },
            )
            self.store._insert_event(connection, event)
            return transaction

    def fund_wallet(
        self, system_account_id: str, wallet_account_id: str,
        amount_minor: int, idempotency_key: str, occurred_at,
    ) -> EconomicTransaction:
        wallet = self.get_account(wallet_account_id)
        source = self.get_account(system_account_id)
        if wallet is None or wallet.account_type != EconomicAccountType.CHARACTER:
            raise EconomicError("Funding target must be an existing character wallet.")
        if source is None or source.account_type != EconomicAccountType.SYSTEM:
            raise EconomicError("Funding source must be an explicit system account.")
        return self._transfer(
            wallet.world_id, system_account_id, wallet_account_id, amount_minor,
            idempotency_key, "system_funding", occurred_at,
        )

    def create_offer(
        self, world: WorldState, seller_character_id: str, seller_account_id: str,
        object_id: str, price_minor: int, currency: str,
    ) -> MarketOffer:
        item = world.objects.get(object_id)
        if item is None or item.owner_character_id != seller_character_id:
            raise EconomicError("Seller must own the offered object.")
        account = self.get_account(seller_account_id)
        if (
            account is None or account.world_id != world.world_id
            or account.owner_id != seller_character_id
            or account.account_type != EconomicAccountType.CHARACTER
            or account.currency != currency
        ):
            raise EconomicError("Seller wallet does not match seller, world, and currency.")
        offer = MarketOffer(
            world_id=world.world_id, seller_character_id=seller_character_id,
            seller_account_id=seller_account_id, object_id=object_id,
            location_id=item.location_id, currency=currency, price_minor=price_minor,
        )
        with self.store._connect() as connection:
            seller_row = connection.execute(
                "SELECT state_json FROM character_snapshots WHERE character_id = ? AND world_id = ?",
                (seller_character_id, world.world_id),
            ).fetchone()
        if seller_row is None:
            raise EconomicError("Seller character must be persisted before creating an offer.")
        from app.domain.models import CharacterState
        seller_character = CharacterState.model_validate_json(seller_row["state_json"])
        if seller_character.body.location_id != item.location_id:
            raise EconomicError("Seller must be at the offered object's location to list it.")
        event = WorldEvent(
            world_id=world.world_id, event_type=EventType.MARKET_OFFER_CREATED,
            occurred_at=world.simulation_time, actor_character_id=seller_character_id,
            location_id=item.location_id,
            payload={
                "offer_id": offer.offer_id, "object_id": object_id,
                "price_minor": price_minor, "currency": currency,
            },
        )
        with self.store._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            snapshot = connection.execute(
                "SELECT state_json FROM world_snapshots WHERE world_id = ?",
                (world.world_id,),
            ).fetchone()
            if snapshot is None:
                self.store._upsert_world(connection, world)
            else:
                persisted = WorldState.model_validate_json(snapshot["state_json"])
                persisted_item = persisted.objects.get(object_id)
                if (
                    persisted_item is None
                    or persisted_item.owner_character_id != seller_character_id
                    or persisted_item.location_id != item.location_id
                ):
                    raise EconomicError("Persisted object ownership or location has changed.")
            connection.execute(
                """INSERT INTO market_offers(
                    offer_id, world_id, object_id, location_id, status, created_at, offer_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (offer.offer_id, offer.world_id, offer.object_id, offer.location_id,
                 offer.status.value, offer.created_at.isoformat(), offer.model_dump_json()),
            )
            self.store._insert_event(connection, event)
        return offer

    def list_local_offers(
        self, world_id: str, location_id: str
    ) -> list[MarketOffer]:
        with self.store._connect() as connection:
            rows = connection.execute(
                """SELECT offer_json FROM market_offers
                   WHERE world_id = ? AND location_id = ? AND status = 'active'
                   ORDER BY created_at, offer_id""",
                (world_id, location_id),
            ).fetchall()
        return [MarketOffer.model_validate_json(row["offer_json"]) for row in rows]

    def buy_offer(
        self, world_id: str, buyer_character_id: str, buyer_account_id: str,
        offer_id: str, idempotency_key: str,
    ) -> MarketPurchaseResult:
        with self.store._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            existing = connection.execute(
                "SELECT transaction_json FROM economic_transactions WHERE world_id = ? AND idempotency_key = ?",
                (world_id, idempotency_key),
            ).fetchone()
            if existing is not None:
                transaction = EconomicTransaction.model_validate_json(existing["transaction_json"])
                row = connection.execute(
                    "SELECT state_json FROM world_snapshots WHERE world_id = ?", (world_id,)
                ).fetchone()
                if row is None:
                    raise EconomicError("World snapshot is missing for a committed purchase.")
                if (
                    transaction.kind != "market_purchase"
                    or transaction.debit_account_id != buyer_account_id
                    or transaction.reference_id != offer_id
                ):
                    raise EconomicError("Idempotency key was already used for a different operation.")
                return MarketPurchaseResult(
                    transaction, WorldState.model_validate_json(row["state_json"]), True
                )

            offer_row = connection.execute(
                "SELECT offer_json FROM market_offers WHERE offer_id = ? AND world_id = ?",
                (offer_id, world_id),
            ).fetchone()
            if offer_row is None:
                raise EconomicError("Market offer does not exist in this world.")
            offer = MarketOffer.model_validate_json(offer_row["offer_json"])
            if offer.status != MarketOfferStatus.ACTIVE:
                raise EconomicError("Market offer is no longer active.")
            if offer.seller_character_id == buyer_character_id:
                raise EconomicError("A character cannot buy their own offer.")
            account_rows = connection.execute(
                "SELECT account_id, account_json FROM economic_accounts WHERE account_id IN (?, ?)",
                (buyer_account_id, offer.seller_account_id),
            ).fetchall()
            accounts = {
                row["account_id"]: EconomicAccount.model_validate_json(row["account_json"])
                for row in account_rows
            }
            if len(accounts) != 2:
                raise EconomicError("Buyer or seller wallet does not exist.")
            buyer, seller = accounts[buyer_account_id], accounts[offer.seller_account_id]
            if (
                buyer.world_id != world_id or buyer.owner_id != buyer_character_id
                or buyer.account_type != EconomicAccountType.CHARACTER
            ):
                raise EconomicError("Buyer wallet does not belong to this character in this world.")
            if (
                seller.world_id != world_id or seller.owner_id != offer.seller_character_id
                or seller.account_type != EconomicAccountType.CHARACTER
            ):
                raise EconomicError("Seller wallet does not match the offer owner.")
            if buyer.currency != offer.currency or seller.currency != offer.currency:
                raise EconomicError("Buyer, seller, and offer currencies must match.")
            from app.simulation.economic_reservations import available_cash_in_transaction
            if available_cash_in_transaction(connection,world_id,buyer.account_id)<offer.price_minor:
                raise EconomicError("Insufficient funds (reserved claims protected).")
            world_row = connection.execute(
                "SELECT state_json FROM world_snapshots WHERE world_id = ?", (world_id,)
            ).fetchone()
            if world_row is None:
                raise EconomicError("World must be persisted before a purchase.")
            world = WorldState.model_validate_json(world_row["state_json"])
            item = world.objects.get(offer.object_id)
            if (
                item is None or item.owner_character_id != offer.seller_character_id
                or item.location_id != offer.location_id
            ):
                raise EconomicError("Offered object ownership or location has changed.")
            buyer_character_row = connection.execute(
                "SELECT state_json FROM character_snapshots WHERE character_id = ? AND world_id = ?",
                (buyer_character_id, world_id),
            ).fetchone()
            if buyer_character_row is None:
                raise EconomicError("Buyer character must be persisted before purchasing.")
            from app.domain.models import CharacterState
            buyer_character = CharacterState.model_validate_json(buyer_character_row["state_json"])
            if buyer_character.body.location_id != offer.location_id:
                raise EconomicError("Buyer must be physically present at the offer location.")
            transaction = EconomicTransaction(
                idempotency_key=idempotency_key, world_id=world_id,
                kind="market_purchase", currency=offer.currency,
                amount_minor=offer.price_minor, debit_account_id=buyer.account_id,
                credit_account_id=seller.account_id, reference_id=offer.offer_id,
                created_at=world.simulation_time,
            )
            buyer.balance_minor -= offer.price_minor
            seller.balance_minor += offer.price_minor
            for account in (buyer, seller):
                connection.execute(
                    "UPDATE economic_accounts SET balance_minor = ?, account_json = ? WHERE account_id = ?",
                    (account.balance_minor, account.model_dump_json(), account.account_id),
                )
            entries = (
                EconomicLedgerEntry(
                    transaction_id=transaction.transaction_id, world_id=world_id,
                    account_id=buyer.account_id, amount_minor=-offer.price_minor,
                    currency=offer.currency, occurred_at=world.simulation_time,
                ),
                EconomicLedgerEntry(
                    transaction_id=transaction.transaction_id, world_id=world_id,
                    account_id=seller.account_id, amount_minor=offer.price_minor,
                    currency=offer.currency, occurred_at=world.simulation_time,
                ),
            )
            if sum(entry.amount_minor for entry in entries) != 0:
                raise EconomicError("Ledger transaction is not balanced.")
            item.owner_character_id = buyer_character_id
            self.store._upsert_world(connection, world)
            offer = MarketOffer.model_validate({
                **offer.model_dump(mode="python"),
                "status": MarketOfferStatus.SOLD,
                "resolved_at": world.simulation_time,
                "buyer_character_id": buyer_character_id,
                "transaction_id": transaction.transaction_id,
            })
            connection.execute(
                "UPDATE market_offers SET status = ?, offer_json = ? WHERE offer_id = ? AND status = 'active'",
                (offer.status.value, offer.model_dump_json(), offer.offer_id),
            )
            connection.execute(
                "INSERT INTO economic_transactions VALUES (?, ?, ?, ?, ?)",
                (transaction.transaction_id, world_id, idempotency_key,
                 transaction.created_at.isoformat(), transaction.model_dump_json()),
            )
            for entry in entries:
                connection.execute(
                    """INSERT INTO economic_ledger_entries(
                        entry_id, transaction_id, world_id, account_id, amount_minor, currency, entry_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)""",
                    (entry.entry_id, entry.transaction_id, entry.world_id, entry.account_id,
                     entry.amount_minor, entry.currency, entry.model_dump_json()),
                )
            event = WorldEvent(
                world_id=world_id, event_type=EventType.ECONOMIC_TRANSACTION_COMPLETED,
                occurred_at=world.simulation_time, actor_character_id=buyer_character_id,
                location_id=offer.location_id, correlation_id=transaction.transaction_id,
                payload={
                    "transaction_id": transaction.transaction_id, "offer_id": offer.offer_id,
                    "object_id": offer.object_id, "seller_character_id": offer.seller_character_id,
                    "buyer_character_id": buyer_character_id, "amount_minor": offer.price_minor,
                    "currency": offer.currency,
                },
            )
            self.store._insert_event(connection, event)
            return MarketPurchaseResult(transaction, world, False)


    def issue_resource(
        self, world_id: str, location_id: str, resource_type: str, name: str,
        quantity: int, unit: str, source_reason: str,
        owner_character_id: str | None = None, description: str = "",
        properties: dict | None = None,
    ) -> ResourceStack:
        """Explicitly seed a resource stack as part of scenario setup."""
        if not source_reason.strip():
            raise EconomicError("Resource issuance requires an explicit source reason.")
        stack = ResourceStack(
            world_id=world_id, location_id=location_id, resource_type=resource_type,
            name=name, quantity=quantity, unit=unit,
            owner_character_id=owner_character_id, description=description,
            properties=properties or {},
            is_carried=owner_character_id is not None,
        )
        with self.store._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            world_row = connection.execute(
                "SELECT state_json FROM world_snapshots WHERE world_id = ?", (world_id,)
            ).fetchone()
            if world_row is None:
                raise EconomicError("World must be persisted before issuing resources.")
            world = WorldState.model_validate_json(world_row["state_json"])
            if location_id not in world.locations:
                raise EconomicError("Resource location does not exist in this world.")
            if owner_character_id is not None:
                character_row = connection.execute(
                    "SELECT state_json FROM character_snapshots WHERE character_id = ? AND world_id = ?",
                    (owner_character_id, world_id),
                ).fetchone()
                if character_row is None:
                    raise EconomicError("Resource owner must be a persisted inhabitant.")
                from app.domain.models import CharacterState
                owner = CharacterState.model_validate_json(character_row["state_json"])
                if owner.body.location_id != location_id:
                    raise EconomicError("Resource owner must be at the resource location.")
            connection.execute(
                """INSERT INTO resource_stacks(
                    stack_id, world_id, location_id, owner_character_id,
                    resource_type, quantity, stack_json, is_carried
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (stack.stack_id, world_id, location_id, owner_character_id,
                 resource_type, quantity, stack.model_dump_json(), int(stack.is_carried)),
            )
            self.store._insert_event(connection, WorldEvent(
                world_id=world_id, event_type=EventType.RESOURCE_STACK_CREATED,
                occurred_at=world.simulation_time, actor_character_id=owner_character_id,
                location_id=location_id,
                payload={
                    "stack_id": stack.stack_id, "resource_type": resource_type,
                    "name": name, "quantity": quantity, "unit": unit,
                    "source_reason": source_reason,
                },
            ))
        return stack

    def get_resource_stack(self, stack_id: str) -> ResourceStack | None:
        with self.store._connect() as connection:
            row = connection.execute(
                "SELECT stack_json FROM resource_stacks WHERE stack_id = ?", (stack_id,)
            ).fetchone()
        return None if row is None else ResourceStack.model_validate_json(row["stack_json"])

    def list_inventory(
        self, world_id: str, character_id: str, location_id: str | None = None
    ) -> list[ResourceStack]:
        query = """SELECT stack_json FROM resource_stacks
                   WHERE world_id = ? AND owner_character_id = ?"""
        params: list = [world_id, character_id]
        if location_id is not None:
            query += " AND location_id = ?"
            params.append(location_id)
        query += " ORDER BY resource_type, stack_id"
        with self.store._connect() as connection:
            rows = connection.execute(query, params).fetchall()
        return [ResourceStack.model_validate_json(row["stack_json"]) for row in rows]

    def list_local_resources(self, world_id: str, location_id: str) -> list[ResourceStack]:
        with self.store._connect() as connection:
            rows = connection.execute(
                """SELECT stack_json FROM resource_stacks
                   WHERE world_id = ? AND location_id = ?
                   ORDER BY resource_type, stack_id""",
                (world_id, location_id),
            ).fetchall()
        return [ResourceStack.model_validate_json(row["stack_json"]) for row in rows]

    def claim_resource(
        self, world_id: str, character_id: str, stack_id: str
    ) -> ResourceStack:
        """Pick up an unowned resource stack at the character's current location."""
        with self.store._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT stack_json FROM resource_stacks WHERE stack_id = ? AND world_id = ?",
                (stack_id, world_id),
            ).fetchone()
            if row is None:
                raise EconomicError("Resource stack does not exist in this world.")
            stack = ResourceStack.model_validate_json(row["stack_json"])
            if stack.owner_character_id is not None:
                raise EconomicError("Resource stack already has an owner.")
            character_row = connection.execute(
                "SELECT state_json FROM character_snapshots WHERE character_id = ? AND world_id = ?",
                (character_id, world_id),
            ).fetchone()
            if character_row is None:
                raise EconomicError("Character must be persisted in this world.")
            from app.domain.models import CharacterState
            character = CharacterState.model_validate_json(character_row["state_json"])
            if character.body.location_id != stack.location_id:
                raise EconomicError("Character must be at the resource location to claim it.")
            world_row = connection.execute(
                "SELECT state_json FROM world_snapshots WHERE world_id = ?", (world_id,)
            ).fetchone()
            if world_row is None:
                raise EconomicError("World snapshot is missing.")
            now = WorldState.model_validate_json(world_row["state_json"]).simulation_time
            claimed = ResourceStack.model_validate({
                **stack.model_dump(mode="python"),
                "owner_character_id": character_id, "is_carried": True,
                "updated_at": now,
            })
            connection.execute(
                """UPDATE resource_stacks
                   SET owner_character_id = ?, is_carried = 1, stack_json = ?
                   WHERE stack_id = ? AND owner_character_id IS NULL""",
                (character_id, claimed.model_dump_json(), stack_id),
            )
            self.store._insert_event(connection, WorldEvent(
                world_id=world_id, event_type=EventType.RESOURCE_STACK_CLAIMED,
                occurred_at=now, actor_character_id=character_id,
                location_id=stack.location_id,
                payload={"stack_id": stack_id, "quantity": stack.quantity, "unit": stack.unit},
            ))
            return claimed

    def transfer_resource(
        self, world_id: str, giver_character_id: str, receiver_character_id: str,
        stack_id: str, quantity: int,
    ) -> ResourceStack:
        """Transfer a whole or partial stack between co-located inhabitants."""
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise EconomicError("Transfer quantity must be a positive integer.")
        if giver_character_id == receiver_character_id:
            raise EconomicError("A character cannot transfer resources to themselves.")
        with self.store._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT stack_json FROM resource_stacks WHERE stack_id = ? AND world_id = ?",
                (stack_id, world_id),
            ).fetchone()
            if row is None:
                raise EconomicError("Resource stack does not exist in this world.")
            stack = ResourceStack.model_validate_json(row["stack_json"])
            if stack.owner_character_id != giver_character_id:
                raise EconomicError("Giver does not own this resource stack.")
            if quantity > stack.quantity:
                raise EconomicError("Transfer quantity exceeds available stack quantity.")
            participants = connection.execute(
                """SELECT character_id, state_json FROM character_snapshots
                   WHERE world_id = ? AND character_id IN (?, ?)""",
                (world_id, giver_character_id, receiver_character_id),
            ).fetchall()
            if len(participants) != 2:
                raise EconomicError("Both participants must exist in this world.")
            from app.domain.models import CharacterState
            locations = {
                row["character_id"]: CharacterState.model_validate_json(row["state_json"]).body.location_id
                for row in participants
            }
            if locations[giver_character_id] != stack.location_id or locations[receiver_character_id] != stack.location_id:
                raise EconomicError("Both participants must be at the resource location.")
            reserved_rows = connection.execute(
                "SELECT offer_json FROM resource_offers WHERE stack_id = ? AND status = 'active'",
                (stack_id,),
            ).fetchall()
            reserved = sum(
                ResourceOffer.model_validate_json(item["offer_json"]).quantity
                for item in reserved_rows
            ) + self._reserved_by_production(connection, stack_id)
            held=connection.execute("""SELECT COALESCE(SUM(quantity),0) AS n
                FROM economic_action_materials_v1 WHERE world_id=? AND
                    kind='personal' AND stack_id=? AND state='active'""",
                (world_id,stack_id)).fetchone()["n"]
            if stack.quantity - quantity < reserved + held:
                raise EconomicError("Some of this stack quantity is reserved by active claims or offers.")
            now = WorldState.model_validate_json(
                connection.execute(
                    "SELECT state_json FROM world_snapshots WHERE world_id = ?", (world_id,)
                ).fetchone()["state_json"]
            ).simulation_time
            if quantity == stack.quantity:
                transferred = ResourceStack.model_validate({
                    **stack.model_dump(mode="python"),
                    "owner_character_id": receiver_character_id,
                    "is_carried": True, "updated_at": now,
                })
                connection.execute(
                    "UPDATE resource_stacks SET owner_character_id = ?, is_carried = 1, stack_json = ? WHERE stack_id = ?",
                    (receiver_character_id, transferred.model_dump_json(), stack_id),
                )
            else:
                remaining = ResourceStack.model_validate({
                    **stack.model_dump(mode="python"),
                    "quantity": stack.quantity - quantity,
                    "updated_at": now,
                })
                transferred = ResourceStack.model_validate({
                    **stack.model_dump(mode="python"),
                    "stack_id": new_id(), "quantity": quantity,
                    "owner_character_id": receiver_character_id,
                    "is_carried": True, "created_at": now, "updated_at": now,
                })
                connection.execute(
                    "UPDATE resource_stacks SET quantity = ?, stack_json = ? WHERE stack_id = ?",
                    (remaining.quantity, remaining.model_dump_json(), stack_id),
                )
                connection.execute(
                    """INSERT INTO resource_stacks(
                        stack_id, world_id, location_id, owner_character_id,
                        resource_type, quantity, stack_json, is_carried
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                    (transferred.stack_id, world_id, transferred.location_id,
                     receiver_character_id, transferred.resource_type,
                     transferred.quantity, transferred.model_dump_json(), 1),
                )
            self.store._insert_event(connection, WorldEvent(
                world_id=world_id, event_type=EventType.RESOURCE_STACK_TRANSFERRED,
                occurred_at=now, actor_character_id=giver_character_id,
                location_id=stack.location_id,
                payload={
                    "source_stack_id": stack_id, "result_stack_id": transferred.stack_id,
                    "receiver_character_id": receiver_character_id,
                    "quantity": quantity, "unit": stack.unit,
                },
            ))
            return transferred

    def create_resource_offer(
        self, world_id: str, seller_character_id: str, seller_account_id: str,
        stack_id: str, quantity: int, unit_price_minor: int, currency: str,
    ) -> ResourceOffer:
        if quantity <= 0 or unit_price_minor <= 0:
            raise EconomicError("Offer quantity and unit price must be positive.")
        with self.store._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT stack_json FROM resource_stacks WHERE stack_id = ? AND world_id = ?",
                (stack_id, world_id),
            ).fetchone()
            if row is None:
                raise EconomicError("Resource stack does not exist in this world.")
            stack = ResourceStack.model_validate_json(row["stack_json"])
            account = self.get_account(seller_account_id)
            if (
                stack.owner_character_id != seller_character_id
                or account is None or account.owner_id != seller_character_id
                or account.world_id != world_id or account.currency != currency
                or account.account_type != EconomicAccountType.CHARACTER
            ):
                raise EconomicError("Seller must own the stack and a matching wallet.")
            character_row = connection.execute(
                "SELECT state_json FROM character_snapshots WHERE character_id = ? AND world_id = ?",
                (seller_character_id, world_id),
            ).fetchone()
            if character_row is None:
                raise EconomicError("Seller must be persisted in this world.")
            from app.domain.models import CharacterState
            seller = CharacterState.model_validate_json(character_row["state_json"])
            if seller.body.location_id != stack.location_id:
                raise EconomicError("Seller must be at the resource location.")
            reserved_rows = connection.execute(
                "SELECT offer_json FROM resource_offers WHERE stack_id = ? AND status = 'active'",
                (stack_id,),
            ).fetchall()
            reserved = sum(
                ResourceOffer.model_validate_json(item["offer_json"]).quantity
                for item in reserved_rows
            ) + self._reserved_by_production(connection, stack_id)
            held=connection.execute("""SELECT COALESCE(SUM(quantity),0) AS n
                FROM economic_action_materials_v1 WHERE world_id=? AND
                    kind='personal' AND stack_id=? AND state='active'""",
                (world_id,stack_id)).fetchone()["n"]
            if quantity + reserved + held > stack.quantity:
                raise EconomicError("Offer quantity exceeds unreserved stack quantity.")
            # Listing stock places it at this location rather than carrying it away.
            stack.is_carried = False
            connection.execute(
                "UPDATE resource_stacks SET is_carried = 0, stack_json = ? WHERE stack_id = ?",
                (stack.model_dump_json(), stack.stack_id),
            )
            offer = ResourceOffer(
                world_id=world_id, seller_character_id=seller_character_id,
                seller_account_id=seller_account_id, stack_id=stack_id,
                location_id=stack.location_id, quantity=quantity,
                unit_price_minor=unit_price_minor, currency=currency,
            )
            connection.execute(
                """INSERT INTO resource_offers(
                    offer_id, world_id, location_id, stack_id, status, created_at, offer_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (offer.offer_id, world_id, offer.location_id, stack_id, offer.status,
                 offer.created_at.isoformat(), offer.model_dump_json()),
            )
            self.store._insert_event(connection, WorldEvent(
                world_id=world_id, event_type=EventType.RESOURCE_OFFER_CREATED,
                occurred_at=offer.created_at, actor_character_id=seller_character_id,
                location_id=offer.location_id,
                payload={
                    "offer_id": offer.offer_id, "stack_id": stack_id,
                    "quantity": quantity, "unit_price_minor": unit_price_minor,
                    "currency": currency,
                },
            ))
            return offer

    def list_resource_offers(self, world_id: str, location_id: str) -> list[ResourceOffer]:
        with self.store._connect() as connection:
            rows = connection.execute(
                """SELECT offer_json FROM resource_offers
                   WHERE world_id = ? AND location_id = ? AND status = 'active'
                   ORDER BY created_at, offer_id""",
                (world_id, location_id),
            ).fetchall()
        return [ResourceOffer.model_validate_json(row["offer_json"]) for row in rows]

    def buy_resource_offer(
        self, world_id: str, buyer_character_id: str, buyer_account_id: str,
        offer_id: str, idempotency_key: str,
    ) -> MarketPurchaseResult:
        with self.store._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            existing = connection.execute(
                "SELECT transaction_json FROM economic_transactions WHERE world_id = ? AND idempotency_key = ?",
                (world_id, idempotency_key),
            ).fetchone()
            if existing is not None:
                transaction = EconomicTransaction.model_validate_json(existing["transaction_json"])
                if (
                    transaction.kind != "resource_purchase"
                    or transaction.debit_account_id != buyer_account_id
                    or transaction.reference_id != offer_id
                ):
                    raise EconomicError("Idempotency key was already used for another operation.")
                world_row = connection.execute(
                    "SELECT state_json FROM world_snapshots WHERE world_id = ?", (world_id,)
                ).fetchone()
                if world_row is None:
                    raise EconomicError("World snapshot is missing for a committed purchase.")
                return MarketPurchaseResult(
                    transaction, WorldState.model_validate_json(world_row["state_json"]), True
                )
            offer_row = connection.execute(
                "SELECT offer_json FROM resource_offers WHERE offer_id = ? AND world_id = ?",
                (offer_id, world_id),
            ).fetchone()
            if offer_row is None:
                raise EconomicError("Resource offer does not exist.")
            offer = ResourceOffer.model_validate_json(offer_row["offer_json"])
            if offer.status != "active" or offer.seller_character_id == buyer_character_id:
                raise EconomicError("Resource offer is inactive or belongs to the buyer.")
            stack_row = connection.execute(
                "SELECT stack_json FROM resource_stacks WHERE stack_id = ? AND world_id = ?",
                (offer.stack_id, world_id),
            ).fetchone()
            if stack_row is None:
                raise EconomicError("Offered resource stack no longer exists.")
            stack = ResourceStack.model_validate_json(stack_row["stack_json"])
            if stack.owner_character_id != offer.seller_character_id or stack.quantity < offer.quantity:
                raise EconomicError("Seller no longer owns sufficient offered quantity.")
            buyer_row = connection.execute(
                "SELECT account_json FROM economic_accounts WHERE account_id = ?",
                (buyer_account_id,),
            ).fetchone()
            seller_row = connection.execute(
                "SELECT account_json FROM economic_accounts WHERE account_id = ?",
                (offer.seller_account_id,),
            ).fetchone()
            if buyer_row is None or seller_row is None:
                raise EconomicError("Buyer or seller wallet does not exist.")
            buyer = EconomicAccount.model_validate_json(buyer_row["account_json"])
            seller = EconomicAccount.model_validate_json(seller_row["account_json"])
            if (
                buyer.owner_id != buyer_character_id or buyer.world_id != world_id
                or buyer.account_type != EconomicAccountType.CHARACTER
                or seller.owner_id != offer.seller_character_id or seller.world_id != world_id
                or seller.account_type != EconomicAccountType.CHARACTER
                or buyer.currency != offer.currency or seller.currency != offer.currency
            ):
                raise EconomicError("Buyer or seller wallet does not match this transaction.")
            total = offer.quantity * offer.unit_price_minor
            if total > 9_223_372_036_854_775_807:
                raise EconomicError("Purchase total exceeds supported monetary range.")
            from app.simulation.economic_reservations import available_cash_in_transaction
            if available_cash_in_transaction(connection,world_id,buyer.account_id)<total:
                raise EconomicError("Insufficient funds (reserved claims protected).")
            participants = connection.execute(
                """SELECT character_id, state_json FROM character_snapshots
                   WHERE world_id = ? AND character_id IN (?, ?)""",
                (world_id, buyer_character_id, offer.seller_character_id),
            ).fetchall()
            if len(participants) != 2:
                raise EconomicError("Buyer and seller must exist in this world.")
            from app.domain.models import CharacterState
            locations = {
                row["character_id"]: CharacterState.model_validate_json(row["state_json"]).body.location_id
                for row in participants
            }
            if locations[buyer_character_id] != offer.location_id:
                raise EconomicError("Buyer must be physically present at the offer location.")
            world_row = connection.execute(
                "SELECT state_json FROM world_snapshots WHERE world_id = ?", (world_id,)
            ).fetchone()
            if world_row is None:
                raise EconomicError("World snapshot is missing.")
            world = WorldState.model_validate_json(world_row["state_json"])
            now = world.simulation_time
            transaction = EconomicTransaction(
                idempotency_key=idempotency_key, world_id=world_id,
                kind="resource_purchase", currency=offer.currency,
                amount_minor=total, debit_account_id=buyer.account_id,
                credit_account_id=seller.account_id, reference_id=offer.offer_id,
                created_at=now,
            )
            buyer.balance_minor -= total
            seller.balance_minor += total
            for account in (buyer, seller):
                connection.execute(
                    "UPDATE economic_accounts SET balance_minor = ?, account_json = ? WHERE account_id = ?",
                    (account.balance_minor, account.model_dump_json(), account.account_id),
                )
            entries = (
                EconomicLedgerEntry(
                    transaction_id=transaction.transaction_id, world_id=world_id,
                    account_id=buyer.account_id, amount_minor=-total,
                    currency=offer.currency, occurred_at=now,
                ),
                EconomicLedgerEntry(
                    transaction_id=transaction.transaction_id, world_id=world_id,
                    account_id=seller.account_id, amount_minor=total,
                    currency=offer.currency, occurred_at=now,
                ),
            )
            if sum(entry.amount_minor for entry in entries) != 0:
                raise EconomicError("Ledger transaction is not balanced.")
            if stack.quantity == offer.quantity:
                connection.execute("DELETE FROM resource_stacks WHERE stack_id = ?", (stack.stack_id,))
                buyer_stack = ResourceStack.model_validate({
                    **stack.model_dump(mode="python"),
                    "owner_character_id": buyer_character_id, "is_carried": True, "updated_at": now,
                })
            else:
                remaining = ResourceStack.model_validate({
                    **stack.model_dump(mode="python"),
                    "quantity": stack.quantity - offer.quantity, "updated_at": now,
                })
                buyer_stack = ResourceStack.model_validate({
                    **stack.model_dump(mode="python"),
                    "stack_id": new_id(), "quantity": offer.quantity,
                    "owner_character_id": buyer_character_id, "is_carried": True, "created_at": now, "updated_at": now,
                })
                connection.execute(
                    "UPDATE resource_stacks SET quantity = ?, stack_json = ? WHERE stack_id = ?",
                    (remaining.quantity, remaining.model_dump_json(), stack.stack_id),
                )
            connection.execute(
                """INSERT INTO resource_stacks(
                    stack_id, world_id, location_id, owner_character_id,
                    resource_type, quantity, stack_json, is_carried
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (buyer_stack.stack_id, world_id, buyer_stack.location_id,
                 buyer_character_id, buyer_stack.resource_type, buyer_stack.quantity,
                 buyer_stack.model_dump_json(), 1),
            )
            offer = ResourceOffer.model_validate({
                **offer.model_dump(mode="python"), "status": "sold",
                "buyer_character_id": buyer_character_id,
                "transaction_id": transaction.transaction_id, "resolved_at": now,
            })
            connection.execute(
                "UPDATE resource_offers SET status = ?, offer_json = ? WHERE offer_id = ? AND status = 'active'",
                (offer.status, offer.model_dump_json(), offer.offer_id),
            )
            connection.execute(
                "INSERT INTO economic_transactions VALUES (?, ?, ?, ?, ?)",
                (transaction.transaction_id, world_id, idempotency_key,
                 now.isoformat(), transaction.model_dump_json()),
            )
            for entry in entries:
                connection.execute(
                    """INSERT INTO economic_ledger_entries(
                        entry_id, transaction_id, world_id, account_id, amount_minor, currency, entry_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)""",
                    (entry.entry_id, entry.transaction_id, entry.world_id, entry.account_id,
                     entry.amount_minor, entry.currency, entry.model_dump_json()),
                )
            self.store._insert_event(connection, WorldEvent(
                world_id=world_id, event_type=EventType.RESOURCE_PURCHASE_COMPLETED,
                occurred_at=now, actor_character_id=buyer_character_id,
                location_id=offer.location_id, correlation_id=transaction.transaction_id,
                payload={
                    "offer_id": offer.offer_id, "transaction_id": transaction.transaction_id,
                    "stack_id": buyer_stack.stack_id, "resource_type": buyer_stack.resource_type,
                    "quantity": offer.quantity, "unit": buyer_stack.unit,
                    "amount_minor": total, "currency": offer.currency,
                    "seller_character_id": offer.seller_character_id,
                },
            ))
            return MarketPurchaseResult(transaction, world, False)

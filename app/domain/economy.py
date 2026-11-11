"""Validated economic records for the ACE prototype.

Money is represented as integer minor units. Ledger entries are signed and
must balance to zero within each transaction.
"""
from datetime import datetime
from enum import Enum

from pydantic import Field, model_validator

from app.domain.models import ACEModel, new_id, utc_now


class EconomicAccountType(str, Enum):
    CHARACTER = "character"
    ORGANIZATION = "organization"
    SYSTEM = "system"


class MarketOfferStatus(str, Enum):
    ACTIVE = "active"
    SOLD = "sold"
    CANCELLED = "cancelled"


class EconomicAccount(ACEModel):
    account_id: str = Field(default_factory=new_id)
    world_id: str
    account_type: EconomicAccountType = EconomicAccountType.CHARACTER
    owner_id: str
    currency: str = Field(min_length=3, max_length=3)
    balance_minor: int = Field(default=0)
    allow_overdraft: bool = False
    created_at: datetime = Field(default_factory=utc_now)

    @model_validator(mode="after")
    def validate_account(self):
        if self.currency != self.currency.upper() or not self.currency.isalpha():
            raise ValueError("Currency must be a three-letter uppercase code.")
        if self.account_type == EconomicAccountType.SYSTEM and not self.allow_overdraft:
            raise ValueError("System accounts must explicitly allow overdraft.")
        if self.account_type in {EconomicAccountType.CHARACTER, EconomicAccountType.ORGANIZATION} and self.allow_overdraft:
            raise ValueError("Character and organization accounts cannot allow overdraft.")
        if self.account_type in {EconomicAccountType.CHARACTER, EconomicAccountType.ORGANIZATION} and self.balance_minor < 0:
            raise ValueError("Character and organization account balances cannot be negative.")
        return self


class EconomicLedgerEntry(ACEModel):
    entry_id: str = Field(default_factory=new_id)
    transaction_id: str
    world_id: str
    account_id: str
    amount_minor: int
    currency: str = Field(min_length=3, max_length=3)
    occurred_at: datetime = Field(default_factory=utc_now)


class EconomicTransaction(ACEModel):
    transaction_id: str = Field(default_factory=new_id)
    idempotency_key: str = Field(min_length=1, max_length=200)
    world_id: str
    kind: str = Field(min_length=1, max_length=64)
    currency: str = Field(min_length=3, max_length=3)
    amount_minor: int = Field(gt=0)
    debit_account_id: str
    credit_account_id: str
    reference_id: str | None = None
    created_at: datetime = Field(default_factory=utc_now)

    @model_validator(mode="after")
    def validate_transaction(self):
        if self.debit_account_id == self.credit_account_id:
            raise ValueError("A transaction requires two different accounts.")
        if self.currency != self.currency.upper() or not self.currency.isalpha():
            raise ValueError("Currency must be a three-letter uppercase code.")
        return self


class MarketOffer(ACEModel):
    offer_id: str = Field(default_factory=new_id)
    world_id: str
    seller_character_id: str
    seller_account_id: str
    object_id: str
    location_id: str
    currency: str = Field(min_length=3, max_length=3)
    price_minor: int = Field(gt=0)
    status: MarketOfferStatus = MarketOfferStatus.ACTIVE
    created_at: datetime = Field(default_factory=utc_now)
    resolved_at: datetime | None = None
    buyer_character_id: str | None = None
    transaction_id: str | None = None

    @model_validator(mode="after")
    def validate_currency(self):
        if self.currency != self.currency.upper() or not self.currency.isalpha():
            raise ValueError("Currency must be a three-letter uppercase code.")
        if self.status == MarketOfferStatus.SOLD and (
            self.buyer_character_id is None or self.transaction_id is None
        ):
            raise ValueError("Sold offers require a buyer and transaction.")
        return self

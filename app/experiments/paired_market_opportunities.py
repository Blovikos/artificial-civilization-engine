"""Study-only public offer priority for causal P0/P20 comparisons (#138).

An offer UUID is a database handle, not an economic preference. The ordinary
market retains its historical policy; the matched six-firm trial opts into this
versioned and independently auditable public ranking.
"""
from __future__ import annotations

from hashlib import sha256
import json
from typing import Mapping, Sequence

from app.domain.enterprise import EnterpriseOffer


POLICY_VERSION = "ace.paired_public_offer_order.v1"


class PairedMarketOrder:
    """Rank local equal-price opportunities without any random identifiers.

    Stable sellers are the public manager/firm slots specified by the scenario,
    not UUID-sorted organization IDs. Scenario-generated idempotency keys are
    normalized by substituting the public seller slot for the organization ID.
    An unknown seller or indistinguishable pair FAILS CLOSED; offer_id and
    timestamp are never consulted. No buyer wallet, thoughts, or future stock
    enter the comparator.
    """

    def __init__(self, seller_slots: Mapping[str, str]):
        if (not seller_slots or
                any(not isinstance(k, str) or not k or
                    not isinstance(v, str) or not v for k, v in seller_slots.items()) or
                len(set(seller_slots.values())) != len(seller_slots)):
            raise ValueError("Paired market requires unique public seller slots.")
        self.seller_slots = dict(seller_slots)

    def public_policy(self) -> dict:
        return {
            "schema": POLICY_VERSION,
            "seller_slots": sorted(self.seller_slots.values()),
            "priority": ["unit_price_minor", "public_seller_slot",
                         "normalized_listing_idempotency_key"],
            "unknown_or_ambiguous_listing": "reject",
            "never_tie_break_by": ["offer_id", "stack_id", "created_at"],
            "manager_stock_selection": "own public resource/units/quantity/reserved/available; ambiguous rejects",
        }

    def key(self, offer: EnterpriseOffer) -> tuple[int, str, str]:
        seller = self.seller_slots.get(offer.seller_organization_id)
        if seller is None:
            raise AssertionError("Paired market has an undeclared local seller.")
        # Only persistent, public economic initiative labels may determine a
        # same-seller tie. No synthetic ID or original UUID is used.
        listing = (offer.idempotency_key or "").replace(
            offer.seller_organization_id, seller
        )
        return (offer.unit_price_minor, seller, listing)

    def sort_offers(self, offers: Sequence[EnterpriseOffer]) -> list[EnterpriseOffer]:
        keyed = [(self.key(offer), offer) for offer in offers]
        keys = [key for key, _ in keyed]
        if len(keys) != len(set(keys)):
            raise AssertionError(
                "Ambiguous equal-price paired listing: no public UUID-free tie key."
            )
        return [offer for _, offer in sorted(keyed, key=lambda pair: pair[0])]

    def sort_owned_offer_views(self, views: Sequence[dict],
                               local_offers: Sequence[EnterpriseOffer]) -> list[dict]:
        """Only the firm's public own offer handles; no foreign private data."""
        own = {row["offer_id"]: row for row in views}
        if len(own) != len(views):
            raise AssertionError("Duplicate manager offer handles.")
        found = [offer for offer in local_offers if offer.offer_id in own]
        if len(found) != len(own):
            raise AssertionError("Manager offer view is not grounded in local offers.")
        return [own[offer.offer_id] for offer in self.sort_offers(found)]

    @staticmethod
    def sort_own_stock_views(stocks: Sequence[dict]) -> list[dict]:
        """No UUID sorting among firm's own costed resource availability."""
        def public_key(row):
            return (row["resource_type"], row["unit"], row["quantity"],
                    row["reserved_quantity"], row["available_quantity"])
        keys = [public_key(row) for row in stocks]
        if len(keys) != len(set(keys)):
            raise AssertionError("Ambiguous equal firm stock; no UUID-free selector.")
        return sorted(stocks, key=public_key)

    def opportunity_book(self, offers: Sequence[EnterpriseOffer]) -> list[dict]:
        """Normalized local opportunity evidence, independent of offer UUIDs."""
        return [{
            "priority": list(self.key(offer)),
            "locality": offer.location_id,
            "resource": offer.resource_type,
            "unit": offer.unit,
            "currency": offer.currency,
            "quantity": offer.quantity,
            "available": offer.remaining_quantity,
            "status": offer.status.value,
        } for offer in self.sort_offers(offers)]

    def opportunity_sha256(self, offers: Sequence[EnterpriseOffer]) -> str:
        return sha256(json.dumps(self.opportunity_book(offers), sort_keys=True,
                                 separators=(",", ":")).encode("utf-8")).hexdigest()


def compare_pre_treatment_books(left: PairedMarketOrder,
                                left_offers: Sequence[EnterpriseOffer],
                                right: PairedMarketOrder,
                                right_offers: Sequence[EnterpriseOffer]) -> dict:
    """Fail closed before the treatment, never require post-treatment parity."""
    if left.public_policy() != right.public_policy():
        raise AssertionError("Different paired opportunity ordering policies.")
    a, b = left.opportunity_book(left_offers), right.opportunity_book(right_offers)
    if a != b:
        raise AssertionError("Different pre-treatment market opportunities.")
    return {
        "schema": POLICY_VERSION,
        "matched": True,
        "normalized_opportunity_sha256": left.opportunity_sha256(left_offers),
        "same_price_seller_priority": [item["priority"][1] for item in a],
        "scope": "same pre-treatment public local listings only",
    }

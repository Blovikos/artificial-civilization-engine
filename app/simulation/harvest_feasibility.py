"""Observer-only causal classification of personally visible harvest opportunities.

The audit records what one manager saw when a voluntary policy made a choice;
it cannot authorize harvests, infer hidden stock, or revive a failed transfer.
"""
from __future__ import annotations

import json
from collections import Counter

from app.persistence.sqlite_store import SQLiteStore


def harvest_gates(request, proposed_quantity: int) -> tuple[str, list[str]]:
    """Classify all candidate barriers, without claiming to prove causation."""
    blockers = []
    if request.available_quantity <= 0:
        blockers.append("no_local_source_stock")
    if request.own_local_quantity >= request.desired_local_quantity:
        blockers.append("own_stock_at_target")
    if request.energy < 0.2:
        blockers.append("low_energy")
    if request.hunger > 0.95:
        blockers.append("severe_hunger")
    if request.initiative < 0.12:
        blockers.append("low_initiative")
    if proposed_quantity > 0:
        return "positive_proposal", blockers
    if blockers:
        return blockers[0], blockers
    return "policy_declined", []


class HarvestFeasibilityAudit:
    """A first-hand decision snapshot, published only as aggregate counts."""

    def __init__(self, store: SQLiteStore):
        self.store = store
        with store._connect() as c:
            c.execute("""CREATE TABLE IF NOT EXISTS individual_harvest_opportunity_audit(
                world_id TEXT NOT NULL, source_id TEXT NOT NULL,
                organization_id TEXT NOT NULL, local_day INTEGER NOT NULL,
                actor_id TEXT NOT NULL, primary_reason TEXT NOT NULL,
                blockers_json TEXT NOT NULL, observation_json TEXT,
                proposed_quantity INTEGER NOT NULL CHECK(proposed_quantity>=0),
                PRIMARY KEY(world_id,source_id,organization_id,local_day)
            )""")

    @staticmethod
    def record(connection, world_id: str, day: int, request, proposed_quantity: int) -> None:
        reason, blockers = harvest_gates(request, proposed_quantity)
        own = {
            "available_source_quantity": request.available_quantity,
            "own_local_quantity": request.own_local_quantity,
            "desired_local_quantity": request.desired_local_quantity,
            "energy": request.energy,
            "hunger": request.hunger,
            "initiative": request.initiative,
        }
        connection.execute(
            """INSERT OR IGNORE INTO individual_harvest_opportunity_audit
               VALUES(?,?,?,?,?,?,?,?,?)""",
            (world_id, request.source_id, request.organization_id, day,
             request.actor_id, reason, json.dumps(blockers, sort_keys=True),
             json.dumps(own, sort_keys=True), proposed_quantity),
        )

    @staticmethod
    def recovered_receipt(connection, world_id: str, source_id: str,
                          org_id: str, actor_id: str, day: int,
                          quantity: int) -> None:
        # After a crash, do not reconstruct a fake pre-harvest body/stock view.
        connection.execute(
            """INSERT OR IGNORE INTO individual_harvest_opportunity_audit
               VALUES(?,?,?,?,?,?,?,?,?)""",
            (world_id, source_id, org_id, day, actor_id,
             "recovered_prior_receipt", "[]", None, quantity),
        )

    def summarize_day(self, world_id: str, day: int) -> dict:
        if type(day) is not int or day < 0:
            raise ValueError("An audit needs a valid local day.")
        with self.store._connect() as c:
            rows = c.execute(
                """SELECT primary_reason, blockers_json, proposed_quantity
                   FROM individual_harvest_opportunity_audit
                   WHERE world_id=? AND local_day=?""", (world_id, day),
            ).fetchall()
        reasons = Counter(row["primary_reason"] for row in rows)
        blockers = Counter(
            label for row in rows for label in json.loads(row["blockers_json"])
        )
        return {
            "observed_opportunities": len(rows),
            "positive_proposals": sum(row["proposed_quantity"] > 0 for row in rows),
            "proposed_units": sum(row["proposed_quantity"] for row in rows),
            "primary_reasons": dict(sorted(reasons.items())),
            "cooccurring_barriers": dict(sorted(blockers.items())),
        }

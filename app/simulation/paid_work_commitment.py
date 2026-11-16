"""A bounded work plan informed by the resident's own committed wages."""
from datetime import datetime, timedelta

from app.persistence.sqlite_store import SQLiteStore
from app.simulation.individual_economic_agency import (
    NeedsAwareWorkProvider, WorkChoice, WorkOpportunity,
)


class PaidWorkCommitment:
    """Recent paid sessions can justify keeping an existing work plan."""

    def __init__(self, store: SQLiteStore, world_id: str):
        self.store = store
        self.world_id = world_id
        self.baseline = NeedsAwareWorkProvider()

    def decide(self, request: WorkOpportunity, *, at: datetime) -> WorkChoice:
        decision = self.baseline.decide(request)
        # Only revisit a savings-based refusal. Other baseline decisions retain
        # their location, physiology, initiative and attendance constraints.
        if (
            decision.reason != self.baseline.SAVINGS_REFUSAL
            or request.wage_minor == 0
            or request.wallet_minor > request.wage_minor * 8
        ):
            return decision
        with self.store._connect() as connection:
            receipts = connection.execute(
                """
                SELECT 1
                  FROM work_records
                 WHERE world_id = ? AND contract_id = ?
                   AND json_extract(record_json, '$.worker_character_id') = ?
                   AND json_type(record_json, '$.transaction_id') = 'text'
                   AND json_extract(record_json, '$.wage_paid_minor') >= ?
                   AND julianday(json_extract(record_json, '$.occurred_at')) >= julianday(?)
                   AND julianday(json_extract(record_json, '$.occurred_at')) < julianday(?)
                 LIMIT 2
                """,
                (self.world_id, request.contract_id, request.actor_id, request.wage_minor,
                 (at - timedelta(days=3)).isoformat(), at.isoformat()),
            ).fetchall()
        if len(receipts) < 2:
            return decision
        return WorkChoice(action="work", reason="Keep working after two recently paid sessions.")

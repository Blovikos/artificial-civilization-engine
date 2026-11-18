"""Six-firm opted-in, same-writer economic event queue for Core #139.

This is an event-time adapter, NOT a new clock or autonomous decision maker.
The manager/workers' decisions, listings and household purchases remain distinct
validated actions. Labour-gated organization production does not progress in idle
time. No post-commit domain runner is used with this adapter.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import sqlite3
from typing import Callable

from app.domain.finance import EnterpriseLoan, LoanStatus
from app.domain.freight import FreightAgreement, FreightStatus
from app.domain.production import ProductionOrder
from app.domain.supply_chain import OrganizationShipment
from app.simulation.causal_time import (
    V3_START_UTC, WorldIntervalBlocked, TransactionalWorldTimeHooks,
)
from app.simulation.enterprise import EnterpriseEngine
from app.simulation.finance import EnterpriseFinanceEngine
from app.simulation.freight import FreightEngine
from app.simulation.production import ProductionEngine
from app.simulation.renewable_resources import RenewableResourceEngine, RenewableSource
from app.simulation.supply_chain import SupplyChainEngine


class SixFirmTransactionalWorldTime(TransactionalWorldTimeHooks):
    """All timed services are enumerated; unknown enabled ones fail closed.

    The trusted scenario dispatcher must attest no eligible resident action.
    This class cannot infer voluntary decisions from the full world state.
    """

    contract_version = "ace.six_firm_transactional_time.v1"
    KNOWN_SERVICES = frozenset({
        "production", "shipment", "freight", "loan", "renewable",
    })

    def __init__(
        self, store, world_id: str, *, quiet_authorized: Callable[[], bool],
        active_services: frozenset[str] | None = None,
    ):
        if not world_id or not callable(quiet_authorized):
            raise WorldIntervalBlocked("Six-firm time needs world and trusted quiet decision.")
        self.store = store
        self.world_id = world_id
        self.quiet_authorized = quiet_authorized
        services = self.KNOWN_SERVICES if active_services is None else frozenset(active_services)
        if services != self.KNOWN_SERVICES:
            raise WorldIntervalBlocked(
                "Unsupported or omitted active time service: " +
                ", ".join(sorted(services ^ self.KNOWN_SERVICES))
            )
        self.production = ProductionEngine(store)
        self.market = EnterpriseEngine(store)
        self.shipments = SupplyChainEngine(store, self.market)
        self.freight = FreightEngine(store, self.market)
        self.finance = EnterpriseFinanceEngine(store, self.market)
        self.nature = RenewableResourceEngine(store)

    @staticmethod
    def _time(value: datetime) -> datetime:
        if not isinstance(value, datetime) or value.tzinfo is None:
            raise WorldIntervalBlocked("Timed domain record lacks UTC timestamp.")
        if value.utcoffset() != timedelta(0) or value.microsecond:
            raise WorldIntervalBlocked("Timed domain record must use UTC whole seconds.")
        return value

    @staticmethod
    def _exists(c: sqlite3.Connection, name: str) -> bool:
        return c.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone() is not None

    def _due(self, c: sqlite3.Connection, world) -> list[tuple[datetime, str, str]]:
        now = self._time(world.simulation_time)
        due: list[tuple[datetime, str, str]] = []
        wid = world.world_id
        if self._exists(c, "production_orders"):
            for row in c.execute(
                "SELECT order_json FROM production_orders WHERE world_id=? AND status='active'",
                (wid,),
            ):
                order = ProductionOrder.model_validate_json(row["order_json"])
                remaining = order.recipe.duration_seconds - order.elapsed_seconds
                if remaining <= 0 or order.started_at > now:
                    raise WorldIntervalBlocked("Unsupported active production progress.")
                due.append((now + timedelta(seconds=remaining), "production", order.order_id))
        if self._exists(c, "organization_shipments"):
            for row in c.execute(
                "SELECT shipment_json FROM organization_shipments WHERE world_id=? AND status='in_transit'",
                (wid,),
            ):
                item = OrganizationShipment.model_validate_json(row["shipment_json"])
                due.append((self._time(item.arrives_at), "shipment", item.shipment_id))
        if self._exists(c, "freight_agreements"):
            for row in c.execute(
                "SELECT agreement_json FROM freight_agreements WHERE world_id=?", (wid,),
            ):
                item = FreightAgreement.model_validate_json(row["agreement_json"])
                if item.status == FreightStatus.OFFERED:
                    when = item.acceptance_deadline + timedelta(seconds=1)
                elif item.status == FreightStatus.FUNDED:
                    when = item.dispatch_deadline + timedelta(seconds=1)
                elif item.status == FreightStatus.IN_TRANSIT:
                    when = item.arrives_at
                else:
                    continue
                due.append((self._time(when), "freight", item.agreement_id))
        if self._exists(c, "enterprise_loans"):
            for row in c.execute(
                "SELECT loan_json FROM enterprise_loans WHERE world_id=?", (wid,),
            ):
                loan = EnterpriseLoan.model_validate_json(row["loan_json"])
                if loan.status == LoanStatus.OFFERED:
                    when = loan.acceptance_deadline + timedelta(seconds=1)
                elif loan.status == LoanStatus.ACTIVE:
                    when = loan.first_due_at + timedelta(
                        seconds=loan.interval_seconds * loan.installment_index
                    )
                else:
                    continue
                due.append((self._time(when), "loan", loan.loan_id))
        if self._exists(c, "renewable_sources"):
            for row in c.execute(
                "SELECT source_json FROM renewable_sources WHERE world_id=?", (wid,),
            ):
                source = RenewableSource.model_validate_json(row["source_json"])
                when = V3_START_UTC + timedelta(days=source.last_advanced_day + 1)
                due.append((self._time(when), "renewable", source.source_id))
        # Labor-gated organization_production_orders have no elapsed-time due:
        # only a verified employee contribution can move or finish their output.
        return sorted(due, key=lambda e: (e[0], e[1], e[2]))

    def _require_covered_world(self, connection, world) -> None:
        # Shared event-queue validation is NOT a quiet-attestation check:
        # committed actions and zero-second head drains must use this queue.
        if world.world_id != self.world_id:
            raise WorldIntervalBlocked("Foreign world supplied to economic time hook.")
        if self.store.database_path is None:
            raise WorldIntervalBlocked("No same-store economic time connection.")
        if self._exists(connection, "household_daily_needs") and connection.execute(
            "SELECT 1 FROM household_daily_needs WHERE world_id=? LIMIT 1",
            (world.world_id,),
        ).fetchone():
            raise WorldIntervalBlocked("Legacy household daily-needs writer is active.")

    def require_quiet(self, connection, world) -> None:
        self._require_covered_world(connection, world)
        if not self.quiet_authorized():
            raise WorldIntervalBlocked("No verified action-free interval authorization.")
        if any(t <= world.simulation_time for t, _, _ in self._due(connection, world)):
            raise WorldIntervalBlocked("Pending economic event must be dispatched first.")

    def next_due_at(self, connection, world) -> datetime | None:
        self._require_covered_world(connection, world)
        due = self._due(connection, world)
        return due[0][0] if due else None

    def settle_elapsed(self, connection, world, end_utc, seconds, interval_id) -> tuple[str, ...]:
        if (world.world_id != self.world_id
                or type(seconds) is not int or seconds < 0
                or end_utc != world.simulation_time + timedelta(seconds=seconds)):
            raise WorldIntervalBlocked("Economic time settlement is not the authorized interval.")
        # Core staged the end clock in this same SQLite writer; never open another.
        persisted = SupplyChainEngine._world(connection, self.world_id)
        if persisted.simulation_time != end_utc:
            raise WorldIntervalBlocked("Domain settlement requires staged Core end clock.")
        start_rowid = connection.execute(
            "SELECT COALESCE(MAX(rowid),0) AS n FROM world_events WHERE world_id=?",
            (self.world_id,),
        ).fetchone()["n"]
        if seconds > 0 and self._exists(connection, "production_orders") and connection.execute(
            "SELECT 1 FROM production_orders WHERE world_id=? AND status='active' LIMIT 1",
            (self.world_id,),
        ).fetchone():
            self.production.advance_world(
                self.world_id, seconds, end_utc, f"world-interval:{interval_id}",
                _connection=connection,
            )
        # Stable service ordering: progress -> shipping -> freight escrow ->
        # loan settlement/default -> ecological day checkpoint. No market fill.
        self.shipments.advance_world(self.world_id, end_utc, _connection=connection)
        self.freight.advance_world(self.world_id, end_utc, _connection=connection)
        self.finance.advance_world(self.world_id, end_utc, _connection=connection)
        if self._exists(connection, "renewable_sources"):
            sources = sorted(
                (RenewableSource.model_validate_json(row["source_json"])
                 for row in connection.execute(
                     "SELECT source_json FROM renewable_sources WHERE world_id=?",
                     (self.world_id,),
                 )),
                key=lambda s: (s.location_id, s.resource_type, s.source_id),
            )
            day = (end_utc - V3_START_UTC).days
            for source in sources:
                if day > source.last_advanced_day:
                    if day != source.last_advanced_day + 1:
                        raise WorldIntervalBlocked("Ecological regeneration skipped a day.")
                    self.nature.advance_day(
                        source.source_id, day, end_utc, _connection=connection,
                    )
        # Domain receipts are immutable persisted event IDs; Core embeds them
        # in the authoritative interval receipt before this transaction commits.
        return tuple(
            f"world-event:{row['event_id']}" for row in connection.execute(
                "SELECT event_id FROM world_events WHERE world_id=? AND rowid>? ORDER BY rowid",
                (self.world_id, start_rowid),
            )
        )

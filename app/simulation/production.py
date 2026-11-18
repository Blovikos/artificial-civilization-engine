"""Transactional, location-bound production processes."""
from contextlib import nullcontext
import sqlite3
from datetime import datetime

from app.domain.inventory import ResourceOffer, ResourceStack
from app.domain.models import EventType, WorldEvent, WorldState, CharacterState
from app.domain.production import (
    ProductionOrder, ProductionRecipe, ProductionStatus,
)
from app.persistence.sqlite_store import SQLiteStore


class ProductionError(ValueError):
    """A production request violates recipe, resource, or process state."""


class ProductionEngine:
    """Reserves local inputs and creates outputs only after virtual-time completion."""

    def __init__(self, store: SQLiteStore):
        self.store = store
        self._initialize_schema()

    def _initialize_schema(self) -> None:
        with self.store._connect() as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS production_orders (
                    order_id TEXT PRIMARY KEY,
                    world_id TEXT NOT NULL,
                    status TEXT NOT NULL,
                    started_at TEXT NOT NULL,
                    idempotency_key TEXT NOT NULL,
                    order_json TEXT NOT NULL,
                    UNIQUE(world_id, idempotency_key)
                )
            """)
            connection.execute("""
                CREATE INDEX IF NOT EXISTS idx_production_world_status
                ON production_orders(world_id, status, started_at)
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS production_reservations (
                    order_id TEXT NOT NULL,
                    stack_id TEXT NOT NULL,
                    quantity INTEGER NOT NULL CHECK(quantity > 0),
                    PRIMARY KEY(order_id, stack_id)
                )
            """)
            connection.execute("""
                CREATE INDEX IF NOT EXISTS idx_production_reservations_stack
                ON production_reservations(stack_id)
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS production_advances (
                    world_id TEXT NOT NULL,
                    idempotency_key TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    PRIMARY KEY(world_id, idempotency_key)
                )
            """)

    @staticmethod
    def _reserved_by_offers(connection, stack_id: str) -> int:
        rows = connection.execute(
            "SELECT offer_json FROM resource_offers WHERE stack_id = ? AND status = 'active'",
            (stack_id,),
        ).fetchall()
        return sum(ResourceOffer.model_validate_json(row["offer_json"]).quantity for row in rows)

    @staticmethod
    def _reserved_by_production(connection, stack_id: str) -> int:
        row = connection.execute(
            "SELECT COALESCE(SUM(quantity), 0) AS total FROM production_reservations WHERE stack_id = ?",
            (stack_id,),
        ).fetchone()
        return int(row["total"])

    def start(
        self, world_id: str, producer_character_id: str,
        recipe: ProductionRecipe, idempotency_key: str,
    ) -> ProductionOrder:
        if not idempotency_key or len(idempotency_key) > 200:
            raise ProductionError("A non-empty idempotency key of at most 200 characters is required.")
        with self.store._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            existing = connection.execute(
                "SELECT order_json FROM production_orders WHERE world_id = ? AND idempotency_key = ?",
                (world_id, idempotency_key),
            ).fetchone()
            if existing is not None:
                order = ProductionOrder.model_validate_json(existing["order_json"])
                if order.producer_character_id != producer_character_id or order.recipe != recipe:
                    raise ProductionError("Idempotency key was already used for a different production order.")
                return order

            world_row = connection.execute(
                "SELECT state_json FROM world_snapshots WHERE world_id = ?", (world_id,)
            ).fetchone()
            character_row = connection.execute(
                "SELECT state_json FROM character_snapshots WHERE world_id = ? AND character_id = ?",
                (world_id, producer_character_id),
            ).fetchone()
            if world_row is None or character_row is None:
                raise ProductionError("World and producer must be persisted before production starts.")
            world = WorldState.model_validate_json(world_row["state_json"])
            producer = CharacterState.model_validate_json(character_row["state_json"])
            location_id = producer.body.location_id
            if location_id not in world.locations:
                raise ProductionError("Producer's current location does not exist.")
            if recipe.required_facility_type is not None:
                facility_found = any(
                    item.location_id == location_id
                    and item.properties.get("facility_type") == recipe.required_facility_type
                    for item in world.objects.values()
                )
                if not facility_found:
                    raise ProductionError("Required production facility is not present at this location.")

            reservations: list[tuple[str, int]] = []
            for requirement in recipe.inputs:
                rows = connection.execute(
                    """SELECT stack_id, stack_json FROM resource_stacks
                       WHERE world_id = ? AND location_id = ? AND owner_character_id = ?
                       AND resource_type = ? ORDER BY stack_id""",
                    (world_id, location_id, producer_character_id, requirement.resource_type),
                ).fetchall()
                remaining = requirement.quantity
                for row in rows:
                    stack = ResourceStack.model_validate_json(row["stack_json"])
                    if stack.unit != requirement.unit:
                        continue
                    free = (
                        stack.quantity
                        - self._reserved_by_offers(connection, stack.stack_id)
                        - self._reserved_by_production(connection, stack.stack_id)
                    )
                    take = min(max(free, 0), remaining)
                    if take:
                        reservations.append((stack.stack_id, take))
                        remaining -= take
                    if remaining == 0:
                        break
                if remaining:
                    raise ProductionError(
                        f"Insufficient unreserved {requirement.resource_type} ({requirement.unit}) at production location."
                    )

            order = ProductionOrder(
                world_id=world_id, recipe=recipe,
                producer_character_id=producer_character_id,
                location_id=location_id, started_at=world.simulation_time,
                updated_at=world.simulation_time, idempotency_key=idempotency_key,
            )
            connection.execute(
                """INSERT INTO production_orders(
                       order_id, world_id, status, started_at, idempotency_key, order_json
                   ) VALUES (?, ?, ?, ?, ?, ?)""",
                (order.order_id, world_id, order.status.value,
                 order.started_at.isoformat(), idempotency_key, order.model_dump_json()),
            )
            connection.executemany(
                "INSERT INTO production_reservations(order_id, stack_id, quantity) VALUES (?, ?, ?)",
                [(order.order_id, stack_id, quantity) for stack_id, quantity in reservations],
            )
            self.store._insert_event(connection, WorldEvent(
                world_id=world_id, event_type=EventType.PRODUCTION_STARTED,
                occurred_at=world.simulation_time, actor_character_id=producer_character_id,
                location_id=location_id,
                payload={
                    "order_id": order.order_id, "recipe_id": recipe.recipe_id,
                    "recipe_name": recipe.name, "duration_seconds": recipe.duration_seconds,
                    "reserved_inputs": [
                        {"stack_id": stack_id, "quantity": quantity}
                        for stack_id, quantity in reservations
                    ],
                },
            ))
            return order

    def get_order(self, order_id: str) -> ProductionOrder | None:
        with self.store._connect() as connection:
            row = connection.execute(
                "SELECT order_json FROM production_orders WHERE order_id = ?", (order_id,)
            ).fetchone()
        return None if row is None else ProductionOrder.model_validate_json(row["order_json"])

    def list_orders(self, world_id: str, status: ProductionStatus | None = None) -> list[ProductionOrder]:
        query = "SELECT order_json FROM production_orders WHERE world_id = ?"
        params: list = [world_id]
        if status is not None:
            query += " AND status = ?"
            params.append(status.value)
        query += " ORDER BY started_at, order_id"
        with self.store._connect() as connection:
            rows = connection.execute(query, params).fetchall()
        return [ProductionOrder.model_validate_json(row["order_json"]) for row in rows]

    def cancel(self, order_id: str, occurred_at: datetime) -> ProductionOrder:
        with self.store._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT order_json FROM production_orders WHERE order_id = ?", (order_id,)
            ).fetchone()
            if row is None:
                raise ProductionError("Production order does not exist.")
            order = ProductionOrder.model_validate_json(row["order_json"])
            if order.status != ProductionStatus.ACTIVE:
                raise ProductionError("Only active production orders can be cancelled.")
            cancelled = ProductionOrder.model_validate({
                **order.model_dump(mode="python"),
                "status": ProductionStatus.CANCELLED,
                "cancelled_at": occurred_at, "updated_at": occurred_at,
            })
            connection.execute(
                "UPDATE production_orders SET status = ?, order_json = ? WHERE order_id = ?",
                (cancelled.status.value, cancelled.model_dump_json(), order_id),
            )
            connection.execute("DELETE FROM production_reservations WHERE order_id = ?", (order_id,))
            self.store._insert_event(connection, WorldEvent(
                world_id=order.world_id, event_type=EventType.PRODUCTION_CANCELLED,
                occurred_at=occurred_at, actor_character_id=order.producer_character_id,
                location_id=order.location_id,
                payload={"order_id": order_id, "elapsed_seconds_lost": order.elapsed_seconds},
            ))
            return cancelled

    def advance_world(
        self, world_id: str, elapsed_seconds: int, occurred_at: datetime,
        idempotency_key: str, *, _connection=None,
    ) -> list[ProductionOrder]:
        if isinstance(elapsed_seconds, bool) or not isinstance(elapsed_seconds, int) or elapsed_seconds <= 0:
            raise ProductionError("Production advancement must be a positive integer number of seconds.")
        if not idempotency_key or len(idempotency_key) > 200:
            raise ProductionError("A non-empty advancement idempotency key is required.")
        updated_orders: list[ProductionOrder] = []
        with (self.store._connect() if _connection is None
              else nullcontext(_connection)) as connection:
            if _connection is None:
                connection.execute("BEGIN IMMEDIATE")
            # An opted-in v3 world can progress only inside Core's actual
            # committed interval writer, not through a fresh legacy key or
            # a caller-supplied connection. Legacy worlds remain unchanged.
            world_row = connection.execute(
                "SELECT state_json FROM world_snapshots WHERE world_id=?",
                (world_id,),
            ).fetchone()
            if world_row is not None:
                persisted_world = WorldState.model_validate_json(world_row["state_json"])
                from app.simulation.causal_time import (
                    V3_OPT_IN_PROPERTY, V3_ECONOMIC_TIME_PROPERTY,
                    _is_trusted_production_interval,
                )
                if (persisted_world.properties.get(V3_OPT_IN_PROPERTY) is True
                        and persisted_world.properties.get(V3_ECONOMIC_TIME_PROPERTY)):
                    if (_connection is None or persisted_world.simulation_time != occurred_at
                            or not _is_trusted_production_interval(
                                connection, world_id, occurred_at, elapsed_seconds,
                                idempotency_key,
                            )):
                        raise ProductionError(
                            "V3 production progress requires trusted Core interval settlement."
                        )
            already = connection.execute(
                "SELECT 1 FROM production_advances WHERE world_id = ? AND idempotency_key = ?",
                (world_id, idempotency_key),
            ).fetchone()
            if already:
                return []
            rows = connection.execute(
                "SELECT order_json FROM production_orders WHERE world_id = ? AND status = 'active' ORDER BY started_at, order_id",
                (world_id,),
            ).fetchall()
            for row in rows:
                order = ProductionOrder.model_validate_json(row["order_json"])
                elapsed = min(order.recipe.duration_seconds, order.elapsed_seconds + elapsed_seconds)
                complete = elapsed == order.recipe.duration_seconds
                next_order = ProductionOrder.model_validate({
                    **order.model_dump(mode="python"),
                    "elapsed_seconds": elapsed,
                    "updated_at": occurred_at,
                    "status": ProductionStatus.COMPLETED if complete else ProductionStatus.ACTIVE,
                    "completed_at": occurred_at if complete else None,
                })
                if complete:
                    reservations = connection.execute(
                        "SELECT stack_id, quantity FROM production_reservations WHERE order_id = ?",
                        (order.order_id,),
                    ).fetchall()
                    for reservation in reservations:
                        stack_row = connection.execute(
                            "SELECT stack_json FROM resource_stacks WHERE stack_id = ?",
                            (reservation["stack_id"],),
                        ).fetchone()
                        if stack_row is None:
                            raise ProductionError("A reserved input stack disappeared.")
                        stack = ResourceStack.model_validate_json(stack_row["stack_json"])
                        quantity = int(reservation["quantity"])
                        if stack.quantity < quantity:
                            raise ProductionError("A reserved input stack no longer contains its reserved quantity.")
                        remaining = stack.quantity - quantity
                        if remaining:
                            changed = ResourceStack.model_validate({
                                **stack.model_dump(mode="python"),
                                "quantity": remaining, "updated_at": occurred_at,
                            })
                            connection.execute(
                                "UPDATE resource_stacks SET quantity = ?, stack_json = ? WHERE stack_id = ?",
                                (remaining, changed.model_dump_json(), stack.stack_id),
                            )
                        else:
                            connection.execute("DELETE FROM resource_stacks WHERE stack_id = ?", (stack.stack_id,))
                    connection.execute("DELETE FROM production_reservations WHERE order_id = ?", (order.order_id,))
                    output = ResourceStack(
                        world_id=world_id, resource_type=order.recipe.output_resource_type,
                        name=order.recipe.output_name, description=order.recipe.output_description,
                        quantity=order.recipe.output_quantity, unit=order.recipe.output_unit,
                        location_id=order.location_id,
                        owner_character_id=order.producer_character_id,
                        is_carried=False, properties=order.recipe.output_properties,
                        created_at=occurred_at, updated_at=occurred_at,
                    )
                    connection.execute(
                        """INSERT INTO resource_stacks(
                            stack_id, world_id, location_id, owner_character_id,
                            resource_type, quantity, stack_json, is_carried
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, 0)""",
                        (output.stack_id, world_id, output.location_id,
                         output.owner_character_id, output.resource_type,
                         output.quantity, output.model_dump_json()),
                    )
                    event_type = EventType.PRODUCTION_COMPLETED
                    payload = {
                        "order_id": order.order_id, "recipe_id": order.recipe.recipe_id,
                        "output_stack_id": output.stack_id,
                        "output_resource_type": output.resource_type,
                        "output_quantity": output.quantity, "output_unit": output.unit,
                    }
                else:
                    event_type = EventType.PRODUCTION_PROGRESS_UPDATED
                    payload = {
                        "order_id": order.order_id, "elapsed_seconds": elapsed,
                        "duration_seconds": order.recipe.duration_seconds,
                        "progress": elapsed / order.recipe.duration_seconds,
                    }
                connection.execute(
                    "UPDATE production_orders SET status = ?, order_json = ? WHERE order_id = ?",
                    (next_order.status.value, next_order.model_dump_json(), order.order_id),
                )
                self.store._insert_event(connection, WorldEvent(
                    world_id=world_id, event_type=event_type,
                    occurred_at=occurred_at, actor_character_id=order.producer_character_id,
                    location_id=order.location_id, payload=payload,
                    correlation_id=idempotency_key,
                ))
                updated_orders.append(next_order)
            connection.execute(
                "INSERT INTO production_advances(world_id, idempotency_key, created_at) VALUES (?, ?, ?)",
                (world_id, idempotency_key, occurred_at.isoformat()),
            )
        return updated_orders

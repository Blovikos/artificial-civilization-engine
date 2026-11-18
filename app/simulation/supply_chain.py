"""Authoritative bounded supply planning and inter-facility shipment lifecycle."""
from contextlib import nullcontext
from datetime import timedelta

from app.domain.models import CharacterState, EventType, WorldEvent, WorldState
from app.domain.organization import OrganizationFacility, OrganizationResourceStack, OrganizationStatus
from app.domain.supply_chain import (
    OrganizationShipment, ShipmentStatus, InputShortage, ProductionSupplyPlan,
)
from app.domain.production import ProductionRecipe
from app.domain.enterprise import EnterpriseOffer
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.organizations import OrganizationEngine
from app.simulation.enterprise import EnterpriseEngine, EnterpriseError


class SupplyChainError(ValueError):
    """Supply chain request violates physical, knowledge, or property constraints."""


class SupplyChainEngine:
    """Shipment stock exists only in one place: origin, transit, or destination."""

    def __init__(self, store: SQLiteStore, enterprise: EnterpriseEngine):
        self.store = store
        self.enterprise = enterprise
        with store._connect() as c:
            c.execute("""CREATE TABLE IF NOT EXISTS organization_shipments (
                shipment_id TEXT PRIMARY KEY, world_id TEXT NOT NULL,
                organization_id TEXT NOT NULL, status TEXT NOT NULL,
                arrives_at TEXT NOT NULL, idempotency_key TEXT NOT NULL,
                shipment_json TEXT NOT NULL, UNIQUE(world_id,idempotency_key))""")
            c.execute("""CREATE INDEX IF NOT EXISTS idx_org_shipments_due
                ON organization_shipments(world_id,status,arrives_at)""")

    @staticmethod
    def _facility(c, org_id, facility_id):
        row = c.execute(
            "SELECT facility_json FROM organization_facilities WHERE organization_id=? AND facility_id=? AND active=1",
            (org_id,facility_id),
        ).fetchone()
        if row is None:
            raise SupplyChainError("Active organization facility does not exist.")
        return OrganizationFacility.model_validate_json(row["facility_json"])

    @staticmethod
    def _actor(c, world_id, character_id):
        row=c.execute("SELECT state_json FROM character_snapshots WHERE world_id=? AND character_id=?",
                      (world_id,character_id)).fetchone()
        if row is None:
            raise SupplyChainError("Manager is not persisted in the world.")
        return CharacterState.model_validate_json(row["state_json"])

    @staticmethod
    def _world(c,world_id):
        row=c.execute("SELECT state_json FROM world_snapshots WHERE world_id=?", (world_id,)).fetchone()
        if row is None:
            raise SupplyChainError("World is not persisted.")
        return WorldState.model_validate_json(row["state_json"])

    def list_shipments(self, org_id):
        with self.store._connect() as c:
            rows=c.execute(
                "SELECT shipment_json FROM organization_shipments WHERE organization_id=? ORDER BY rowid",
                (org_id,),
            ).fetchall()
        return [OrganizationShipment.model_validate_json(row["shipment_json"]) for row in rows]

    def get_shipment(self, shipment_id):
        with self.store._connect() as c:
            row=c.execute("SELECT shipment_json FROM organization_shipments WHERE shipment_id=?",
                          (shipment_id,)).fetchone()
        return OrganizationShipment.model_validate_json(row["shipment_json"]) if row else None

    def dispatch(self, organization_id, manager_id, source_facility_id, destination_facility_id,
                 stack_id, quantity, route, occurred_at, idempotency_key):
        if type(quantity) is not int or quantity<=0:
            raise SupplyChainError("Shipment quantity must be a positive integer.")
        if not idempotency_key or len(idempotency_key)>200:
            raise SupplyChainError("Shipment idempotency key is required.")
        with self.store._connect() as c:
            c.execute("BEGIN IMMEDIATE")
            org=OrganizationEngine._org(c,organization_id)
            OrganizationEngine._manager(c,organization_id,manager_id)
            old=c.execute("SELECT shipment_json FROM organization_shipments WHERE world_id=? AND idempotency_key=?",
                          (org.world_id,idempotency_key)).fetchone()
            if old:
                shipment=OrganizationShipment.model_validate_json(old["shipment_json"])
                if (shipment.organization_id,shipment.dispatched_by_character_id,shipment.source_facility_id,
                    shipment.destination_facility_id,shipment.source_stack_id,shipment.quantity,shipment.route)!=(
                    organization_id,manager_id,source_facility_id,destination_facility_id,stack_id,quantity,route):
                    raise SupplyChainError("Shipment key reused with different parameters.")
                return shipment
            if org.status!=OrganizationStatus.ACTIVE:
                raise SupplyChainError("Only active organizations can dispatch shipments.")
            source=self._facility(c,organization_id,source_facility_id)
            destination=self._facility(c,organization_id,destination_facility_id)
            if source.location_id==destination.location_id:
                raise SupplyChainError("Shipment must connect different locations.")
            actor=self._actor(c,org.world_id,manager_id)
            if actor.body.location_id!=source.location_id:
                raise SupplyChainError("Manager must dispatch from source facility.")
            world=self._world(c,org.world_id)
            if world.simulation_time!=occurred_at:
                raise SupplyChainError("Dispatch must use current authoritative virtual time.")
            if not isinstance(route,list) or len(route)<2 or route[0]!=source.location_id or route[-1]!=destination.location_id:
                raise SupplyChainError("Route endpoints do not match facilities.")
            if len(route)>len(world.locations) or len(set(route))!=len(route):
                raise SupplyChainError("Route must be finite and without repeated locations.")
            for a,b in zip(route,route[1:]):
                if a not in world.locations or b not in world.locations:
                    raise SupplyChainError("Route references a missing location.")
                if b not in actor.known_exits.get(a,[]):
                    raise SupplyChainError("Manager has not learned the route connection.")
                if b not in world.locations[a].properties.get("exits",[]):
                    raise SupplyChainError("Route is not physically reachable.")
            per_edge=world.properties.get("shipment_seconds_per_edge",3600)
            if type(per_edge) is not int or per_edge<1 or per_edge>30*86400:
                raise SupplyChainError("Invalid shipment transit duration configuration.")
            row=c.execute("SELECT stack_json FROM organization_resources WHERE stack_id=?",
                          (stack_id,)).fetchone()
            if row is None:
                raise SupplyChainError("Source resource does not exist.")
            stack=OrganizationResourceStack.model_validate_json(row["stack_json"])
            if stack.organization_id!=organization_id or stack.location_id!=source.location_id:
                raise SupplyChainError("Source inventory belongs to a different facility.")
            if stack.quantity-self.enterprise._active_reservations(c,stack_id)<quantity:
                raise SupplyChainError("Insufficient unreserved stock for shipment.")
            remaining=stack.quantity-quantity
            if remaining:
                changed=stack.model_copy(update={"quantity":remaining,"updated_at":occurred_at})
                c.execute("UPDATE organization_resources SET quantity=?,stack_json=? WHERE stack_id=?",
                          (remaining,changed.model_dump_json(),stack_id))
            else:
                c.execute("DELETE FROM organization_resources WHERE stack_id=?", (stack_id,))
            shipment=OrganizationShipment(
                world_id=org.world_id,organization_id=organization_id,
                dispatched_by_character_id=manager_id,source_facility_id=source_facility_id,
                destination_facility_id=destination_facility_id,source_stack_id=stack_id,
                resource_type=stack.resource_type,name=stack.name,unit=stack.unit,quantity=quantity,
                route=route,dispatched_at=occurred_at,
                arrives_at=occurred_at+timedelta(seconds=(len(route)-1)*per_edge),
                idempotency_key=idempotency_key,
            )
            c.execute("INSERT INTO organization_shipments VALUES(?,?,?,?,?,?,?)",
                (shipment.shipment_id,org.world_id,org.organization_id,shipment.status.value,
                 shipment.arrives_at.isoformat(),idempotency_key,shipment.model_dump_json()))
            self.store._insert_event(c,WorldEvent(
                world_id=org.world_id,event_type=EventType.ORGANIZATION_SHIPMENT_DISPATCHED,
                actor_character_id=manager_id,location_id=source.location_id,occurred_at=occurred_at,
                payload={"shipment_id":shipment.shipment_id,"organization_id":organization_id,
                         "quantity":quantity,"resource_type":stack.resource_type,
                         "route":route,"arrives_at":shipment.arrives_at.isoformat()}))
            return shipment

    def advance_world(self, world_id, occurred_at, *, _connection=None):
        """Deliver due shipments; idempotent and atomic, never invent stock."""
        results=[]
        with (self.store._connect() if _connection is None
              else nullcontext(_connection)) as c:
            if _connection is None:
                c.execute("BEGIN IMMEDIATE")
            world=self._world(c,world_id)
            if occurred_at>world.simulation_time:
                raise SupplyChainError("Shipment delivery cannot run ahead of the world clock.")
            rows=c.execute("""SELECT shipment_json FROM organization_shipments
                WHERE world_id=? AND status='in_transit' AND arrives_at<=?
                ORDER BY arrives_at,shipment_id""",
                (world_id,occurred_at.isoformat())).fetchall()
            for row in rows:
                shipment=OrganizationShipment.model_validate_json(row["shipment_json"])
                try:
                    destination=self._facility(c,shipment.organization_id,shipment.destination_facility_id)
                except SupplyChainError:
                    continue  # Cargo remains in transit until destination is active.
                received=OrganizationResourceStack(
                    world_id=world_id,organization_id=shipment.organization_id,
                    location_id=destination.location_id,resource_type=shipment.resource_type,
                    name=shipment.name,unit=shipment.unit,quantity=shipment.quantity,
                    created_at=occurred_at,updated_at=occurred_at,
                )
                c.execute("INSERT INTO organization_resources VALUES(?,?,?,?,?,?,?)",
                    (received.stack_id,world_id,shipment.organization_id,destination.location_id,
                     shipment.resource_type,shipment.quantity,received.model_dump_json()))
                delivered=shipment.model_copy(update={"status":ShipmentStatus.DELIVERED,
                    "delivered_at":occurred_at,"received_stack_id":received.stack_id})
                c.execute("UPDATE organization_shipments SET status=?,shipment_json=? WHERE shipment_id=?",
                    (delivered.status.value,delivered.model_dump_json(),delivered.shipment_id))
                self.store._insert_event(c,WorldEvent(
                    world_id=world_id,event_type=EventType.ORGANIZATION_SHIPMENT_DELIVERED,
                    actor_character_id=shipment.dispatched_by_character_id,
                    location_id=destination.location_id,occurred_at=occurred_at,
                    payload={"shipment_id":shipment.shipment_id,"organization_id":shipment.organization_id,
                             "received_stack_id":received.stack_id,"quantity":received.quantity}))
                results.append(delivered)
        return results

    def plan_inputs(self, organization_id, manager_id, facility_id,
                    recipe: ProductionRecipe, target_batches=1):
        """Compute unmet stock needs without silently accessing other organizations' inventories."""
        if type(target_batches) is not int or not 1<=target_batches<=1000:
            raise SupplyChainError("Target batch count must be between 1 and 1000.")
        with self.store._connect() as c:
            org=OrganizationEngine._org(c,organization_id)
            OrganizationEngine._manager(c,organization_id,manager_id)
            facility=self._facility(c,organization_id,facility_id)
            stock=[OrganizationResourceStack.model_validate_json(row["stack_json"])
                   for row in c.execute(
                     "SELECT stack_json FROM organization_resources WHERE organization_id=? AND location_id=?",
                     (organization_id,facility.location_id))]
            inbound=[OrganizationShipment.model_validate_json(row["shipment_json"])
                     for row in c.execute(
                        "SELECT shipment_json FROM organization_shipments WHERE organization_id=? AND status='in_transit'",
                        (organization_id,))]
            shortage=[]
            for requirement in recipe.inputs:
                needed=requirement.quantity*target_batches
                available=sum(max(0,s.quantity-self.enterprise._active_reservations(c,s.stack_id))
                    for s in stock if s.resource_type==requirement.resource_type and s.unit==requirement.unit)
                approaching=sum(s.quantity for s in inbound if s.destination_facility_id==facility_id
                    and s.resource_type==requirement.resource_type and s.unit==requirement.unit)
                shortage.append(InputShortage(resource_type=requirement.resource_type,unit=requirement.unit,
                    needed_quantity=needed,available_quantity=available,inbound_quantity=approaching,
                    shortage_quantity=max(0,needed-available-approaching)))
        return ProductionSupplyPlan(organization_id=organization_id,facility_id=facility_id,
            recipe_id=recipe.recipe_id,target_batches=target_batches,shortages=shortage,
            can_start_now=all(x.available_quantity>=x.needed_quantity for x in shortage))

    def procure_local(self, organization_id, manager_id, facility_id, recipe,
                      target_batches, occurred_at, idempotency_prefix):
        """Buy cheapest visible local offers only, respecting budget and idempotency."""
        if not idempotency_prefix or len(idempotency_prefix)>85:
            raise SupplyChainError("Invalid procurement idempotency prefix.")
        plan=self.plan_inputs(organization_id,manager_id,facility_id,recipe,target_batches)
        with self.store._connect() as c:
            org=OrganizationEngine._org(c,organization_id)
            facility=self._facility(c,organization_id,facility_id)
            actor=self._actor(c,org.world_id,manager_id)
            if actor.body.location_id!=facility.location_id:
                raise SupplyChainError("Procurement manager must be at receiving facility.")
            world=self._world(c,org.world_id)
            if world.simulation_time!=occurred_at:
                raise SupplyChainError("Procurement must use current virtual time.")
        purchases=[]
        for need in plan.shortages:
            remaining=need.shortage_quantity
            offers=sorted((o for o in self.enterprise.list_offers(org.world_id,facility.location_id)
                           if o.resource_type==need.resource_type and o.unit==need.unit
                           and o.seller_organization_id!=organization_id),
                          key=lambda offer:(offer.unit_price_minor,offer.offer_id))
            for offer in offers:
                if remaining<=0:
                    break
                budget=self.enterprise.cash_flow(organization_id).treasury_balance_minor
                affordable=budget//offer.unit_price_minor
                quantity=min(remaining,offer.remaining_quantity,affordable)
                if quantity<1:
                    continue
                key=f"supply:{idempotency_prefix}:{offer.offer_id}"
                purchase=self.enterprise.purchase(offer.offer_id,manager_id,quantity,occurred_at,
                    key,buyer_organization_id=organization_id,facility_id=facility_id)
                purchases.append(purchase)
                remaining-=quantity
        return purchases

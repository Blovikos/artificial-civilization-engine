"""Escrow-backed cross-organization freight, contractual deadlines and virtual delivery.

Every payment and inventory move commits in one SQLite IMMEDIATE transaction.
A seller proposes from its own stock; the buyer explicitly accepts and funds escrow;
an employed carrier worker physically present at origin dispatches over a known route.
"""
from contextlib import nullcontext
from datetime import timedelta

from app.domain.economy import EconomicAccount, EconomicAccountType
from app.domain.freight import FreightAgreement, FreightStatus
from app.domain.labor import EmploymentContract, EmploymentStatus
from app.domain.models import EventType, WorldEvent
from app.domain.organization import OrganizationResourceStack, OrganizationStatus
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.enterprise import EnterpriseEngine
from app.simulation.organizations import OrganizationEngine
from app.simulation.supply_chain import SupplyChainEngine


class FreightError(ValueError):
    """Agreement violates property, funds, knowledge or contractual rules."""


class FreightEngine:
    def __init__(self, store: SQLiteStore, enterprise: EnterpriseEngine):
        self.store = store
        self.enterprise = enterprise
        with store._connect() as c:
            c.execute("""CREATE TABLE IF NOT EXISTS freight_agreements(
                agreement_id TEXT PRIMARY KEY, world_id TEXT NOT NULL,
                seller_organization_id TEXT NOT NULL,
                buyer_organization_id TEXT NOT NULL,
                status TEXT NOT NULL, idempotency_key TEXT NOT NULL,
                agreement_json TEXT NOT NULL, UNIQUE(world_id,idempotency_key))""")
            c.execute("""CREATE INDEX IF NOT EXISTS idx_freight_status
                ON freight_agreements(world_id,status)""")
            c.execute("""CREATE INDEX IF NOT EXISTS idx_freight_seller
                ON freight_agreements(seller_organization_id,status)""")

    @staticmethod
    def _agreement(c, agreement_id):
        row=c.execute("SELECT agreement_json FROM freight_agreements WHERE agreement_id=?",
                      (agreement_id,)).fetchone()
        if row is None:
            raise FreightError("Freight agreement does not exist.")
        return FreightAgreement.model_validate_json(row["agreement_json"])

    @staticmethod
    def _save(c, agreement):
        c.execute("UPDATE freight_agreements SET status=?,agreement_json=? WHERE agreement_id=?",
                  (agreement.status.value,agreement.model_dump_json(),agreement.agreement_id))

    def get(self, agreement_id):
        with self.store._connect() as c:
            row=c.execute("SELECT agreement_json FROM freight_agreements WHERE agreement_id=?",
                          (agreement_id,)).fetchone()
        return FreightAgreement.model_validate_json(row["agreement_json"]) if row else None

    def list_agreements(self, world_id, org_id=None):
        with self.store._connect() as c:
            rows=c.execute("SELECT agreement_json FROM freight_agreements WHERE world_id=? ORDER BY rowid",
                           (world_id,)).fetchall()
        out=[FreightAgreement.model_validate_json(row["agreement_json"]) for row in rows]
        return [a for a in out if org_id in (
            a.seller_organization_id,a.buyer_organization_id,a.carrier_organization_id
        )] if org_id else out

    def _event(self, c, agreement, event_type, actor_id, at, extra=None):
        self.store._insert_event(c,WorldEvent(
            world_id=agreement.world_id,event_type=event_type,
            actor_character_id=actor_id,occurred_at=at,
            payload={"agreement_id":agreement.agreement_id,
                     "status":agreement.status.value,**(extra or {})}))

    @staticmethod
    def _known_route(world, actor, route):
        if not isinstance(route,list) or len(route)<2 or len(route)>len(world.locations):
            raise FreightError("Freight route must be a finite known path.")
        if len(set(route))!=len(route):
            raise FreightError("Freight route cannot repeat locations.")
        for origin,dest in zip(route,route[1:]):
            if origin not in world.locations or dest not in world.locations:
                raise FreightError("Freight route contains unknown locations.")
            if dest not in actor.known_exits.get(origin,()):
                raise FreightError("Actor has not learned the freight route.")
            if dest not in world.locations[origin].properties.get("exits",[]):
                raise FreightError("Freight route is not physically traversable.")

    @staticmethod
    def _clock(c,world_id,at):
        world=SupplyChainEngine._world(c,world_id)
        if world.simulation_time!=at:
            raise FreightError("Agreement operation must use authoritative virtual time.")
        return world

    def offer(self, seller_id, seller_manager_id, buyer_id, carrier_id,
              source_facility_id, destination_facility_id, stack_id, quantity,
              goods_price_minor, freight_fee_minor, route, at,
              acceptance_deadline, dispatch_deadline, idempotency_key):
        if type(quantity) is not int or quantity<=0 or type(goods_price_minor) is not int or goods_price_minor<=0:
            raise FreightError("Goods quantity and price must be positive integers.")
        if type(freight_fee_minor) is not int or freight_fee_minor<0:
            raise FreightError("Freight fee must be a nonnegative integer.")
        if not idempotency_key or len(idempotency_key)>180:
            raise FreightError("Freight requires a valid idempotency key.")
        if len({seller_id,buyer_id,carrier_id})!=3:
            raise FreightError("Freight seller, buyer and carrier must be distinct organizations.")
        with self.store._connect() as c:
            c.execute("BEGIN IMMEDIATE")
            seller=OrganizationEngine._org(c,seller_id)
            OrganizationEngine._manager(c,seller_id,seller_manager_id)
            old=c.execute("SELECT agreement_json FROM freight_agreements WHERE world_id=? AND idempotency_key=?",
                          (seller.world_id,idempotency_key)).fetchone()
            if old:
                agreement=FreightAgreement.model_validate_json(old["agreement_json"])
                if (agreement.seller_organization_id,agreement.buyer_organization_id,
                    agreement.carrier_organization_id,agreement.source_facility_id,
                    agreement.destination_facility_id,agreement.stack_id,agreement.quantity,
                    agreement.goods_price_minor,agreement.freight_fee_minor,agreement.route,
                    agreement.acceptance_deadline,agreement.dispatch_deadline)!=(
                    seller_id,buyer_id,carrier_id,source_facility_id,destination_facility_id,
                    stack_id,quantity,goods_price_minor,freight_fee_minor,route,
                    acceptance_deadline,dispatch_deadline):
                    raise FreightError("Freight idempotency key reused with different terms.")
                return agreement
            buyer=OrganizationEngine._org(c,buyer_id)
            carrier=OrganizationEngine._org(c,carrier_id)
            if (seller.status!=OrganizationStatus.ACTIVE or
                buyer.status!=OrganizationStatus.ACTIVE or
                carrier.status!=OrganizationStatus.ACTIVE):
                raise FreightError("All freight participants must be active.")
            if seller.world_id!=buyer.world_id or seller.world_id!=carrier.world_id:
                raise FreightError("Freight participants must share a world.")
            if seller.currency!=buyer.currency or seller.currency!=carrier.currency:
                raise FreightError("Freight accounts must use the same currency.")
            world=self._clock(c,seller.world_id,at)
            source=SupplyChainEngine._facility(c,seller_id,source_facility_id)
            dest=SupplyChainEngine._facility(c,buyer_id,destination_facility_id)
            if not isinstance(route,list) or len(route)<2:
                raise FreightError("Freight route needs at least two locations.")
            if source.location_id==dest.location_id or route[0]!=source.location_id or route[-1]!=dest.location_id:
                raise FreightError("Freight destinations must be remote and match route endpoints.")
            manager=SupplyChainEngine._actor(c,seller.world_id,seller_manager_id)
            if manager.body.location_id!=source.location_id:
                raise FreightError("Seller manager must be at the origin facility.")
            self._known_route(world,manager,route)
            stack=self.enterprise._stack(c,stack_id)
            if stack.organization_id!=seller_id or stack.location_id!=source.location_id:
                raise FreightError("Seller does not own stock at origin.")
            if stack.quantity-self.enterprise._active_reservations(c,stack_id)<quantity:
                raise FreightError("Insufficient unreserved freight stock.")
            agreement=FreightAgreement(
                world_id=seller.world_id,seller_organization_id=seller_id,
                buyer_organization_id=buyer_id,carrier_organization_id=carrier_id,
                source_facility_id=source_facility_id,
                destination_facility_id=destination_facility_id,stack_id=stack_id,
                resource_type=stack.resource_type,name=stack.name,unit=stack.unit,
                quantity=quantity,goods_price_minor=goods_price_minor,
                freight_fee_minor=freight_fee_minor,route=route,created_at=at,
                acceptance_deadline=acceptance_deadline,dispatch_deadline=dispatch_deadline,
                idempotency_key=idempotency_key,
            )
            c.execute("INSERT INTO freight_agreements VALUES(?,?,?,?,?,?,?)",
                      (agreement.agreement_id,seller.world_id,seller_id,buyer_id,
                       agreement.status.value,idempotency_key,agreement.model_dump_json()))
            self._event(c,agreement,EventType.FREIGHT_OFFERED,seller_manager_id,at)
            return agreement

    def accept(self, agreement_id, buyer_manager_id, at):
        with self.store._connect() as c:
            c.execute("BEGIN IMMEDIATE")
            a=self._agreement(c,agreement_id)
            OrganizationEngine._manager(c,a.buyer_organization_id,buyer_manager_id)
            if a.status==FreightStatus.FUNDED:
                return a
            if a.status!=FreightStatus.OFFERED:
                raise FreightError("Only offered freight can be accepted.")
            self._clock(c,a.world_id,at)
            if at>a.acceptance_deadline:
                raise FreightError("Freight acceptance deadline has passed.")
            buyer=OrganizationEngine._org(c,a.buyer_organization_id)
            seller=OrganizationEngine._org(c,a.seller_organization_id)
            carrier=OrganizationEngine._org(c,a.carrier_organization_id)
            if any(o.status!=OrganizationStatus.ACTIVE for o in (buyer,seller,carrier)):
                raise FreightError("All freight parties must remain active.")
            dest=SupplyChainEngine._facility(c,a.buyer_organization_id,a.destination_facility_id)
            manager=SupplyChainEngine._actor(c,a.world_id,buyer_manager_id)
            if manager.body.location_id!=dest.location_id:
                raise FreightError("Buyer manager must accept at destination facility.")
            escrow=EconomicAccount(world_id=a.world_id,account_type=EconomicAccountType.SYSTEM,
                owner_id=f"freight-escrow:{a.agreement_id}",currency=buyer.currency,
                balance_minor=0,allow_overdraft=True,created_at=at)
            c.execute("INSERT INTO economic_accounts VALUES(?,?,?,?,?,?,?,?)",
                      (escrow.account_id,a.world_id,escrow.account_type.value,
                       escrow.owner_id,escrow.currency,0,1,escrow.model_dump_json()))
            self.enterprise._settle(c,a.world_id,buyer.treasury_account_id,escrow.account_id,
                a.total_minor,"freight_escrow",f"freight-fund:{a.agreement_id}",at,a.agreement_id)
            changed=a.model_copy(update={"status":FreightStatus.FUNDED,
                                          "escrow_account_id":escrow.account_id,
                                          "accepted_at":at})
            self._save(c,changed)
            self._event(c,changed,EventType.FREIGHT_FUNDED,buyer_manager_id,at,
                        {"escrow_minor":a.total_minor})
            return changed

    def dispatch(self, agreement_id, driver_id, at):
        with self.store._connect() as c:
            c.execute("BEGIN IMMEDIATE")
            a=self._agreement(c,agreement_id)
            if a.status==FreightStatus.IN_TRANSIT and a.driver_character_id==driver_id:
                return a
            if a.status!=FreightStatus.FUNDED:
                raise FreightError("Only funded freight can be dispatched.")
            world=self._clock(c,a.world_id,at)
            if at>a.dispatch_deadline:
                raise FreightError("Freight dispatch deadline has passed.")
            source=SupplyChainEngine._facility(c,a.seller_organization_id,a.source_facility_id)
            SupplyChainEngine._facility(c,a.buyer_organization_id,a.destination_facility_id)
            driver=SupplyChainEngine._actor(c,a.world_id,driver_id)
            if driver.body.location_id!=source.location_id:
                raise FreightError("Carrier driver must be present at the origin.")
            self._known_route(world,driver,a.route)
            employment_rows=c.execute(
                "SELECT contract_json FROM employment_contracts WHERE world_id=? AND worker_character_id=? AND status='active'",
                (a.world_id,driver_id)).fetchall()
            eligible=any(
                (contract:=EmploymentContract.model_validate_json(row["contract_json"])).employer_organization_id==a.carrier_organization_id
                and contract.status==EmploymentStatus.ACTIVE and contract.location_id==source.location_id
                for row in employment_rows
            )
            if not eligible:
                raise FreightError("Carrier driver requires active carrier employment at origin.")
            # An assigned worker must still be a current member of the carrier.
            OrganizationEngine._member(c,a.carrier_organization_id,driver_id)
            row=c.execute("SELECT stack_json FROM organization_resources WHERE stack_id=?",(a.stack_id,)).fetchone()
            if row is None:
                raise FreightError("Reserved seller stock disappeared.")
            stock=OrganizationResourceStack.model_validate_json(row["stack_json"])
            if stock.organization_id!=a.seller_organization_id or stock.location_id!=source.location_id:
                raise FreightError("Reserved stock changed owner or location.")
            # The agreement reserves its own quantity; do not consume the other reservations.
            reserved=self.enterprise._active_reservations(c,a.stack_id)
            if stock.quantity<a.quantity or stock.quantity-a.quantity<reserved-a.quantity:
                raise FreightError("Insufficient committed freight stock.")
            left=stock.quantity-a.quantity
            if left:
                copy=stock.model_copy(update={"quantity":left,"updated_at":at})
                c.execute("UPDATE organization_resources SET quantity=?,stack_json=? WHERE stack_id=?",
                          (left,copy.model_dump_json(),stock.stack_id))
            else:
                c.execute("DELETE FROM organization_resources WHERE stack_id=?",(stock.stack_id,))
            per_edge=world.properties.get("shipment_seconds_per_edge",3600)
            if type(per_edge) is not int or not 1<=per_edge<=30*86400:
                raise FreightError("Invalid freight transit duration.")
            changed=a.model_copy(update={"status":FreightStatus.IN_TRANSIT,
                "driver_character_id":driver_id,"dispatched_at":at,
                "arrives_at":at+timedelta(seconds=(len(a.route)-1)*per_edge)})
            self._save(c,changed)
            self._event(c,changed,EventType.FREIGHT_DISPATCHED,driver_id,at,
                        {"arrives_at":changed.arrives_at.isoformat(),"quantity":a.quantity})
            return changed

    def cancel(self, agreement_id, seller_manager_id, at):
        with self.store._connect() as c:
            c.execute("BEGIN IMMEDIATE")
            a=self._agreement(c,agreement_id)
            OrganizationEngine._manager(c,a.seller_organization_id,seller_manager_id)
            if a.status!=FreightStatus.OFFERED:
                raise FreightError("Only unaccepted offers can be withdrawn.")
            self._clock(c,a.world_id,at)
            changed=a.model_copy(update={"status":FreightStatus.CANCELLED,"cancelled_at":at})
            self._save(c,changed)
            self._event(c,changed,EventType.FREIGHT_CANCELLED,seller_manager_id,at)
            return changed

    def _assert_escrow(self,c,agreement):
        escrow=self.enterprise._account(c,agreement.escrow_account_id)
        if escrow.account_type!=EconomicAccountType.SYSTEM or escrow.owner_id!=f"freight-escrow:{agreement.agreement_id}" or escrow.balance_minor!=agreement.total_minor:
            raise FreightError("Contract escrow has an invalid balance or owner.")

    def advance_world(self,world_id,at, *, _connection=None):
        """Enforce deadlines and settle due receipts without creating wealth or goods."""
        delivered=[]
        with (self.store._connect() if _connection is None
              else nullcontext(_connection)) as c:
            if _connection is None:
                c.execute("BEGIN IMMEDIATE")
            world=SupplyChainEngine._world(c,world_id)
            if at>world.simulation_time:
                raise FreightError("Freight cannot advance ahead of the world clock.")
            rows=c.execute("SELECT agreement_json FROM freight_agreements WHERE world_id=? ORDER BY agreement_id",
                           (world_id,)).fetchall()
            for row in rows:
                a=FreightAgreement.model_validate_json(row["agreement_json"])
                if a.status==FreightStatus.OFFERED and at>a.acceptance_deadline:
                    changed=a.model_copy(update={"status":FreightStatus.CANCELLED,"cancelled_at":at})
                    self._save(c,changed)
                    self._event(c,changed,EventType.FREIGHT_CANCELLED,None,at,
                                {"reason":"acceptance_deadline"})
                elif a.status==FreightStatus.FUNDED and at>a.dispatch_deadline:
                    buyer=OrganizationEngine._org(c,a.buyer_organization_id)
                    self._assert_escrow(c,a)
                    self.enterprise._settle(c,world_id,a.escrow_account_id,buyer.treasury_account_id,
                        a.total_minor,"freight_refund",f"freight-refund:{a.agreement_id}",at,a.agreement_id)
                    changed=a.model_copy(update={"status":FreightStatus.DEFAULTED,"defaulted_at":at})
                    self._save(c,changed)
                    self._event(c,changed,EventType.FREIGHT_DEFAULTED,None,at,
                                {"refunded_minor":a.total_minor})
                elif a.status==FreightStatus.IN_TRANSIT and a.arrives_at<=at:
                    try:
                        destination=SupplyChainEngine._facility(c,a.buyer_organization_id,a.destination_facility_id)
                    except ValueError:
                        continue
                    received=OrganizationResourceStack(world_id=world_id,
                        organization_id=a.buyer_organization_id,location_id=destination.location_id,
                        resource_type=a.resource_type,name=a.name,unit=a.unit,quantity=a.quantity,
                        created_at=at,updated_at=at)
                    c.execute("INSERT INTO organization_resources VALUES(?,?,?,?,?,?,?)",
                        (received.stack_id,world_id,a.buyer_organization_id,destination.location_id,
                         received.resource_type,received.quantity,received.model_dump_json()))
                    seller=OrganizationEngine._org(c,a.seller_organization_id)
                    carrier=OrganizationEngine._org(c,a.carrier_organization_id)
                    self._assert_escrow(c,a)
                    self.enterprise._settle(c,world_id,a.escrow_account_id,seller.treasury_account_id,
                        a.goods_price_minor,"freight_goods",f"freight-goods:{a.agreement_id}",at,a.agreement_id)
                    if a.freight_fee_minor:
                        self.enterprise._settle(c,world_id,a.escrow_account_id,carrier.treasury_account_id,
                            a.freight_fee_minor,"freight_service",f"freight-carrier:{a.agreement_id}",at,a.agreement_id)
                    changed=a.model_copy(update={"status":FreightStatus.DELIVERED,
                        "completed_at":at,"received_stack_id":received.stack_id})
                    self._save(c,changed)
                    self._event(c,changed,EventType.FREIGHT_DELIVERED,a.driver_character_id,at,
                        {"receipt_stack_id":received.stack_id,
                         "seller_payment_minor":a.goods_price_minor,
                         "carrier_payment_minor":a.freight_fee_minor})
                    delivered.append(changed)
        return delivered

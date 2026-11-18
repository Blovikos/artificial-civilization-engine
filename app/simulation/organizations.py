"""Transactional organization lifecycle and labor-driven production."""
from datetime import datetime, timezone
from uuid import uuid4
from app.domain.economy import EconomicAccount, EconomicAccountType
from app.domain.models import EventType, WorldEvent, WorldState, CharacterState
from app.domain.organization import (
 Organization, OrganizationStatus, OrganizationRole, OrganizationMembership,
 OrganizationFacility, OrganizationResourceStack, OrganizationProductionOrder,
 OrganizationProductionStatus, OrganizationLaborContribution,
)
from app.domain.production import ProductionRecipe
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.production_starter import (
    install_production_starter_schema, insert_production_starter_in_transaction,
    load_production_starter_in_transaction, verify_production_starter_in_transaction,
    ProductionStarterProvenanceError,
)

class OrganizationError(ValueError):
    """An organization operation violates domain rules."""

class OrganizationEngine:
    """Organization treasury, membership, facilities, stock and labor-gated production."""
    def __init__(self, store: SQLiteStore):
        self.store=store
        with store._connect() as c:
            c.execute("""CREATE TABLE IF NOT EXISTS organizations(
             organization_id TEXT PRIMARY KEY,world_id TEXT NOT NULL,status TEXT NOT NULL,organization_json TEXT NOT NULL)""")
            c.execute("""CREATE TABLE IF NOT EXISTS organization_memberships(
             membership_id TEXT PRIMARY KEY,world_id TEXT NOT NULL,organization_id TEXT NOT NULL,
             character_id TEXT NOT NULL,left_at TEXT,membership_json TEXT NOT NULL)""")
            c.execute("""CREATE TABLE IF NOT EXISTS organization_facilities(
             facility_id TEXT PRIMARY KEY,world_id TEXT NOT NULL,organization_id TEXT NOT NULL,
             location_id TEXT NOT NULL,active INTEGER NOT NULL,facility_json TEXT NOT NULL)""")
            c.execute("""CREATE TABLE IF NOT EXISTS organization_resources(
             stack_id TEXT PRIMARY KEY,world_id TEXT NOT NULL,organization_id TEXT NOT NULL,
             location_id TEXT NOT NULL,resource_type TEXT NOT NULL,quantity INTEGER NOT NULL CHECK(quantity>0),
             stack_json TEXT NOT NULL)""")
            c.execute("""CREATE INDEX IF NOT EXISTS idx_org_resources_local
             ON organization_resources(world_id,organization_id,location_id,resource_type)""")
            c.execute("""CREATE TABLE IF NOT EXISTS organization_production_orders(
             order_id TEXT PRIMARY KEY,world_id TEXT NOT NULL,organization_id TEXT NOT NULL,status TEXT NOT NULL,
             facility_id TEXT NOT NULL,idempotency_key TEXT NOT NULL,order_json TEXT NOT NULL,
             UNIQUE(world_id,idempotency_key))""")
            # Additive v1 record: existing orders remain unbound, never guessed from events.
            install_production_starter_schema(c)
            c.execute("""CREATE TABLE IF NOT EXISTS organization_production_reservations(
             order_id TEXT NOT NULL,stack_id TEXT NOT NULL,quantity INTEGER NOT NULL CHECK(quantity>0),
             PRIMARY KEY(order_id,stack_id))""")
            c.execute("""CREATE TABLE IF NOT EXISTS organization_labor_contributions(
             contribution_id TEXT PRIMARY KEY,world_id TEXT NOT NULL,order_id TEXT NOT NULL,
             idempotency_key TEXT NOT NULL,contribution_json TEXT NOT NULL,UNIQUE(world_id,idempotency_key))""")
            from app.simulation.economic_reservations import install_cash_claim_guards, install_stock_claim_guards
            if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='economic_accounts'").fetchone():
                install_cash_claim_guards(c)
                install_stock_claim_guards(c,"organization")
            c.execute("""CREATE TABLE IF NOT EXISTS organization_production_costs(
                order_id TEXT PRIMARY KEY,world_id TEXT NOT NULL,organization_id TEXT NOT NULL,
                output_stack_id TEXT NOT NULL UNIQUE,material_cost_minor INTEGER,
                labor_cost_minor INTEGER,
                CHECK(material_cost_minor IS NULL OR material_cost_minor>=0),
                CHECK(labor_cost_minor IS NULL OR labor_cost_minor>=0))""")

    @staticmethod
    def _org(c, oid):
        r=c.execute("SELECT organization_json FROM organizations WHERE organization_id=?",(oid,)).fetchone()
        if not r: raise OrganizationError("Organization does not exist.")
        return Organization.model_validate_json(r["organization_json"])

    @staticmethod
    def _member(c, oid, cid):
        r=c.execute("SELECT membership_json FROM organization_memberships WHERE organization_id=? AND character_id=? AND left_at IS NULL",(oid,cid)).fetchone()
        if not r: raise OrganizationError("Character is not an active organization member.")
        return OrganizationMembership.model_validate_json(r["membership_json"])

    @classmethod
    def _manager(cls,c,oid,cid):
        m=cls._member(c,oid,cid)
        if m.role not in {OrganizationRole.FOUNDER,OrganizationRole.MANAGER}:
            raise OrganizationError("Only founders and managers may perform this operation.")
        return m

    def create_organization(self,world_id,founder_character_id,name,currency,description="",occurred_at=None):
        at=occurred_at or datetime.now(timezone.utc)
        with self.store._connect() as c:
            c.execute("BEGIN IMMEDIATE")
            if not c.execute("SELECT 1 FROM world_snapshots WHERE world_id=?",(world_id,)).fetchone() or not c.execute(
             "SELECT 1 FROM character_snapshots WHERE world_id=? AND character_id=?",(world_id,founder_character_id)).fetchone():
                raise OrganizationError("Founder and world must be persisted first.")
            oid=str(uuid4())
            account=EconomicAccount(world_id=world_id,account_type=EconomicAccountType.ORGANIZATION,
             owner_id=oid,currency=currency,balance_minor=0)
            org=Organization(organization_id=oid,world_id=world_id,name=name,description=description,
             currency=currency,treasury_account_id=account.account_id,founded_at=at)
            member=OrganizationMembership(world_id=world_id,organization_id=oid,
             character_id=founder_character_id,role=OrganizationRole.FOUNDER,joined_at=at)
            c.execute("INSERT INTO economic_accounts VALUES(?,?,?,?,?,?,?,?)",
             (account.account_id,world_id,account.account_type.value,oid,currency,0,0,account.model_dump_json()))
            c.execute("INSERT INTO organizations VALUES(?,?,?,?)",(oid,world_id,org.status.value,org.model_dump_json()))
            c.execute("INSERT INTO organization_memberships VALUES(?,?,?,?,?,?)",
             (member.membership_id,world_id,oid,founder_character_id,None,member.model_dump_json()))
            self.store._insert_event(c,WorldEvent(world_id=world_id,event_type=EventType.ORGANIZATION_CREATED,
             occurred_at=at,actor_character_id=founder_character_id,
             payload={"organization_id":oid,"name":name,"treasury_account_id":account.account_id,"currency":currency}))
            return org

    def get_organization(self,oid):
        with self.store._connect() as c:
            r=c.execute("SELECT organization_json FROM organizations WHERE organization_id=?",(oid,)).fetchone()
        return None if not r else Organization.model_validate_json(r["organization_json"])

    def add_member(self,oid,actor_id,new_id,role=OrganizationRole.WORKER,occurred_at=None):
        at=occurred_at or datetime.now(timezone.utc)
        if role==OrganizationRole.FOUNDER: raise OrganizationError("Founder role is assigned only at creation.")
        with self.store._connect() as c:
            c.execute("BEGIN IMMEDIATE"); org=self._org(c,oid); self._manager(c,oid,actor_id)
            if org.status!=OrganizationStatus.ACTIVE: raise OrganizationError("Organization is not active.")
            if not c.execute("SELECT 1 FROM character_snapshots WHERE world_id=? AND character_id=?",(org.world_id,new_id)).fetchone():
                raise OrganizationError("New member must be persisted in the same world.")
            active=c.execute("SELECT 1 FROM organization_memberships WHERE organization_id=? AND character_id=? AND left_at IS NULL",(oid,new_id)).fetchone()
            if active: raise OrganizationError("Character is already an active member.")
            m=OrganizationMembership(world_id=org.world_id,organization_id=oid,character_id=new_id,role=role,joined_at=at)
            c.execute("INSERT INTO organization_memberships VALUES(?,?,?,?,?,?)",(m.membership_id,org.world_id,oid,new_id,None,m.model_dump_json()))
            self.store._insert_event(c,WorldEvent(world_id=org.world_id,event_type=EventType.ORGANIZATION_MEMBER_ADDED,
             occurred_at=at,actor_character_id=actor_id,payload={"organization_id":oid,"character_id":new_id,"role":role.value}))
            return m

    def list_members(self,oid,active_only=True):
        q="SELECT membership_json FROM organization_memberships WHERE organization_id=?"
        if active_only:q+=" AND left_at IS NULL"
        with self.store._connect() as c: rows=c.execute(q+" ORDER BY rowid",(oid,)).fetchall()
        return [OrganizationMembership.model_validate_json(r["membership_json"]) for r in rows]

    def remove_member(self,oid,actor_id,target_id,occurred_at=None):
        at=occurred_at or datetime.now(timezone.utc)
        with self.store._connect() as c:
            c.execute("BEGIN IMMEDIATE"); org=self._org(c,oid)
            actor=self._member(c,oid,actor_id); target=self._member(c,oid,target_id)
            if target.role==OrganizationRole.FOUNDER:
                raise OrganizationError("The founder cannot be removed.")
            if actor.role not in {OrganizationRole.FOUNDER,OrganizationRole.MANAGER} and actor_id!=target_id:
                raise OrganizationError("Only managers may remove another member.")
            changed=target.model_copy(update={"left_at":at})
            c.execute("UPDATE organization_memberships SET left_at=?,membership_json=? WHERE membership_id=?",
             (at.isoformat(),changed.model_dump_json(),target.membership_id))
            self.store._insert_event(c,WorldEvent(world_id=org.world_id,event_type=EventType.ORGANIZATION_MEMBER_REMOVED,
             occurred_at=at,actor_character_id=actor_id,
             payload={"organization_id":oid,"character_id":target_id}))
            return changed

    def register_facility(self,oid,actor_id,location_id,name,facility_type,parallel_order_capacity=1,properties=None,occurred_at=None):
        at=occurred_at or datetime.now(timezone.utc)
        with self.store._connect() as c:
            c.execute("BEGIN IMMEDIATE"); org=self._org(c,oid); self._manager(c,oid,actor_id)
            if org.status!=OrganizationStatus.ACTIVE: raise OrganizationError("Organization is not active.")
            wr=c.execute("SELECT state_json FROM world_snapshots WHERE world_id=?",(org.world_id,)).fetchone()
            world=WorldState.model_validate_json(wr["state_json"])
            if location_id not in world.locations: raise OrganizationError("Facility location does not exist.")
            f=OrganizationFacility(world_id=org.world_id,organization_id=oid,location_id=location_id,
             name=name,facility_type=facility_type,parallel_order_capacity=parallel_order_capacity,
             properties=properties or {},created_at=at)
            c.execute("INSERT INTO organization_facilities VALUES(?,?,?,?,?,?)",
             (f.facility_id,org.world_id,oid,location_id,1,f.model_dump_json()))
            self.store._insert_event(c,WorldEvent(world_id=org.world_id,event_type=EventType.ORGANIZATION_FACILITY_REGISTERED,
             occurred_at=at,actor_character_id=actor_id,location_id=location_id,
             payload={"organization_id":oid,"facility_id":f.facility_id,"facility_type":facility_type}))
            return f

    def issue_resource(self,oid,actor_id,facility_id,resource_type,name,quantity,unit,reason,occurred_at=None):
        at=occurred_at or datetime.now(timezone.utc)
        if not reason.strip(): raise OrganizationError("Provisioning requires an audit reason.")
        with self.store._connect() as c:
            c.execute("BEGIN IMMEDIATE"); org=self._org(c,oid); self._manager(c,oid,actor_id)
            r=c.execute("SELECT facility_json FROM organization_facilities WHERE facility_id=? AND organization_id=? AND active=1",(facility_id,oid)).fetchone()
            if not r: raise OrganizationError("Active organization facility does not exist.")
            f=OrganizationFacility.model_validate_json(r["facility_json"])
            s=OrganizationResourceStack(world_id=org.world_id,organization_id=oid,location_id=f.location_id,
             resource_type=resource_type,name=name,quantity=quantity,unit=unit,created_at=at,updated_at=at)
            c.execute("INSERT INTO organization_resources VALUES(?,?,?,?,?,?,?)",
             (s.stack_id,s.world_id,oid,s.location_id,s.resource_type,s.quantity,s.model_dump_json()))
            self.store._insert_event(c,WorldEvent(world_id=org.world_id,event_type=EventType.ORGANIZATION_RESOURCE_ISSUED,
             occurred_at=at,actor_character_id=actor_id,location_id=f.location_id,
             payload={"organization_id":oid,"facility_id":facility_id,"stack_id":s.stack_id,
              "resource_type":resource_type,"quantity":quantity,"unit":unit,"reason":reason}))
            return s

    def list_resources(self,oid,location_id=None):
        q="SELECT stack_json FROM organization_resources WHERE organization_id=?"; p=[oid]
        if location_id is not None:q+=" AND location_id=?";p.append(location_id)
        with self.store._connect() as c: rows=c.execute(q+" ORDER BY rowid",p).fetchall()
        return [OrganizationResourceStack.model_validate_json(r["stack_json"]) for r in rows]

    def start_production(self,oid,actor_id,facility_id,recipe:ProductionRecipe,required_labor_seconds=None,
                         required_skill=None,minimum_skill_level=0.0,idempotency_key="",occurred_at=None):
        at=occurred_at or datetime.now(timezone.utc)
        if not idempotency_key: raise OrganizationError("Production idempotency key is required.")
        with self.store._connect() as c:
            c.execute("BEGIN IMMEDIATE"); org=self._org(c,oid); self._manager(c,oid,actor_id)
            old=c.execute("SELECT * FROM organization_production_orders WHERE world_id=? AND idempotency_key=?",(org.world_id,idempotency_key)).fetchone()
            if old:
                o=OrganizationProductionOrder.model_validate_json(old["order_json"])
                if (o.order_id!=old["order_id"] or o.world_id!=old["world_id"]
                    or o.organization_id!=old["organization_id"] or o.facility_id!=old["facility_id"]
                    or o.idempotency_key!=old["idempotency_key"] or o.status.value!=old["status"]
                    or o.organization_id!=oid or o.facility_id!=facility_id or o.recipe!=recipe
                    or (required_labor_seconds is not None
                        and o.required_labor_seconds!=required_labor_seconds)
                    or o.required_skill!=required_skill
                    or o.minimum_skill_level!=minimum_skill_level
                    or (occurred_at is not None and o.started_at!=at)):
                    raise OrganizationError("Idempotency key reused for a different order.")
                binding=load_production_starter_in_transaction(
                    c,world_id=o.world_id,order_id=o.order_id)
                if binding is not None:
                    # Replays cannot reassign an already accepted manager.
                    if binding.starter_character_id!=actor_id:
                        raise OrganizationError("Production starter replay changed manager.")
                    verify_production_starter_in_transaction(
                        c,world_id=o.world_id,order_id=o.order_id)
                # Historical unbound order: return as before, but never certify
                # a starter or mint a retrospective fee entitlement.
                return o
            # Block only NEW orders. Existing work, payroll and fulfilment are
            # unaffected; the replay lookup above still returns old orders.
            # This runs inside the same BEGIN IMMEDIATE as order creation.
            from app.simulation.enterprise_production_continuity import ProductionContinuityEngine
            policy=ProductionContinuityEngine._status(c,org.world_id,oid,at)
            if not policy.new_orders_allowed:
                raise OrganizationError("New production blocked by own firm pause, credit default or inactive status.")
            fr=c.execute("SELECT facility_json FROM organization_facilities WHERE facility_id=? AND organization_id=? AND active=1",(facility_id,oid)).fetchone()
            if not fr: raise OrganizationError("Active facility does not exist.")
            f=OrganizationFacility.model_validate_json(fr["facility_json"])
            if recipe.required_facility_type and recipe.required_facility_type!=f.facility_type: raise OrganizationError("Facility type does not satisfy recipe.")
            n=c.execute("SELECT COUNT(*) AS n FROM organization_production_orders WHERE facility_id=? AND status='active'",(facility_id,)).fetchone()["n"]
            if n>=f.parallel_order_capacity: raise OrganizationError("Facility has no free production capacity.")
            reserves=[]
            for req in recipe.inputs:
                rows=c.execute("SELECT stack_id,stack_json FROM organization_resources WHERE organization_id=? AND location_id=? AND resource_type=? ORDER BY stack_id",(oid,f.location_id,req.resource_type)).fetchall()
                remaining=req.quantity
                for row in rows:
                    s=OrganizationResourceStack.model_validate_json(row["stack_json"])
                    if s.unit!=req.unit:continue
                    reserved=c.execute("SELECT COALESCE(SUM(quantity),0) n FROM organization_production_reservations WHERE stack_id=?",(s.stack_id,)).fetchone()["n"]
                    # Enterprise offers reserve the same stock as production orders.
                    offered=0
                    if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='enterprise_offers'").fetchone():
                        from app.domain.enterprise import EnterpriseOffer
                        offer_rows=c.execute(
                            "SELECT offer_json FROM enterprise_offers WHERE stack_id=? AND status='active'",
                            (s.stack_id,),
                        ).fetchall()
                        offered=sum(EnterpriseOffer.model_validate_json(row["offer_json"]).remaining_quantity
                                    for row in offer_rows)
                    freight=0
                    if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='freight_agreements'").fetchone():
                        from app.domain.freight import FreightAgreement
                        contracts=c.execute(
                            "SELECT agreement_json FROM freight_agreements WHERE status IN ('offered','funded')"
                        ).fetchall()
                        freight=sum(a.quantity for row in contracts
                            if (a:=FreightAgreement.model_validate_json(row["agreement_json"])).stack_id==s.stack_id)
                    action_held=0
                    if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='economic_action_materials_v1'").fetchone():
                        action_held=c.execute("""SELECT COALESCE(SUM(quantity),0) AS q FROM economic_action_materials_v1
                            WHERE world_id=? AND kind='organization' AND stack_id=? AND state='active'""",
                            (org.world_id,s.stack_id)).fetchone()["q"]
                    take=min(max(s.quantity-int(reserved)-offered-freight-int(action_held),0),remaining)
                    if take:reserves.append((s.stack_id,take));remaining-=take
                    if not remaining:break
                if remaining:raise OrganizationError("Insufficient unreserved organization stock: "+req.resource_type)
            o=OrganizationProductionOrder(world_id=org.world_id,organization_id=oid,facility_id=facility_id,
             recipe=recipe,required_labor_seconds=required_labor_seconds or recipe.duration_seconds,
             required_skill=required_skill,minimum_skill_level=minimum_skill_level,started_at=at,updated_at=at,
             idempotency_key=idempotency_key)
            c.execute("INSERT INTO organization_production_orders VALUES(?,?,?,?,?,?,?)",
             (o.order_id,o.world_id,oid,o.status.value,facility_id,idempotency_key,o.model_dump_json()))
            c.executemany("INSERT INTO organization_production_reservations VALUES(?,?,?)",
             [(o.order_id,sid,q) for sid,q in reserves])
            start_event=WorldEvent(world_id=org.world_id,event_type=EventType.ORGANIZATION_PRODUCTION_STARTED,
             occurred_at=at,actor_character_id=actor_id,location_id=f.location_id,
             payload={"organization_id":oid,"order_id":o.order_id,"recipe_id":recipe.recipe_id,
              "required_labor_seconds":o.required_labor_seconds,"reserved_inputs":[{"stack_id":sid,"quantity":q} for sid,q in reserves]})
            self.store._insert_event(c,start_event)
            # Same BEGIN IMMEDIATE: neither order, event nor binding can survive
            # alone if insertion fails. Never reconstruct this from event JSON.
            insert_production_starter_in_transaction(
                c,order=o,starter_character_id=actor_id,event=start_event)
            return o

    def get_order(self,order_id):
        with self.store._connect() as c:r=c.execute("SELECT order_json FROM organization_production_orders WHERE order_id=?",(order_id,)).fetchone()
        return None if not r else OrganizationProductionOrder.model_validate_json(r["order_json"])

    def list_orders(self,oid):
        with self.store._connect() as c:rows=c.execute("SELECT order_json FROM organization_production_orders WHERE organization_id=? ORDER BY rowid",(oid,)).fetchall()
        return [OrganizationProductionOrder.model_validate_json(r["order_json"]) for r in rows]

    def contribute_labor(self,order_id,character_id,duration_seconds,occurred_at,idempotency_key):
        with self.store._connect() as c:
            c.execute("BEGIN IMMEDIATE")
            return self.contribute_labor_in_transaction(c,order_id,character_id,duration_seconds,occurred_at,idempotency_key)

    def contribute_labor_in_transaction(self,c,order_id,character_id,duration_seconds,occurred_at,idempotency_key,
                                        paid_wage_minor=None):
        """Credit production; optional paid wage requires actual linked work record.

        The calling store persists the current payroll attribution later in this
        same transaction. Earlier attributions are already authoritative SQL.
        Direct manual contributions lack wage provenance, never imply free labor.
        """
        if paid_wage_minor is not None and (type(paid_wage_minor) is not int or paid_wage_minor<0):
            raise OrganizationError("Paid wage attribution must be a nonnegative integer.")
        if isinstance(duration_seconds,bool) or not isinstance(duration_seconds,int) or not 0<duration_seconds<=86400:
            raise OrganizationError("Labor duration must be between 1 second and 24 hours.")
        if not idempotency_key:
            raise OrganizationError("Labor idempotency key is required.")
        old=c.execute("SELECT contribution_json FROM organization_labor_contributions WHERE order_id=? AND idempotency_key=?",(order_id,idempotency_key)).fetchone()
        if old:
            contribution=OrganizationLaborContribution.model_validate_json(old["contribution_json"])
            return OrganizationProductionOrder.model_validate_json(c.execute("SELECT order_json FROM organization_production_orders WHERE order_id=?", (order_id,)).fetchone()["order_json"]), contribution
        r=c.execute("SELECT order_json FROM organization_production_orders WHERE order_id=?",(order_id,)).fetchone()
        if not r:raise OrganizationError("Production order does not exist.")
        o=OrganizationProductionOrder.model_validate_json(r["order_json"])
        if o.status!=OrganizationProductionStatus.ACTIVE:raise OrganizationError("Production order is not active.")
        self._member(c,o.organization_id,character_id)
        fr=c.execute("SELECT facility_json FROM organization_facilities WHERE facility_id=? AND active=1",(o.facility_id,)).fetchone()
        if not fr:raise OrganizationError("Production facility is inactive.")
        f=OrganizationFacility.model_validate_json(fr["facility_json"])
        cr=c.execute("SELECT state_json FROM character_snapshots WHERE world_id=? AND character_id=?",(o.world_id,character_id)).fetchone()
        if not cr:raise OrganizationError("Worker is not persisted in this world.")
        worker=CharacterState.model_validate_json(cr["state_json"])
        if worker.body.location_id!=f.location_id:raise OrganizationError("Worker must be physically present at the facility.")
        skill=1.0
        if o.required_skill:
            skill=float(worker.skills.get(o.required_skill,0.0))
            if skill<o.minimum_skill_level:raise OrganizationError("Worker does not meet the required skill level.")
        credited=min(max(1,int(duration_seconds*(0.5+skill))),o.required_labor_seconds-o.completed_labor_seconds)
        contribution=OrganizationLaborContribution(world_id=o.world_id,organization_id=o.organization_id,
         order_id=order_id,character_id=character_id,duration_seconds=duration_seconds,
         credited_labor_seconds=credited,occurred_at=occurred_at,idempotency_key=idempotency_key)
        total=o.completed_labor_seconds+credited;done=total==o.required_labor_seconds
        changed=OrganizationProductionOrder.model_validate({**o.model_dump(mode="python"),
         "completed_labor_seconds":total,"updated_at":occurred_at,
         "status":OrganizationProductionStatus.COMPLETED if done else OrganizationProductionStatus.ACTIVE,
         "completed_at":occurred_at if done else None})
        c.execute("UPDATE organization_production_orders SET status=?,order_json=? WHERE order_id=?",(changed.status.value,changed.model_dump_json(),order_id))
        c.execute("INSERT INTO organization_labor_contributions VALUES(?,?,?,?,?)",
         (contribution.contribution_id,o.world_id,order_id,idempotency_key,contribution.model_dump_json()))
        self.store._insert_event(c,WorldEvent(world_id=o.world_id,event_type=EventType.ORGANIZATION_LABOR_CONTRIBUTED,
         occurred_at=occurred_at,actor_character_id=character_id,location_id=f.location_id,
         payload={"organization_id":o.organization_id,"order_id":order_id,"duration_seconds":duration_seconds,
          "credited_labor_seconds":credited,"completed_labor_seconds":total,"required_labor_seconds":o.required_labor_seconds}))
        if done:
            # Every contribution (including this one) must be attributable to
            # actual payroll before the order can have known direct labor cost.
            attributed=c.execute("""SELECT contribution_id,paid_minor
                FROM production_payroll_attributions WHERE order_id=?""",(order_id,)).fetchall()
            all_contributions=c.execute("""SELECT contribution_id FROM organization_labor_contributions
                WHERE order_id=?""",(order_id,)).fetchall()
            linked={r["contribution_id"] for r in attributed}
            labor_known=(paid_wage_minor is not None and
                len(all_contributions)==len(linked)+1 and
                all(r["contribution_id"] in linked or
                    r["contribution_id"]==contribution.contribution_id for r in all_contributions))
            labor_cost=sum(int(r["paid_minor"]) for r in attributed)+(
                paid_wage_minor if paid_wage_minor is not None else 0)
            rows=c.execute("SELECT stack_id,quantity FROM organization_production_reservations WHERE order_id=?",(order_id,)).fetchall()
            output_cost=0
            cost_known=True
            for res in rows:
                sr=c.execute("SELECT stack_json FROM organization_resources WHERE stack_id=?",(res["stack_id"],)).fetchone()
                if not sr:raise OrganizationError("Reserved organization stock disappeared.")
                s=OrganizationResourceStack.model_validate_json(sr["stack_json"]);left=s.quantity-int(res["quantity"])
                if left<0:raise OrganizationError("Reserved organization stock is insufficient.")
                # Split integer valuation without creating or destroying cost units.
                consumed_cost=(s.inventory_cost_minor*int(res["quantity"])//s.quantity
                    if left else s.inventory_cost_minor) if s.inventory_cost_minor is not None else None
                if consumed_cost is None:
                    cost_known=False
                else:
                    output_cost+=consumed_cost
                if left:
                    changed_stack=s.model_copy(update={"quantity":left,"updated_at":occurred_at,
                        "inventory_cost_minor":(s.inventory_cost_minor-consumed_cost
                            if consumed_cost is not None else None)})
                    c.execute("UPDATE organization_resources SET quantity=?,stack_json=? WHERE stack_id=?",(left,changed_stack.model_dump_json(),s.stack_id))
                else:c.execute("DELETE FROM organization_resources WHERE stack_id=?",(s.stack_id,))
            c.execute("DELETE FROM organization_production_reservations WHERE order_id=?",(order_id,))
            out=OrganizationResourceStack(world_id=o.world_id,organization_id=o.organization_id,
             location_id=f.location_id,resource_type=o.recipe.output_resource_type,name=o.recipe.output_name,
             quantity=o.recipe.output_quantity,unit=o.recipe.output_unit,
             inventory_cost_minor=output_cost+labor_cost if cost_known and labor_known else None,
             created_at=occurred_at,updated_at=occurred_at)
            c.execute("INSERT INTO organization_resources VALUES(?,?,?,?,?,?,?)",
             (out.stack_id,out.world_id,out.organization_id,out.location_id,out.resource_type,out.quantity,out.model_dump_json()))
            c.execute("""INSERT INTO organization_production_costs
                (order_id,world_id,organization_id,output_stack_id,material_cost_minor,labor_cost_minor)
                VALUES(?,?,?,?,?,?)""",
                (order_id,o.world_id,o.organization_id,out.stack_id,
                 output_cost if cost_known else None,labor_cost if labor_known else None))
            self.store._insert_event(c,WorldEvent(world_id=o.world_id,event_type=EventType.ORGANIZATION_PRODUCTION_COMPLETED,
             occurred_at=occurred_at,actor_character_id=character_id,location_id=f.location_id,
             payload={"organization_id":o.organization_id,"order_id":order_id,"output_stack_id":out.stack_id,
              "resource_type":out.resource_type,"quantity":out.quantity,"unit":out.unit}))
        return changed,contribution

    def cancel_production(self,order_id,actor_id,occurred_at):
        with self.store._connect() as c:
            c.execute("BEGIN IMMEDIATE");r=c.execute("SELECT order_json FROM organization_production_orders WHERE order_id=?",(order_id,)).fetchone()
            if not r:raise OrganizationError("Production order does not exist.")
            o=OrganizationProductionOrder.model_validate_json(r["order_json"]);self._manager(c,o.organization_id,actor_id)
            if o.status!=OrganizationProductionStatus.ACTIVE:raise OrganizationError("Only active orders can be cancelled.")
            changed=o.model_copy(update={"status":OrganizationProductionStatus.CANCELLED,"cancelled_at":occurred_at,"updated_at":occurred_at})
            c.execute("UPDATE organization_production_orders SET status=?,order_json=? WHERE order_id=?",(changed.status.value,changed.model_dump_json(),order_id))
            c.execute("DELETE FROM organization_production_reservations WHERE order_id=?",(order_id,))
            self.store._insert_event(c,WorldEvent(world_id=o.world_id,event_type=EventType.ORGANIZATION_PRODUCTION_CANCELLED,
             occurred_at=occurred_at,actor_character_id=actor_id,payload={"organization_id":o.organization_id,"order_id":order_id}))
            return changed

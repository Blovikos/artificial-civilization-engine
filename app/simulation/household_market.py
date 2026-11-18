"""Public local household demand and real, paid enterprise fulfillment.

Residents publish a *public* daily quantity/price limit but not wallet data.
Actual sales are always committed by EnterpriseEngine.purchase, whose existing
transaction enforces location, wallet funds, offer reservation and stock.
This experimental demand is explicitly scripted and non-LLM, not autonomous
household cognition or physical food consumption.
"""
from dataclasses import dataclass

from app.domain.enterprise import EnterpriseOffer
from app.domain.inventory import ResourceStack
from app.domain.models import CharacterState, EventType, WorldEvent
from app.simulation.needs import NeedsEngine
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.enterprise import EnterpriseEngine, EnterpriseError


def paid_flour_stack_for_owner(connection, world_id: str, buyer_id: str, location_id: str) -> ResourceStack | None:
    """Look up real paid, local, carried flour; shared by immediate and timed eating."""
    if not connection.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='enterprise_purchases'").fetchone():
        return None
    if not connection.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='resource_stacks'").fetchone():
        return None
    from app.domain.enterprise import EnterprisePurchase
    paid_ids={
        purchase.received_stack_id for row in connection.execute(
            "SELECT purchase_json FROM enterprise_purchases WHERE world_id=?", (world_id,))
        if (purchase:=EnterprisePurchase.model_validate_json(row['purchase_json'])).buyer_character_id==buyer_id
        and purchase.buyer_organization_id is None
    }
    for row in connection.execute("""SELECT stack_json FROM resource_stacks
        WHERE world_id=? AND owner_character_id=? AND location_id=?
        AND resource_type='flour' ORDER BY stack_id""",(world_id,buyer_id,location_id)):
        stack=ResourceStack.model_validate_json(row['stack_json'])
        if stack.stack_id in paid_ids and stack.quantity>=1 and stack.unit=='units' and stack.is_carried:
            return stack
    return None


@dataclass(frozen=True)
class DemandOutcome:
    fulfilled: int = 0
    units: int = 0
    spent_minor: int = 0
    unfulfilled: int = 0


class HouseholdDemandMarket:
    def __init__(self, store: SQLiteStore, *, offer_order=None):
        self.store=store
        self.offer_order=offer_order
        with store._connect() as c:
            c.execute("""CREATE TABLE IF NOT EXISTS household_food_consumption(
                world_id TEXT NOT NULL,buyer_character_id TEXT NOT NULL,
                local_day INTEGER NOT NULL,resource_type TEXT NOT NULL,
                quantity INTEGER NOT NULL CHECK(quantity=1),
                PRIMARY KEY(world_id,buyer_character_id,local_day))""")
            c.execute("""CREATE TABLE IF NOT EXISTS household_demand_notices(
                notice_id TEXT PRIMARY KEY,
                world_id TEXT NOT NULL,
                buyer_character_id TEXT NOT NULL,
                location_id TEXT NOT NULL,
                resource_type TEXT NOT NULL,
                max_price_minor INTEGER NOT NULL CHECK(max_price_minor>0),
                units_per_day INTEGER NOT NULL CHECK(units_per_day>0),
                currency TEXT NOT NULL
            )""")
            c.execute("""CREATE TABLE IF NOT EXISTS household_demand_fulfillment(
                notice_id TEXT NOT NULL,
                local_day INTEGER NOT NULL,
                purchase_id TEXT NOT NULL,
                PRIMARY KEY(notice_id,local_day)
            )""")

    def advance_buyer_needs(self, world_id: str, day: int, at,
                            *, already_elapsed_seconds: int = 0,
                            resident_ids: tuple[str, ...] | None = None) -> int:
        """Apply ordinary unmet daily hunger exactly once.

        Historical demand-notice scenarios retain their old buyer selector.
        Paired H6/H12 research may provide the COMPLETE authoritative resident
        cohort so invitation eligibility cannot select who experiences time.
        The needs rate and actual virtual-time accounting are unchanged.
        """
        if type(day) is not int or day<0:
            raise ValueError("Day must be nonnegative.")
        if type(already_elapsed_seconds) is not int or not 0<=already_elapsed_seconds<=86400:
            raise ValueError("Already elapsed physical time must be between 0 and one day.")
        with self.store._connect() as c:
            c.execute("""CREATE TABLE IF NOT EXISTS household_daily_needs(
                world_id TEXT NOT NULL,buyer_character_id TEXT NOT NULL,
                local_day INTEGER NOT NULL,
                PRIMARY KEY(world_id,buyer_character_id,local_day)
            )""")
            c.execute("BEGIN IMMEDIATE")
            if resident_ids is None:
                buyers=c.execute("""SELECT DISTINCT buyer_character_id
                    FROM household_demand_notices WHERE world_id=? ORDER BY buyer_character_id""",
                    (world_id,)).fetchall()
            else:
                persisted_ids = tuple(row["character_id"] for row in c.execute(
                    """SELECT character_id FROM character_snapshots
                       WHERE world_id=? ORDER BY character_id""", (world_id,),
                ))
                if (not persisted_ids or not isinstance(resident_ids, tuple)
                        or len(resident_ids) != len(persisted_ids)
                        or tuple(sorted(resident_ids)) != persisted_ids):
                    raise ValueError("Daily needs require the complete persisted world population.")
                buyers = [{"buyer_character_id": cid} for cid in persisted_ids]
            updated=0
            for row in buyers:
                cid=row["buyer_character_id"]
                if c.execute("""SELECT 1 FROM household_daily_needs WHERE
                    world_id=? AND buyer_character_id=? AND local_day=?""",
                    (world_id,cid,day)).fetchone():
                    continue
                saved=c.execute("""SELECT state_json FROM character_snapshots
                    WHERE world_id=? AND character_id=?""",(world_id,cid)).fetchone()
                if saved is None:
                    continue
                actor=CharacterState.model_validate_json(saved["state_json"])
                # No hidden sleep or drinking is invented here. Keep the
                # unrelated energy/thirst systems under their own action
                # policies while advancing hunger in this food-only scenario.
                # The SimulationEngine already advanced physiology during the
                # actor's causal sleep actions. Apply only the unmodeled
                # remainder of this virtual day, avoiding double hunger.
                daily_hunger=((86400-already_elapsed_seconds)/3600
                    *NeedsEngine().rates.hunger_per_hour)
                actor.body.hunger=min(1.0,actor.body.hunger+daily_hunger)
                c.execute("UPDATE character_snapshots SET state_json=? WHERE world_id=? AND character_id=?",
                          (actor.model_dump_json(),world_id,cid))
                c.execute("INSERT INTO household_daily_needs VALUES(?,?,?)",(world_id,cid,day))
                self.store._insert_event(c,WorldEvent(
                    world_id=world_id,event_type=EventType.ACTIVITY_COMPLETED,
                    actor_character_id=cid,occurred_at=at,
                    location_id=actor.body.location_id,
                    payload={"activity_type":"daily_hunger_elapsed",
                             "elapsed_seconds":86400,"local_day":day}))
                updated+=1
            return updated

    def consume_owned_flour(self, world_id: str, buyer_id: str, day: int, at) -> bool:
        """Eat one *purchased and personally owned* flour unit, atomically.

        No unowned public food object and no other person's inventory is used.
        Idempotent across process restart; owner remains at their actual locale.
        """
        if type(day) is not int or day<0:
            raise ValueError("Day must be nonnegative.")
        with self.store._connect() as c:
            c.execute("""CREATE TABLE IF NOT EXISTS household_food_consumption(
                world_id TEXT NOT NULL,buyer_character_id TEXT NOT NULL,
                local_day INTEGER NOT NULL,resource_type TEXT NOT NULL,
                quantity INTEGER NOT NULL CHECK(quantity=1),
                PRIMARY KEY(world_id,buyer_character_id,local_day)
            )""")
            c.execute("BEGIN IMMEDIATE")
            if c.execute("""SELECT 1 FROM household_food_consumption
                WHERE world_id=? AND buyer_character_id=? AND local_day=?""",
                (world_id,buyer_id,day)).fetchone():
                return False
            row=c.execute("""SELECT state_json FROM character_snapshots
                WHERE world_id=? AND character_id=?""",(world_id,buyer_id)).fetchone()
            if row is None:
                raise ValueError("Consumer must exist in the world.")
            actor=CharacterState.model_validate_json(row["state_json"])
            if actor.body.hunger<0.40:
                return False
            stack=paid_flour_stack_for_owner(c,world_id,buyer_id,actor.body.location_id)
            if stack is not None:
                if stack.quantity==1:
                    c.execute("DELETE FROM resource_stacks WHERE stack_id=?",(stack.stack_id,))
                else:
                    changed=stack.model_copy(update={"quantity":stack.quantity-1,"updated_at":at})
                    c.execute("UPDATE resource_stacks SET quantity=?,stack_json=? WHERE stack_id=?",
                              (changed.quantity,changed.model_dump_json(),stack.stack_id))
                actor.body.hunger=max(0.0,actor.body.hunger-0.55)
                c.execute("UPDATE character_snapshots SET state_json=? WHERE world_id=? AND character_id=?",
                          (actor.model_dump_json(),world_id,buyer_id))
                c.execute("INSERT INTO household_food_consumption VALUES(?,?,?,?,?)",
                          (world_id,buyer_id,day,"flour",1))
                self.store._insert_event(c,WorldEvent(
                    world_id=world_id,event_type=EventType.ACTION_EXECUTED,
                    actor_character_id=buyer_id,occurred_at=at,
                    location_id=actor.body.location_id,
                    payload={"action_type":"eat_owned_flour","stack_id":stack.stack_id,
                             "quantity":1,"hunger_relief":0.55}))
                return True
            return False

    def consumed_by_type(self, world_id: str) -> dict[str,int]:
        with self.store._connect() as c:
            if not c.execute("""SELECT 1 FROM sqlite_master
                WHERE type='table' AND name='household_food_consumption'""").fetchone():
                return {}
            rows=c.execute("""SELECT resource_type,SUM(quantity) AS n
                FROM household_food_consumption WHERE world_id=?
                GROUP BY resource_type""",(world_id,)).fetchall()
        return {f"{x['resource_type']}:units":int(x["n"]) for x in rows}

    def post_notice(self, *, world_id: str, buyer_id: str,
                    location_id: str, resource_type: str,
                    max_price_minor: int, units_per_day: int = 1,
                    currency: str = "RUB") -> None:
        if (not world_id or not buyer_id or not location_id or not resource_type
                or type(max_price_minor) is not int or max_price_minor<=0
                or type(units_per_day) is not int or units_per_day<=0):
            raise ValueError("Public local demand requires valid quantity, price and person.")
        if currency!="RUB":
            raise ValueError("This experimental market is RUB-only.")
        with self.store._connect() as c:
            c.execute("BEGIN IMMEDIATE")
            person=c.execute("SELECT state_json FROM character_snapshots WHERE world_id=? AND character_id=?",
                             (world_id,buyer_id)).fetchone()
            if not person:
                raise ValueError("Notice owner must exist in the same world.")
            from app.domain.models import CharacterState
            actor=CharacterState.model_validate_json(person["state_json"])
            if actor.body.location_id!=location_id:
                raise ValueError("Buyer must personally reside at public demand location.")
            wallet=c.execute("""SELECT 1 FROM economic_accounts WHERE world_id=? AND
                account_type='character' AND owner_id=? AND currency=?""",
                (world_id,buyer_id,currency)).fetchone()
            if not wallet:
                raise ValueError("Buyer must already own a payment wallet.")
            c.execute("""INSERT INTO household_demand_notices VALUES(?,?,?,?,?,?,?,?)""",
                (f"household:{world_id}:{buyer_id}:{resource_type}",world_id,
                 buyer_id,location_id,resource_type,max_price_minor,units_per_day,currency))

    @staticmethod
    def visible_local(c, world_id: str, location_id: str) -> list[dict]:
        # Aggregate buyers' *public* notices by type/price. Do not leak names,
        # personal savings, memories or remote village demand.
        return [
            {"resource_type":x["resource_type"],
             "max_unit_price_minor":int(x["max_price_minor"]),
             "desired_units_per_day":int(x["units"])}
            for x in c.execute("""SELECT resource_type,max_price_minor,
                SUM(units_per_day) AS units FROM household_demand_notices
                WHERE world_id=? AND location_id=?
                GROUP BY resource_type,max_price_minor
                ORDER BY resource_type,max_price_minor""",(world_id,location_id))
        ]

    def fill_day(self, world_id: str, local_day: int, at) -> DemandOutcome:
        if type(local_day) is not int or local_day<0:
            raise ValueError("Local day must be nonnegative.")
        market=EnterpriseEngine(self.store)
        with self.store._connect() as c:
            notices=c.execute("""SELECT * FROM household_demand_notices
                WHERE world_id=? ORDER BY buyer_character_id,notice_id""",(world_id,)).fetchall()
        fulfilled=units=spent=unfulfilled=0
        for notice in notices:
            with self.store._connect() as c:
                previous=c.execute("""SELECT purchase_id FROM household_demand_fulfillment
                    WHERE notice_id=? AND local_day=?""",(notice["notice_id"],local_day)).fetchone()
                actor=c.execute("""SELECT state_json FROM character_snapshots
                    WHERE world_id=? AND character_id=?""",(world_id,notice["buyer_character_id"])).fetchone()
                wallet=c.execute("""SELECT balance_minor FROM economic_accounts WHERE
                    world_id=? AND account_type='character' AND owner_id=? AND currency=?""",
                    (world_id,notice["buyer_character_id"],notice["currency"])).fetchone()
            from app.domain.models import CharacterState
            if previous:
                continue
            if not actor or not wallet or CharacterState.model_validate_json(actor["state_json"]).body.location_id!=notice["location_id"]:
                unfulfilled+=1
                continue
            offers=market.list_offers(world_id,notice["location_id"],active_only=True)
            available=[o for o in offers
                 if o.resource_type==notice["resource_type"]
                 and o.currency==notice["currency"]
                 and o.unit_price_minor<=notice["max_price_minor"]
                 and o.remaining_quantity>0]
            eligible=(self.offer_order(available) if self.offer_order is not None
                      else sorted(available,key=lambda o:(o.unit_price_minor,o.offer_id)))
            sold=False
            for offer in eligible:
                quantity=min(notice["units_per_day"],offer.remaining_quantity,
                             wallet["balance_minor"]//offer.unit_price_minor)
                if quantity<1:
                    continue
                try:
                    purchase=market.purchase(offer.offer_id,notice["buyer_character_id"],
                        quantity,at,
                        idempotency_key=f"household-demand:{notice['notice_id']}:{local_day}")
                except EnterpriseError:
                    # A stale offer is not a license to bypass stock or payment checks.
                    continue
                with self.store._connect() as c:
                    c.execute("BEGIN IMMEDIATE")
                    c.execute("""INSERT INTO household_demand_fulfillment VALUES(?,?,?)""",
                        (notice["notice_id"],local_day,purchase.purchase_id))
                fulfilled+=1
                units+=purchase.quantity
                spent+=purchase.amount_minor
                sold=True
                break
            if not sold:
                unfulfilled+=1
        return DemandOutcome(fulfilled=fulfilled,units=units,
                             spent_minor=spent,unfulfilled=unfulfilled)

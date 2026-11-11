"""Public local household demand and real, paid enterprise fulfillment.

Residents publish a *public* daily quantity/price limit but not wallet data.
Actual sales are always committed by EnterpriseEngine.purchase, whose existing
transaction enforces location, wallet funds, offer reservation and stock.
This experimental demand is explicitly scripted and non-LLM, not autonomous
household cognition or physical food consumption.
"""
from dataclasses import dataclass

from app.domain.enterprise import EnterpriseOffer
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.enterprise import EnterpriseEngine, EnterpriseError


@dataclass(frozen=True)
class DemandOutcome:
    fulfilled: int = 0
    units: int = 0
    spent_minor: int = 0
    unfulfilled: int = 0


class HouseholdDemandMarket:
    def __init__(self, store: SQLiteStore):
        self.store=store
        with store._connect() as c:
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
            eligible=sorted(
                (o for o in offers
                 if o.resource_type==notice["resource_type"]
                 and o.currency==notice["currency"]
                 and o.unit_price_minor<=notice["max_price_minor"]
                 and o.remaining_quantity>0),
                key=lambda o:(o.unit_price_minor,o.offer_id))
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

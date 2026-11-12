"""Actor-private household purchase and nutrition decisions over local offers.

The policy is replaceable. It cannot read other wallets, private cognition or
distant prices. Authoritative market/consumption services execute every choice.
"""
from __future__ import annotations
from uuid import uuid5, NAMESPACE_URL
from app.domain.models import ActionProposal, WorldState
from app.simulation.engine import SimulationEngine
from typing import Literal, Protocol
from pydantic import BaseModel, ConfigDict, Field

from app.domain.enterprise import EnterpriseOffer
from app.domain.inventory import ResourceStack
from app.domain.models import CharacterState
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.enterprise import EnterpriseEngine, EnterpriseError
from app.simulation.household_market import HouseholdDemandMarket, DemandOutcome


class HouseholdRequest(BaseModel):
    model_config=ConfigDict(extra="forbid")
    character_id: str
    location_id: str
    day: int
    hunger: float = Field(ge=0,le=1)
    wallet_minor: int = Field(ge=0)
    owned_paid_flour: int = Field(ge=0)
    offers: list[EnterpriseOffer]


class HouseholdChoice(BaseModel):
    model_config=ConfigDict(extra="forbid")
    action: Literal["buy","eat","no_action"]
    offer_id: str | None = None
    reason: str = Field(default="",max_length=200)


class HouseholdProvider(Protocol):
    def decide(self,request: HouseholdRequest) -> HouseholdChoice: ...


class NeedsBasedHouseholdProvider:
    """Simple individual food choice: hunger, owned food, affordable local offers."""
    def decide(self,request: HouseholdRequest) -> HouseholdChoice:
        if request.hunger<0.4:
            return HouseholdChoice(action="no_action",reason="Not hungry.")
        if request.owned_paid_flour>0:
            return HouseholdChoice(action="eat",reason="Eat personally purchased food.")
        affordable=sorted((o for o in request.offers
            if o.resource_type=="flour" and o.unit=="units"
            and o.remaining_quantity>0 and o.unit_price_minor<=request.wallet_minor),
            key=lambda o:(o.unit_price_minor,o.offer_id))
        if affordable:
            return HouseholdChoice(action="buy",offer_id=affordable[0].offer_id,
                reason="Choose affordable local food.")
        return HouseholdChoice(action="no_action",reason="No affordable local food.")


class AutonomousHouseholdScheduler:
    def __init__(self,store: SQLiteStore,provider: HouseholdProvider | None=None):
        self.store=store
        self.provider=provider or NeedsBasedHouseholdProvider()
        self.market=EnterpriseEngine(store)
        self.households=HouseholdDemandMarket(store)
        self.engine=SimulationEngine(store)
        with store._connect() as c:
            c.execute("""CREATE TABLE IF NOT EXISTS household_morning_paid_meals (
                world_id TEXT NOT NULL,character_id TEXT NOT NULL,local_day INTEGER NOT NULL,
                result TEXT NOT NULL,PRIMARY KEY(world_id,character_id,local_day))""")
            c.execute("""CREATE TABLE IF NOT EXISTS household_choice_outcomes (
                world_id TEXT NOT NULL,character_id TEXT NOT NULL,local_day INTEGER NOT NULL,
                status TEXT NOT NULL,offer_id TEXT,
                PRIMARY KEY(world_id,character_id,local_day))""")

    def _request(self,world_id,character_id,day):
        with self.store._connect() as c:
            row=c.execute("""SELECT state_json FROM character_snapshots
                WHERE world_id=? AND character_id=?""",(world_id,character_id)).fetchone()
            if row is None:
                raise ValueError("Household actor does not exist.")
            actor=CharacterState.model_validate_json(row["state_json"])
            wallets=c.execute("""SELECT balance_minor FROM economic_accounts
                WHERE world_id=? AND account_type='character' AND owner_id=?
                  AND currency='RUB'""",(world_id,character_id)).fetchall()
            balance=sum(int(w["balance_minor"]) for w in wallets)
            stacks=c.execute("""SELECT stack_json FROM resource_stacks
                WHERE world_id=? AND owner_character_id=? AND location_id=?
                  AND resource_type='flour'""",
                (world_id,character_id,actor.body.location_id)).fetchall()
            purchases=c.execute("""SELECT purchase_json FROM enterprise_purchases
                WHERE world_id=?""",(world_id,)).fetchall()
        from app.domain.enterprise import EnterprisePurchase
        paid_ids={purchase.received_stack_id for row in purchases
            if (purchase:=EnterprisePurchase.model_validate_json(row["purchase_json"])).buyer_character_id==character_id
            and purchase.buyer_organization_id is None}
        owned=sum(stack.quantity for row in stacks
            if (stack:=ResourceStack.model_validate_json(row["stack_json"])).stack_id in paid_ids
            and stack.is_carried and stack.unit=="units")
        offers=self.market.list_offers(world_id,actor.body.location_id,active_only=True)
        return HouseholdRequest(character_id=character_id,location_id=actor.body.location_id,
            day=day,hunger=actor.body.hunger,wallet_minor=balance,
            owned_paid_flour=owned,offers=[o for o in offers if o.resource_type=="flour"])

    def run_morning_paid_meals(self,world_id: str,day: int,at,buyers: list[str],*,
                               world: WorldState | None=None) -> int:
        """Private, voluntary consumption of already purchased local food.

        This cannot buy, create, gift or move food. Provenance and debit are
        checked by the existing atomic HouseholdDemandMarket authority.
        """
        if type(day) is not int or day<0 or len(buyers)!=len(set(buyers)):
            raise ValueError('Invalid private morning meal participants.')
        if world is not None and world.world_id!=world_id:
            raise ValueError('Timed food world mismatch.')
        eaten=0
        for cid in sorted(buyers):
            with self.store._connect() as c:
                done=c.execute('''SELECT 1 FROM household_morning_paid_meals
                    WHERE world_id=? AND character_id=? AND local_day=?''',
                    (world_id,cid,day)).fetchone()
            if done:
                continue
            request=self._request(world_id,cid,day)
            choice=HouseholdChoice.model_validate(self.provider.decide(request))
            consumed=False
            if request.owned_paid_flour>0 and choice.action=='eat':
                if world is None:
                    consumed=self.households.consume_owned_flour(world_id,cid,day,at)
                else:
                    actor=self.store.load_character(cid)
                    with self.store._connect() as c:
                        ids=[row['character_id'] for row in c.execute('''SELECT character_id
                            FROM character_snapshots WHERE world_id=? ORDER BY character_id''',
                            (world_id,)).fetchall()]
                    everyone=[self.store.load_character(person_id) for person_id in ids]
                    action_id=str(uuid5(NAMESPACE_URL,
                        f'ace:paid-food:{world_id}:{cid}:{day}'))
                    previously_committed=self.store.get_action_result(action_id)
                    if previously_committed is not None:
                        consumed=False
                        # An earlier successful action must never count as a
                        # second newly eaten meal during a checkpoint replay.
                        continue_result='ate' if previously_committed.accepted else 'rejected'
                    else:
                        continue_result=None
                    if previously_committed is None:
                        result=self.engine.step(world,actor,proposal=ActionProposal(
                        action_id=action_id,
                        world_id=world_id,actor_character_id=cid,
                        action_type='eat_owned_flour',parameters={'local_day':day},
                        rationale='Individually chose verified owned paid food.',
                        proposed_at=world.simulation_time),world_characters=everyone)
                        consumed=bool(result.result.accepted)
                    elif continue_result=='ate':
                        consumed=False
                eaten+=int(consumed)
            with self.store._connect() as c:
                c.execute('BEGIN IMMEDIATE')
                c.execute('''INSERT OR IGNORE INTO household_morning_paid_meals
                    VALUES(?,?,?,?)''',(world_id,cid,day,
                    'ate' if consumed else 'declined'))
        return eaten

    def run_day(self,world_id: str,day: int,at,buyers: list[str],*,
                retain_paid_food: bool=False) -> DemandOutcome:
        if type(day) is not int or day<0 or len(buyers)!=len(set(buyers)):
            raise ValueError("Invalid household decision day or duplicated participants.")
        if type(retain_paid_food) is not bool:
            raise ValueError('Paid-food retention must be a boolean.')
        bought=units=spent=unfilled=0
        for cid in sorted(buyers):
            with self.store._connect() as c:
                prior=c.execute("""SELECT 1 FROM household_choice_outcomes
                    WHERE world_id=? AND character_id=? AND local_day=?""",
                    (world_id,cid,day)).fetchone()
            if prior:
                continue
            request=self._request(world_id,cid,day)
            decision=HouseholdChoice.model_validate(self.provider.decide(request))
            result="declined"
            used_offer=None
            if decision.action=="buy":
                offer=next((o for o in request.offers
                    if o.offer_id==decision.offer_id and
                    o.location_id==request.location_id and
                    o.unit_price_minor<=request.wallet_minor),None)
                if offer is None:
                    result="invalid_offer"
                else:
                    try:
                        purchase=self.market.purchase(offer.offer_id,cid,1,at,
                            f"household-choice:{world_id}:{cid}:{day}")
                        used_offer=offer.offer_id
                        bought+=1
                        units+=purchase.quantity
                        spent+=purchase.amount_minor
                        result="bought"
                        # A second, private individual choice after acquiring food.
                        revised=self._request(world_id,cid,day)
                        eat_choice=HouseholdChoice.model_validate(self.provider.decide(revised))
                        if not retain_paid_food and eat_choice.action=="eat":
                            self.households.consume_owned_flour(world_id,cid,day,at)
                    except EnterpriseError:
                        result="rejected"
            elif decision.action=="eat":
                if retain_paid_food:
                    result="saved_for_morning"
                elif self.households.consume_owned_flour(world_id,cid,day,at):
                    result="ate"
                else:
                    result="no_food"
            if result not in ("bought","ate"):
                unfilled+=1
            with self.store._connect() as c:
                c.execute("BEGIN IMMEDIATE")
                c.execute("""INSERT INTO household_choice_outcomes VALUES(?,?,?,?,?)""",
                    (world_id,cid,day,result,used_offer))
        return DemandOutcome(fulfilled=bought,units=units,spent_minor=spent,unfulfilled=unfilled)

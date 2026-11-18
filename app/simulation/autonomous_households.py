"""Actor-private household purchase and nutrition decisions over local offers.

The policy is replaceable. It cannot read other wallets, private cognition or
distant prices. Authoritative market/consumption services execute every choice.
"""
from __future__ import annotations
from uuid import uuid5, NAMESPACE_URL
from app.domain.models import ActionProposal, WorldState
from app.simulation.engine import SimulationEngine
from typing import Callable, Literal, Protocol
from pydantic import BaseModel, ConfigDict, Field

from app.domain.enterprise import EnterpriseOffer
from app.domain.inventory import ResourceStack
from app.domain.models import CharacterState
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.enterprise import EnterpriseEngine, EnterpriseError
from app.simulation.household_market import HouseholdDemandMarket, DemandOutcome
from app.simulation.resident_experience import FoodAccessExperience


class HouseholdRequest(BaseModel):
    model_config=ConfigDict(extra="forbid")
    character_id: str
    location_id: str
    day: int
    hunger: float = Field(ge=0,le=1)
    wallet_minor: int = Field(ge=0)
    owned_paid_flour: int = Field(ge=0)
    opportunity: Literal["purchase", "meal"] = "purchase"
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

    def __init__(self, offer_order=None):
        self.offer_order = offer_order

    def decide(self,request: HouseholdRequest) -> HouseholdChoice:
        if request.hunger<0.4:
            return HouseholdChoice(action="no_action",reason="Not hungry.")
        if request.owned_paid_flour>0:
            return HouseholdChoice(action="eat",reason="Eat personally purchased food.")
        eligible=[o for o in request.offers
            if o.resource_type=="flour" and o.unit=="units"
            and o.remaining_quantity>0 and o.unit_price_minor<=request.wallet_minor]
        affordable=(self.offer_order(eligible) if self.offer_order is not None
                    else sorted(eligible,key=lambda o:(o.unit_price_minor,o.offer_id)))
        if affordable:
            return HouseholdChoice(action="buy",offer_id=affordable[0].offer_id,
                reason="Choose affordable local food.")
        return HouseholdChoice(action="no_action",reason="No affordable local food.")


class FoodReservePlanningProvider:
    """Actor-private forward food reserve with a strictly bounded cash budget.

    Only the individual's hunger, carried verified food, current local offers and
    own wallet enter the decision. No guaranteed earnings or remote stock.
    There is at most one real market purchase per local daily opportunity.
    """

    def __init__(self, reserve_days: int = 2, minimum_cash_minor: int = 0,
                 *, offer_order=None):
        if type(reserve_days) is not int or not 1 <= reserve_days <= 3:
            raise ValueError("Food reserve days must be an integer from 1 to 3.")
        if type(minimum_cash_minor) is not int or minimum_cash_minor < 0:
            raise ValueError("Protected household cash must be nonnegative.")
        self.reserve_days = reserve_days
        self.minimum_cash_minor = minimum_cash_minor
        self.offer_order = offer_order

    def decide(self, request: HouseholdRequest) -> HouseholdChoice:
        # Real meals are always a separate private decision. A shopping
        # opportunity may never silently consume retained paid stock.
        if request.opportunity == "meal":
            if request.hunger >= 0.4 and request.owned_paid_flour:
                return HouseholdChoice(action="eat", reason="Consume own paid provision.")
            return HouseholdChoice(action="no_action", reason="No current meal needed.")

        if request.owned_paid_flour >= self.reserve_days:
            return HouseholdChoice(action="no_action", reason="Personal food reserve is full.")
        eligible=[offer for offer in request.offers
            if offer.resource_type=="flour" and offer.unit=="units"
            and offer.location_id==request.location_id
            and offer.remaining_quantity>0
            and offer.unit_price_minor+self.minimum_cash_minor<=request.wallet_minor]
        offers=(self.offer_order(eligible) if self.offer_order is not None
                else sorted(eligible,key=lambda offer:(offer.unit_price_minor,offer.offer_id)))
        if not offers:
            return HouseholdChoice(action="no_action",
                reason="No affordable local food after protecting own money.")
        return HouseholdChoice(action="buy",offer_id=offers[0].offer_id,
            reason="Build a finite food reserve for future bodily needs.")


class AutonomousHouseholdScheduler:
    def __init__(self,store: SQLiteStore,provider: HouseholdProvider | None=None, *,
                 food_access_experience: FoodAccessExperience | None = None,
                 offer_order=None):
        if food_access_experience is not None and provider is not None:
            raise ValueError("Food access experience requires the default household policy.")
        self.food_access_experience = food_access_experience
        self.experience_reserve = (
            FoodReservePlanningProvider(2, offer_order=offer_order)
            if food_access_experience is not None else None
        )
        self.store=store
        self.provider=provider or NeedsBasedHouseholdProvider(offer_order=offer_order)
        self.market=EnterpriseEngine(store)
        self.households=HouseholdDemandMarket(store, offer_order=offer_order)
        self.engine=SimulationEngine(store)
        with store._connect() as c:
            c.execute("""CREATE TABLE IF NOT EXISTS household_morning_paid_meals (
                world_id TEXT NOT NULL,character_id TEXT NOT NULL,local_day INTEGER NOT NULL,
                result TEXT NOT NULL,PRIMARY KEY(world_id,character_id,local_day))""")
            c.execute("""CREATE TABLE IF NOT EXISTS household_afternoon_paid_meals (
                world_id TEXT NOT NULL,character_id TEXT NOT NULL,local_day INTEGER NOT NULL,
                status TEXT NOT NULL,PRIMARY KEY(world_id,character_id,local_day))""")
            c.execute("""CREATE TABLE IF NOT EXISTS household_choice_outcomes (
                world_id TEXT NOT NULL,character_id TEXT NOT NULL,local_day INTEGER NOT NULL,
                status TEXT NOT NULL,offer_id TEXT,
                PRIMARY KEY(world_id,character_id,local_day))""")

    def _request(self,world_id,character_id,day,*,opportunity="purchase"):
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
            owned_paid_flour=owned,opportunity=opportunity,offers=[o for o in offers if o.resource_type=="flour"])

    def run_prework_paid_market(self,world_id: str,day: int,at,
                                buyers: list[str], *,
                                observe: Callable[[str], None] | None = None) -> DemandOutcome:
        """Voluntary real purchase from existing stock in an early market window.

        This shares the day's single-purchase checkpoint and idempotency key
        with normal afternoon shopping: the actor cannot buy twice on one day.
        A rejected or declined proposal leaves afternoon agency open.
        The food is eaten only via the existing authoritative morning meal.
        """
        if type(day) is not int or day<0 or len(buyers)!=len(set(buyers)):
            raise ValueError("Invalid prework market day or duplicate residents.")
        record = observe if observe is not None else lambda outcome: None
        bought=units=spent=0
        for cid in sorted(buyers):
            key=f"household-choice:{world_id}:{cid}:{day}"
            with self.store._connect() as c:
                old=c.execute("""SELECT 1 FROM household_choice_outcomes
                    WHERE world_id=? AND character_id=? AND local_day=?""",
                    (world_id,cid,day)).fetchone()
                prior=c.execute("""SELECT purchase_json FROM enterprise_purchases
                    WHERE world_id=? AND idempotency_key=?""",
                    (world_id,key)).fetchone()
            if old:
                record("already_checkpointed")
                continue
            if prior:
                # Crash may follow a committed purchase but precede the
                # observational checkpoint. Never buy or charge again.
                from app.domain.enterprise import EnterprisePurchase
                purchase=EnterprisePurchase.model_validate_json(prior["purchase_json"])
                if purchase.buyer_character_id!=cid or purchase.buyer_organization_id is not None:
                    raise ValueError("Private market replay has wrong buyer.")
                with self.store._connect() as c:
                    c.execute("BEGIN IMMEDIATE")
                    c.execute("""INSERT OR IGNORE INTO household_choice_outcomes
                        VALUES(?,?,?,?,?)""",(world_id,cid,day,"bought",purchase.offer_id))
                record("recovered_purchase")
                continue
            request=self._request(world_id,cid,day)
            experience = self.food_access_experience
            reserve_learned = experience is not None and experience.expects_shortage(
                world_id, cid, request.location_id, day,
            )
            provider = self.experience_reserve if reserve_learned else self.provider
            private_reserve = callable(getattr(provider, "allows_early_purchase", None)) and (
                provider.allows_early_purchase(request)
            )
            if isinstance(provider, FoodReservePlanningProvider):
                if request.owned_paid_flour >= provider.reserve_days:
                    record("food_reserve_full")
                    continue
            elif not private_reserve:
                if request.hunger < 0.4:
                    record("not_hungry")
                    continue
                if request.owned_paid_flour > 0:
                    record("already_owned_paid_food")
                    continue
            # Do not spend a model call or log a fabricated refusal when
            # the individual's true local view contains no affordable food.
            local=tuple(o for o in request.offers
                if o.location_id==request.location_id
                and o.resource_type=="flour" and o.unit=="units"
                and o.remaining_quantity>0)
            if not local:
                if experience is not None and request.hunger >= 0.4 and not request.owned_paid_flour:
                    experience.record_shortage(world_id, cid, request.location_id, day, at)
                if callable(getattr(provider, "observe_local_shortage", None)):
                    provider.observe_local_shortage(request, at)
                record("no_local_flour_offer")
                continue
            eligible=tuple(o for o in local if o.unit_price_minor<=request.wallet_minor)
            if not eligible:
                record("empty_wallet" if request.wallet_minor == 0 else "positive_balance_below_price")
                continue
            choice=HouseholdChoice.model_validate(provider.decide(request))
            offer=next((o for o in eligible if o.offer_id==choice.offer_id),None)
            if choice.action!="buy":
                record("provider_did_not_buy")
                continue
            if offer is None:
                record("provider_selected_ineligible_offer")
                continue
            try:
                purchase=self.market.purchase(offer.offer_id,cid,1,at,key)
            except EnterpriseError:
                # The market remains the source of truth if another buyer
                # acquired the last unit first. Afternoon decisions remain open.
                record("market_rejected")
                continue
            with self.store._connect() as c:
                c.execute("BEGIN IMMEDIATE")
                c.execute("""INSERT OR IGNORE INTO household_choice_outcomes
                    VALUES(?,?,?,?,?)""",(world_id,cid,day,"bought",offer.offer_id))
            bought+=1
            units+=purchase.quantity
            spent+=purchase.amount_minor
            if reserve_learned and (request.hunger < 0.4 or request.owned_paid_flour):
                experience.anticipatory_purchases += 1
            record("bought")
        return DemandOutcome(fulfilled=bought,units=units,
                             spent_minor=spent,unfulfilled=0)

    def run_morning_paid_meals(self,world_id: str,day: int,at,buyers: list[str],*,
                               world: WorldState | None=None, clock_audit=None) -> int:
        """Voluntary paid food, with causal action replay and durable checkpoints."""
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
            # A crash may occur after the authoritative paid meal commits but
            # before its separate observational checkpoint is written. Recover
            # from the immutable action result *before* evaluating current stock
            # or the provider (both may have changed following consumption).
            action_id=(str(uuid5(NAMESPACE_URL,
                f'ace:paid-food:{world_id}:{cid}:{day}')) if world is not None
                else None)
            prior=self.store.get_action_result(action_id) if action_id else None
            if prior is not None:
                status='ate' if prior.accepted else 'declined'
                with self.store._connect() as c:
                    c.execute('BEGIN IMMEDIATE')
                    c.execute('''INSERT OR IGNORE INTO household_morning_paid_meals
                        VALUES(?,?,?,?)''',(world_id,cid,day,status))
                continue

            request=self._request(world_id,cid,day,opportunity="meal")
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
                    before = clock_audit.snapshot() if clock_audit is not None else None
                    started_at = world.simulation_time
                    result=self.engine.step(world,actor,proposal=ActionProposal(
                        action_id=action_id,
                        world_id=world_id,actor_character_id=cid,
                        action_type='eat_owned_flour',parameters={'local_day':day},
                        rationale='Individually chose verified owned paid food.',
                        proposed_at=world.simulation_time),world_characters=everyone)
                    if clock_audit is not None:
                        clock_audit.record(action_id=action_id,stage='morning_paid_meal',
                            actor_id=cid,started_at=started_at,
                            completed_at=world.simulation_time,before=before,
                            accepted=bool(result.result.accepted))
                    consumed=bool(result.result.accepted)
                eaten+=int(consumed)
            with self.store._connect() as c:
                c.execute('BEGIN IMMEDIATE')
                c.execute('''INSERT OR IGNORE INTO household_morning_paid_meals
                    VALUES(?,?,?,?)''',(world_id,cid,day,
                    'ate' if consumed else 'declined'))
        return eaten


    def run_afternoon_paid_meals(self,world_id: str,day: int,buyers: list[str],*,
                                 world: WorldState, clock_audit=None) -> int:
        """Independent voluntary paid meal after real afternoon shopping.

        The authoritative consumption record is shared with morning meals,
        allowing only one paid meal per resident and local day. A separate
        deterministic action id makes a committed meal replay-safe.
        """
        if (type(day) is not int or day < 0 or not isinstance(world,WorldState)
                or world.world_id != world_id or len(buyers) != len(set(buyers))):
            raise ValueError("Invalid real-world afternoon meal participants.")
        eaten = 0
        for cid in sorted(buyers):
            action_id = str(uuid5(
                NAMESPACE_URL, f"ace:paid-food:afternoon:{world_id}:{cid}:{day}"
            ))
            with self.store._connect() as c:
                done = c.execute(
                    """SELECT 1 FROM household_afternoon_paid_meals
                       WHERE world_id=? AND character_id=? AND local_day=?""",
                    (world_id,cid,day),
                ).fetchone()
            if done:
                continue
            committed = self.store.get_action_result(action_id)
            if committed is not None:
                # No provider call after the real work/time/food transaction.
                status = "ate" if committed.accepted else "rejected"
            else:
                with self.store._connect() as c:
                    already_eaten = c.execute(
                        """SELECT 1 FROM household_food_consumption
                           WHERE world_id=? AND buyer_character_id=? AND local_day=?""",
                        (world_id,cid,day),
                    ).fetchone()
                if already_eaten:
                    status = "already_ate"
                else:
                    request = self._request(world_id,cid,day,opportunity="meal")
                    choice = HouseholdChoice.model_validate(self.provider.decide(request))
                    if choice.action != "eat" or request.owned_paid_flour <= 0:
                        status = "declined"
                    else:
                        actor = self.store.load_character(cid)
                        with self.store._connect() as c:
                            ids = [
                                row["character_id"] for row in c.execute(
                                    """SELECT character_id FROM character_snapshots
                                       WHERE world_id=? ORDER BY character_id""",
                                    (world_id,),
                                )
                            ]
                        everyone = [self.store.load_character(pid) for pid in ids]
                        before = clock_audit.snapshot() if clock_audit is not None else None
                        started_at = world.simulation_time
                        result = self.engine.step(
                            world,actor,
                            proposal=ActionProposal(
                                action_id=action_id,world_id=world_id,
                                actor_character_id=cid,action_type="eat_owned_flour",
                                parameters={"local_day":day},
                                rationale="Chose to consume personally purchased local food.",
                                proposed_at=world.simulation_time,
                            ),
                            world_characters=everyone,
                        )
                        if clock_audit is not None:
                            clock_audit.record(action_id=action_id,stage='afternoon_paid_meal',
                                actor_id=cid,started_at=started_at,
                                completed_at=world.simulation_time,before=before,
                                accepted=bool(result.result.accepted))
                        status = "ate" if result.result.accepted else "rejected"
                        eaten += int(result.result.accepted)
            with self.store._connect() as c:
                c.execute("BEGIN IMMEDIATE")
                c.execute(
                    """INSERT OR IGNORE INTO household_afternoon_paid_meals
                       VALUES(?,?,?,?)""", (world_id,cid,day,status)
                )
        return eaten

    def run_day(self,world_id: str,day: int,at,buyers: list[str],*,
                retain_paid_food: bool=False, actor_order: str='sorted') -> DemandOutcome:
        if type(day) is not int or day<0 or len(buyers)!=len(set(buyers)):
            raise ValueError("Invalid household decision day or duplicated participants.")
        if type(retain_paid_food) is not bool:
            raise ValueError('Paid-food retention must be a boolean.')
        if actor_order not in ('sorted', 'provided'):
            raise ValueError('Afternoon household invitation order must be sorted or provided.')
        # Only the invitation order changes. Every participant still reads
        # their own current funds, hunger and local offers and decides freely.
        bought=units=spent=unfilled=0
        for cid in (sorted(buyers) if actor_order=='sorted' else buyers):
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
                        revised=self._request(world_id,cid,day,opportunity="meal")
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

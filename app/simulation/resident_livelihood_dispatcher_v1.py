"""#212 actor-private opt-in B dispatcher. Decision fixture is NOT autonomous psychology.

A resident policy sees allowlisted locally encountered offers and own data only.
The sole authority to admit, settle, reject and persist remains the existing
ResidentActivityLifecycleV1 BEGIN IMMEDIATE writer, not this read-only planner.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from hashlib import sha256
import json
import sqlite3

from app.domain.enterprise import EnterpriseOffer
from app.domain.inventory import ResourceStack
from app.domain.labor import EmploymentContract
from app.domain.models import CharacterState, WorldState
from app.domain.organization import OrganizationProductionOrder, OrganizationFacility
from app.simulation.b_livelihood_economy_v1 import (
    B_BUY_DURATION_SECONDS, EconomyBLivelihoodOwnerV1,
    order_local_buyer_opportunities_v1,
)
from app.simulation.finite_drink_v1 import FiniteDrinkRequestV1, authorize_drink
from app.simulation.owned_food_eat_v1 import _configuration
from app.simulation.renewable_resources import RenewableResourceEngine
from app.simulation.resident_activity_lifecycle import (
    ActivityBlocked, ActivityStartV1, LivelihoodTermsV1,
    PaidWorkTermsV1, ResourceClaimV1, ResidentActivityLifecycleV1,
)
from app.simulation.timed_harvest import TimedHarvestRequest
from app.simulation.timed_renewable_harvest import TimedRenewableHarvestAuthority

GATEWAY_VERSION = "cognition.actor_private_livelihood_gateway.v1"
DISPATCHER_PROPERTY = "core_resident_livelihood_dispatcher_v1"


def _canonical(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str)


def _digest(obj) -> str:
    return sha256(_canonical(obj).encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class ActorOpportunityV1:
    kind: str
    handle: str
    duration_seconds: int
    source_kind: str
    source_id: str
    observed_at: str
    source_revision: str
    terms: LivelihoodTermsV1 | None = None
    public_terms: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class ActorLocalObservationV1:
    version: str
    world_id: str
    actor_id: str
    head_utc: str
    expected_world_tick: int
    observation_id: str
    opportunity_id: str
    own_location_id: str
    own_hunger: float
    own_thirst: float
    own_energy: float
    own_wallet_minor: tuple[tuple[str, int], ...] | None
    own_paid_food_stack_ids: tuple[str, ...]
    opportunities: tuple[ActorOpportunityV1, ...]
    own_receipt_ids: tuple[str, ...]
    occupied: bool


@dataclass(frozen=True)
class ResidentVoluntaryDecisionV1:
    version: str
    world_id: str
    actor_id: str
    observation_id: str
    observed_head_utc: str
    expected_world_tick: int
    opportunity_id: str
    decision_id: str
    origin: str
    choice: str
    kind: str | None = None
    handle: str | None = None
    reason_code: str | None = None


def _decision_digest(decision: ResidentVoluntaryDecisionV1) -> str:
    data = asdict(decision)
    data.pop("decision_id")
    return "decision:" + _digest(data)


def validate_decision(decision, observation: ActorLocalObservationV1) -> ActorOpportunityV1 | None:
    if (type(decision) is not ResidentVoluntaryDecisionV1
            or decision.version != GATEWAY_VERSION
            or decision.origin != "explicit_offline_fixture"
            or decision.choice not in ("PROPOSE", "DECLINE", "DEFER")
            or decision.world_id != observation.world_id
            or decision.actor_id != observation.actor_id
            or decision.observation_id != observation.observation_id
            or decision.observed_head_utc != observation.head_utc
            or decision.expected_world_tick != observation.expected_world_tick
            or decision.opportunity_id != observation.opportunity_id
            or decision.decision_id != _decision_digest(decision)):
        raise ActivityBlocked("Forged, stale or unapproved resident decision.")
    if decision.choice != "PROPOSE":
        if decision.kind is not None or decision.handle is not None:
            raise ActivityBlocked("Refusal cannot carry a hidden fallback proposal.")
        return None
    matches = [x for x in observation.opportunities
               if x.kind == decision.kind and x.handle == decision.handle]
    if len(matches) != 1:
        raise ActivityBlocked("Unseen, remote or forged source handle.")
    return matches[0]


def _add(items, *, kind, handle, duration, source_kind, at, revision, terms=None,
         public_terms=()):
    if type(duration) is not int or duration <= 0:
        return
    items.append(ActorOpportunityV1(
        kind, handle, duration, source_kind, handle, at,
        str(revision), terms, tuple(public_terms)))


def build_actor_observation_v1(
    c: sqlite3.Connection, world: WorldState, actor: CharacterState,
) -> ActorLocalObservationV1:
    """Allowlist only: no world_events, all-resident snapshots or audit export.

    SQL source owners verify all offered handles again under Core admission.
    Changes to other residents' private state cannot enter this serialization.
    """
    if (world.properties.get(DISPATCHER_PROPERTY) != 1
            or actor.world_id != world.world_id
            or actor.body.location_id not in world.locations):
        raise ActivityBlocked("Resident B observation requires real opt-in local actor.")
    here = actor.body.location_id
    at = world.simulation_time.isoformat()
    occupied = c.execute("""SELECT 1 FROM core_activity_actions_v1
        WHERE world_id=? AND actor_id=? AND status='active'""",
        (world.world_id, actor.character_id)).fetchone() is not None
    wallets = []
    for row in c.execute("""SELECT currency,balance_minor,account_json
        FROM economic_accounts WHERE world_id=? AND account_type='character'
        AND owner_id=? ORDER BY currency""",(world.world_id,actor.character_id)):
        from app.domain.economy import EconomicAccount
        account = EconomicAccount.model_validate_json(row["account_json"])
        if (account.owner_id != actor.character_id or account.world_id != world.world_id
                or account.currency != row["currency"]
                or account.balance_minor != row["balance_minor"]):
            raise ActivityBlocked("Unreconciled own wallet evidence.")
        wallets.append((account.currency, account.balance_minor))
    owned_food = []
    for row in c.execute("""SELECT stack_id,stack_json FROM resource_stacks
        WHERE world_id=? AND owner_character_id=? AND location_id=?
        ORDER BY stack_id""",(world.world_id,actor.character_id,here)):
        stack = ResourceStack.model_validate_json(row["stack_json"])
        if (stack.stack_id != row["stack_id"] or stack.owner_character_id != actor.character_id
                or stack.world_id != world.world_id or stack.location_id != here):
            raise ActivityBlocked("Unreconciled personal stock.")
        if stack.is_carried and stack.resource_type == "flour" and stack.unit == "units":
            owned_food.append(stack.stack_id)
    options = []
    if not occupied:
        for obj in sorted(world.objects.values(),key=lambda x:x.object_id):
            if obj.location_id != here:
                continue
            if (obj.properties.get("sleep_asset_type") == "bed"
                    and (obj.owner_character_id == actor.character_id
                         or (obj.owner_character_id is None
                             and obj.properties.get("sleep_access_policy") == "public"))):
                capacity = obj.properties.get("sleep_capacity_slots")
                if type(capacity) is int and capacity > 0:
                    _add(options,kind="sleep",handle=obj.object_id,duration=7200,
                         source_kind="local_bed",at=at,revision=_digest(
                             {"location":here,"capacity":capacity,"object":obj.object_id}))
            if (obj.properties.get("consumable_type") == "water"
                    and (obj.owner_character_id == actor.character_id
                         or (obj.owner_character_id is None
                             and obj.properties.get("water_access_policy") == "public"))):
                try:
                    from app.simulation.finite_drink_v1 import FiniteDrinkReservationV1
                    # Source stock/ownership is checked again by Biology at start.
                    reservation = authorize_drink(
                        world,actor,FiniteDrinkRequestV1(
                            world_id=world.world_id,actor_id=actor.character_id,
                            action_id="observe:"+actor.character_id,
                            source_object_id=obj.object_id))
                    _add(options,kind="drink",handle=obj.object_id,
                         duration=reservation.duration_seconds,source_kind="local_water",
                         at=at,revision=_digest({"source":obj.object_id,
                             "stock":obj.properties.get("water_quantity_ml")}),
                         public_terms=(("portion_ml",str(reservation.volume_ml)),))
                except ValueError:
                    pass
        for row in c.execute("""SELECT offer_id FROM enterprise_offers
            WHERE world_id=? AND location_id=? AND status='active'
            ORDER BY offer_id""", (world.world_id,here)):
            try:
                offer = EconomyBLivelihoodOwnerV1._local_flour_listing(
                    c,world,actor,row["offer_id"])
            except ValueError:
                continue
            _add(options,kind="buy",handle=offer.offer_id,
                 duration=B_BUY_DURATION_SECONDS,source_kind="public_local_offer",
                 at=at,revision=_digest(offer.model_dump(mode="json")),
                 terms=LivelihoodTermsV1(offer_id=offer.offer_id),
                 public_terms=(("price_minor",str(offer.unit_price_minor)),
                               ("currency",offer.currency),
                               ("remaining_displayed",str(offer.remaining_quantity))))
        owner = EconomyBLivelihoodOwnerV1.__new__(EconomyBLivelihoodOwnerV1)
        for stack_id in owned_food:
            try:
                owner._paid_food_source(c,world,actor,stack_id)
                food_duration,_ = _configuration(world)
            except ValueError:
                continue
            _add(options,kind="eat",handle=stack_id,duration=food_duration,
                 source_kind="own_paid_stock",at=at,revision=stack_id,
                 terms=LivelihoodTermsV1(stack_id=stack_id))
        for row in c.execute("""SELECT contract_json FROM employment_contracts
            WHERE world_id=? AND worker_character_id=? AND status='active'
            ORDER BY contract_id""",(world.world_id,actor.character_id)):
            contract = EmploymentContract.model_validate_json(row["contract_json"])
            if (contract.world_id != world.world_id or contract.worker_character_id != actor.character_id
                    or contract.location_id != here or contract.status.value != "active"):
                continue
            for ordrow in c.execute("""SELECT order_json FROM organization_production_orders
                WHERE world_id=? AND organization_id=? AND status='active'
                ORDER BY order_id""",(world.world_id,contract.employer_organization_id)):
                order = OrganizationProductionOrder.model_validate_json(ordrow["order_json"])
                remaining=order.required_labor_seconds-order.completed_labor_seconds
                if remaining<=0 or remaining>86400:
                    continue
                fac=c.execute("""SELECT facility_json FROM organization_facilities
                    WHERE facility_id=? AND organization_id=? AND active=1""",
                    (order.facility_id,order.organization_id)).fetchone()
                if fac is None or OrganizationFacility.model_validate_json(
                        fac["facility_json"]).location_id!=here:
                    continue
                _add(options,kind="work",handle=order.order_id,duration=remaining,
                     source_kind="own_signed_employment",
                     at=at,revision=_digest((contract.model_dump(mode="json"),
                                             order.model_dump(mode="json"))),
                     terms=LivelihoodTermsV1(contract_id=contract.contract_id),
                     public_terms=(("contract_id",contract.contract_id),))
            # True local harvest from only real day-advanced finite sources.
            # Old paid-B snapshots need not have the optional finite-source
            # registry. Absence means zero local opportunities, NEVER free stock.
            source_registry = c.execute("""SELECT 1 FROM sqlite_master
                WHERE type='table' AND name='renewable_sources'""").fetchone()
            source_rows = (c.execute("""SELECT source_id FROM renewable_sources
                WHERE world_id=? AND location_id=? ORDER BY source_id""",
                (world.world_id,here)) if source_registry else ())
            for row in source_rows:
                source=RenewableResourceEngine._source(c,row["source_id"])
                if source.available_quantity<=0:
                    continue
                for facrow in c.execute("""SELECT facility_json FROM organization_facilities
                    WHERE world_id=? AND organization_id=? AND location_id=? AND active=1""",
                    (world.world_id,contract.employer_organization_id,here)):
                    fac=OrganizationFacility.model_validate_json(facrow["facility_json"])
                    try:
                        local_day=TimedRenewableHarvestAuthority._day(
                            world,world.simulation_time)
                        req=TimedHarvestRequest(
                            source_id=source.source_id,
                            organization_id=fac.organization_id,
                            facility_id=fac.facility_id,local_day=local_day,quantity=1)
                        # Actual owner preflight is repeated on admission.
                        auth=EconomyBLivelihoodOwnerV1.__new__(EconomyBLivelihoodOwnerV1)
                        # No guessed compensation or duration; physical policy
                        # itself fixes elapsed time.
                        policy=TimedRenewableHarvestAuthority._policy(
                            world,source.resource_type,source.unit)
                        duration=policy.seconds_per_unit
                        if (duration>policy.max_duration_seconds
                                or local_day!=source.last_advanced_day):
                            continue
                    except ValueError:
                        continue
                    _add(options,kind="harvest",handle=source.source_id,
                         duration=duration,source_kind="local_finite_source",
                         at=at,revision=_digest(source.model_dump(mode="json")),
                         terms=LivelihoodTermsV1(source_id=source.source_id,
                             organization_id=fac.organization_id,
                             facility_id=fac.facility_id,
                             contract_id=contract.contract_id,
                             quantity=1,local_day=local_day))
    own_receipts = tuple(r["action_id"] for r in c.execute(
        """SELECT action_id FROM core_activity_actions_v1
           WHERE world_id=? AND actor_id=? AND status IN ('completed','cancelled')
           ORDER BY ends_at DESC,action_id DESC LIMIT 8""",
        (world.world_id,actor.character_id)).fetchall())
    # Stable ID binds exactly actor-visible claims; never global world snapshots.
    base = dict(version=GATEWAY_VERSION,world_id=world.world_id,
                actor_id=actor.character_id,head_utc=at,
                expected_world_tick=world.simulation_tick,
                own_location_id=here,own_hunger=actor.body.hunger,
                own_thirst=actor.body.thirst,own_energy=actor.body.energy,
                own_wallet_minor=tuple(wallets) if wallets else None,
                own_paid_food_stack_ids=tuple(owned_food),
                opportunities=tuple(sorted(options,key=lambda x:(x.kind,x.handle))),
                own_receipt_ids=own_receipts,occupied=occupied)
    # Revisions are actual currently observed public/own fields, not secrets.
    token=_digest(base)
    return ActorLocalObservationV1(
        observation_id="observation:"+token,
        opportunity_id="opportunity:"+_digest((world.world_id,actor.character_id,at,
                                               world.simulation_tick,here)),
        **base)


@dataclass(frozen=True)
class ExplicitOfflineLivelihoodFixtureV1:
    """Deterministic engineering oracle, NOT an inferred resident desire."""
    preference: tuple[str, ...] = ("eat","drink","sleep","work","harvest","buy")
    decline_actor_ids: frozenset[str] = frozenset()

    def decide(self, observation: ActorLocalObservationV1) -> ResidentVoluntaryDecisionV1:
        if observation.actor_id in self.decline_actor_ids:
            choice,chosen,reason="DECLINE",None,"explicit_offline_refusal"
        else:
            chosen=next((x for kind in self.preference
                         for x in observation.opportunities if x.kind==kind),None)
            choice,reason=("PROPOSE","offline_fixture") if chosen else ("DEFER","no_local_opportunity")
        data=dict(version=GATEWAY_VERSION,world_id=observation.world_id,
                  actor_id=observation.actor_id,
                  observation_id=observation.observation_id,
                  observed_head_utc=observation.head_utc,
                  expected_world_tick=observation.expected_world_tick,
                  opportunity_id=observation.opportunity_id,
                  origin="explicit_offline_fixture",choice=choice,
                  kind=chosen.kind if chosen else None,
                  handle=chosen.handle if chosen else None,reason_code=reason)
        return ResidentVoluntaryDecisionV1(
            **data,decision_id="decision:"+_digest(data))


class ResidentLivelihoodDispatcherV1:
    """Read-only actor-gateway and Core-owned transactional admissions."""

    def __init__(self, core: ResidentActivityLifecycleV1):
        self.core=core

    def observe(self, world, people, actor_id):
        with self.core.store._connect() as c:
            c.execute("BEGIN")
            self.core._cas(c,world,people)
            actor=next((p for p in people if p.character_id==actor_id),None)
            if actor is None:
                raise ActivityBlocked("Unknown resident observer.")
            return build_actor_observation_v1(c,world,actor)

    def invite(self, world, people, actor_id, policy: ExplicitOfflineLivelihoodFixtureV1):
        if type(policy) is not ExplicitOfflineLivelihoodFixtureV1:
            raise ActivityBlocked("Only the approved explicit offline fixture may decide B actions.")
        observation=self.observe(world,people,actor_id)
        decision=policy.decide(observation)
        selected=validate_decision(decision,observation)
        if selected is None:
            return self.core.record_livelihood_decision(
                decision,world,people,
                gateway_token=self.core._livelihood_gateway_token)
        if selected.kind == "work":
            req=ActivityStartV1(world.world_id, "b:"+decision.decision_id[9:],
                actor_id,"work",world.simulation_time,selected.duration_seconds,
                paid_work=PaidWorkTermsV1(selected.terms.contract_id,selected.handle))
        elif selected.kind == "sleep":
            req=ActivityStartV1(world.world_id,"b:"+decision.decision_id[9:],
                actor_id,"sleep",world.simulation_time,selected.duration_seconds,
                claims=(ResourceClaimV1("bed:"+selected.handle,1),))
        elif selected.kind == "drink":
            with self.core.store._connect() as c:
                c.execute("BEGIN")
                actor=next(x for x in people if x.character_id==actor_id)
                hold=authorize_drink(world,actor,FiniteDrinkRequestV1(
                    world_id=world.world_id,actor_id=actor_id,
                    action_id="b:"+decision.decision_id[9:],
                    source_object_id=selected.handle),
                    self.core.completion._reservations(c,world),
                    self.core.completion._grants(c,world))
            req=ActivityStartV1(world.world_id,"b:"+decision.decision_id[9:],
                actor_id,"drink",world.simulation_time,selected.duration_seconds,
                claims=(ResourceClaimV1("water:"+selected.handle,hold.volume_ml),))
        else:
            req=ActivityStartV1(world.world_id,"b:"+decision.decision_id[9:],
                actor_id,selected.kind,world.simulation_time,selected.duration_seconds,
                livelihood=selected.terms)
        return self.core.start(
            req,world,people,decision=decision,
            gateway_token=self.core._livelihood_gateway_token)

    def dispatch_same_head(self, world, people, policy: ExplicitOfflineLivelihoodFixtureV1):
        if type(policy) is not ExplicitOfflineLivelihoodFixtureV1:
            raise ActivityBlocked("Only the approved explicit offline fixture may decide B actions.")
        self.core._gate(world)
        if len(people)!=12:
            raise ActivityBlocked("B dispatcher requires 12 complete resident bodies.")
        # All actor invitations at the same causal head, never 12 serial clocks.
        # Owner's buyer-order experimental factor only reorders invitations.
        with self.core.store._connect() as c:
            c.execute("BEGIN")
            self.core._cas(c,world,people)
            by_location={}
            for actor in people:
                by_location.setdefault(actor.body.location_id,[]).append(actor.character_id)
            order=[]
            for location_id,ids in sorted(by_location.items()):
                order.extend(order_local_buyer_opportunities_v1(
                    c,world,location_id,tuple(ids)))
        outcomes=[]
        for actor_id in order:
            try:
                outcomes.append((actor_id,self.invite(world,people,actor_id,policy)))
            except Exception:
                # Important: no generic exception-to-refusal conversion.
                # A failed owner preflight, permission mismatch or SQL error
                # must remain observable as a failed admission, never an
                # invented resident choice or a successful-world receipt.
                raise
        return tuple(outcomes)

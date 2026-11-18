"""Restartable, actor-scoped six-firm economic appointment decisions (#151).

The slot journal is NOT a second source of money, stock or virtual time. A
frozen intent precedes every domain side effect; domain receipts and action
results remain authoritative. Every slot dispatches at most one decision.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import NAMESPACE_URL, uuid5

from app.domain.enterprise import EnterpriseDecision
from app.domain.labor import EmploymentStatus
from app.domain.models import ActionProposal
from app.domain.organization import OrganizationProductionStatus, Organization
from app.simulation.autonomous_households import AutonomousHouseholdScheduler, HouseholdChoice
from app.simulation.enterprise import EnterpriseEngine, EnterpriseError
from app.simulation.employment import EmploymentEngine
from app.simulation.economy import EconomicEngine, EconomicError
from app.simulation.harvest_compensation import HarvestCompensationEngine
from app.simulation.individual_economic_agency import (
    HarvestChoice, NeedsAwareWorkProvider, WorkChoice, WorkOpportunity,
)
from app.simulation.local_adaptive_economy import AdaptiveEnterpriseProvider
from app.simulation.manager_service_pay import VerifiedManagerServicePay, ManagerServiceError
from app.simulation.organizations import OrganizationEngine, OrganizationError
from app.simulation.paid_work_commitment import PaidWorkCommitment
from app.simulation.renewable_resources import RenewableResourceEngine


@dataclass(frozen=True)
class EconomicSlotOutcome:
    day: int
    phase: str
    ordinal: int
    actor_id: str
    operation: str
    status: str
    action_id: str | None
    receipt_ids: tuple[str, ...]


def _json(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def _key(world_id, day, phase, ordinal):
    return f"v3:economy:{world_id}:{day}:{phase}:{ordinal}"


class EconomicSlots:
    """Immutable fixture plan plus durable one-slot-at-a-time execution."""

    def __init__(self, fixture, engine):
        self.store = fixture.store
        self.world_id = fixture.world.world_id
        self.engine = engine  # SAME SimulationEngine + StudyTime for all actions.
        self.jobs = {job.organization_id: job for job in fixture.jobs}
        self.sources = {job.organization_id: source for job, source in fixture.sources}
        self.fee_minor = fixture.harvest_fee_minor
        self.order = fixture.paired_order
        self.enterprise = EnterpriseEngine(self.store)
        self.orgs = OrganizationEngine(self.store)
        self.compensation = HarvestCompensationEngine(self.store)
        self.household = AutonomousHouseholdScheduler(
            self.store, offer_order=self.order.sort_offers,
        )
        self.nature = RenewableResourceEngine(self.store)
        self.manager_pay = VerifiedManagerServicePay(self.store, fee_minor=100)
        self.work_policy = NeedsAwareWorkProvider()
        from app.experiments.paid_timed_harvest import VoluntaryPaidHarvestScheduler
        self.harvest_policy = VoluntaryPaidHarvestScheduler(
            self.store, fee_minor=self.fee_minor,
        )
        # The legacy driver's private engine must never dispatch v3 actions.
        self.harvest_policy.engine = self.engine
        if len(self.jobs) != 6 or len(self.sources) != 6:
            raise ValueError("v3 economic slots require six distinct firms and sources.")
        sellers = sorted(fixture.jobs, key=lambda job: job.manager_id)
        buyers = sorted(fixture.invited_buyers)
        entries = {"harvest": [], "prework_market": [], "work": [], "postwork_market": []}
        for job in sellers:
            entries["harvest"].append(("harvest", job.worker_id, job.organization_id))
            entries["work"].append(("work", job.worker_id, job.organization_id))
        for phase in ("prework_market", "postwork_market"):
            entries[phase].extend(("list", job.manager_id, job.organization_id) for job in sellers)
            entries[phase].extend(("buy", buyer, "") for buyer in buyers)
            entries[phase].extend(("eat", buyer, "") for buyer in buyers)
        with self.store._connect() as c:
            c.execute("BEGIN IMMEDIATE")
            c.execute("""CREATE TABLE IF NOT EXISTS v3_economic_slot_plan (
                world_id TEXT NOT NULL, phase TEXT NOT NULL, ordinal INTEGER NOT NULL,
                operation TEXT NOT NULL, actor_id TEXT NOT NULL, organization_id TEXT NOT NULL,
                PRIMARY KEY(world_id,phase,ordinal))""")
            c.execute("""CREATE TABLE IF NOT EXISTS v3_economic_slot_intents (
                world_id TEXT NOT NULL, local_day INTEGER NOT NULL, phase TEXT NOT NULL,
                ordinal INTEGER NOT NULL, intent_json TEXT NOT NULL,
                PRIMARY KEY(world_id,local_day,phase,ordinal))""")
            c.execute("""CREATE TABLE IF NOT EXISTS v3_economic_slot_results (
                world_id TEXT NOT NULL, local_day INTEGER NOT NULL, phase TEXT NOT NULL,
                ordinal INTEGER NOT NULL, status TEXT NOT NULL, action_id TEXT,
                receipt_ids_json TEXT NOT NULL, PRIMARY KEY(world_id,local_day,phase,ordinal))""")
            c.execute("""CREATE TABLE IF NOT EXISTS v3_economic_worker_consents (
                world_id TEXT NOT NULL, local_day INTEGER NOT NULL, phase TEXT NOT NULL,
                ordinal INTEGER NOT NULL, consent_json TEXT NOT NULL,
                PRIMARY KEY(world_id,local_day,phase,ordinal))""")
            existing = [tuple(row) for row in c.execute(
                """SELECT phase,ordinal,operation,actor_id,organization_id
                   FROM v3_economic_slot_plan WHERE world_id=? ORDER BY phase,ordinal""",
                (self.world_id,),
            )]
            expected = sorted(
                (phase, index, op, actor, org)
                for phase, group in entries.items()
                for index, (op, actor, org) in enumerate(group)
            )
            if existing and existing != expected:
                raise ValueError("Restarted v3 fixture has changed its immutable slot plan.")
            if not existing:
                c.executemany(
                    "INSERT INTO v3_economic_slot_plan VALUES (?,?,?,?,?,?)",
                    ((self.world_id, *row) for row in expected),
                )

    @staticmethod
    def next_pending(c, world_id, phase, day):
        return c.execute(
            """SELECT p.* FROM v3_economic_slot_plan p
               WHERE p.world_id=? AND p.phase=?
                 AND NOT EXISTS (
                   SELECT 1 FROM v3_economic_slot_results r
                   WHERE r.world_id=p.world_id AND r.local_day=?
                     AND r.phase=p.phase AND r.ordinal=p.ordinal)
               ORDER BY p.ordinal LIMIT 1""",
            (world_id, phase, day),
        ).fetchone()

    def _record_intent(self, world, appointment, ordinal, make_intent):
        key = (self.world_id, appointment.day, appointment.phase, ordinal)
        with self.store._connect() as c:
            previous = c.execute(
                """SELECT intent_json FROM v3_economic_slot_intents
                   WHERE world_id=? AND local_day=? AND phase=? AND ordinal=?""",
                key,
            ).fetchone()
        if previous:
            return json.loads(previous["intent_json"])
        intent = make_intent()  # Actor-specific observation; no world mutations.
        with self.store._connect() as c:
            c.execute("BEGIN IMMEDIATE")
            prior = c.execute(
                """SELECT intent_json FROM v3_economic_slot_intents
                   WHERE world_id=? AND local_day=? AND phase=? AND ordinal=?""",
                key,
            ).fetchone()
            if prior:
                return json.loads(prior["intent_json"])
            from app.experiments.v3_dispatch import next_slot
            row = c.execute(
                "SELECT state_json FROM world_snapshots WHERE world_id=?",
                (self.world_id,),
            ).fetchone()
            if row is None or row["state_json"] != world.model_dump_json():
                raise ValueError("Stale world at economic intent CAS.")
            expected, token = next_slot(c, self.world_id)
            if expected != appointment or token != f"econ:{ordinal}":
                raise ValueError("Economic decision slot has already moved.")
            c.execute(
                "INSERT INTO v3_economic_slot_intents VALUES(?,?,?,?,?)",
                (*key, _json(intent)),
            )
        return intent

    def _finish(self, appointment, slot, status, action_id=None, receipts=()):
        key = (self.world_id, appointment.day, appointment.phase, slot["ordinal"])
        receipt_ids = tuple(receipts)
        with self.store._connect() as c:
            c.execute("BEGIN IMMEDIATE")
            old = c.execute(
                """SELECT status,action_id,receipt_ids_json FROM v3_economic_slot_results
                   WHERE world_id=? AND local_day=? AND phase=? AND ordinal=?""",
                key,
            ).fetchone()
            if old is None:
                c.execute(
                    """INSERT INTO v3_economic_slot_results
                       VALUES(?,?,?,?,?,?,?)""",
                    (*key, status, action_id, _json(receipt_ids)),
                )
            else:
                status, action_id = old["status"], old["action_id"]
                receipt_ids = tuple(json.loads(old["receipt_ids_json"]))
        return EconomicSlotOutcome(
            appointment.day, appointment.phase, slot["ordinal"],
            slot["actor_id"], slot["operation"], status, action_id, receipt_ids,
        )

    def _result(self, appointment, slot):
        with self.store._connect() as c:
            row = c.execute(
                """SELECT status,action_id,receipt_ids_json FROM v3_economic_slot_results
                   WHERE world_id=? AND local_day=? AND phase=? AND ordinal=?""",
                (self.world_id, appointment.day, appointment.phase, slot["ordinal"]),
            ).fetchone()
        if row is None:
            return None
        return EconomicSlotOutcome(
            appointment.day, appointment.phase, slot["ordinal"],
            slot["actor_id"], slot["operation"], row["status"], row["action_id"],
            tuple(json.loads(row["receipt_ids_json"])),
        )

    def run(self, world, appointment, token):
        if not token or not token.startswith("econ:"):
            raise ValueError("Missing economic appointment token.")
        ordinal = int(token[5:])
        with self.store._connect() as c:
            slot = c.execute(
                """SELECT * FROM v3_economic_slot_plan
                   WHERE world_id=? AND phase=? AND ordinal=?""",
                (self.world_id, appointment.phase, ordinal),
            ).fetchone()
        if slot is None or world.world_id != self.world_id:
            raise ValueError("Foreign or nonexistent economic appointment.")
        prior = self._result(appointment, slot)
        if prior:
            return prior
        now = world.simulation_time
        # Recover an earlier action FIRST: its single-authority clock may have
        # carried the head beyond the window before its journal was written.
        if now >= appointment.closes:
            with self.store._connect() as c:
                intent = c.execute(
                    """SELECT intent_json FROM v3_economic_slot_intents
                       WHERE world_id=? AND local_day=? AND phase=? AND ordinal=?""",
                    (self.world_id, appointment.day, appointment.phase, ordinal),
                ).fetchone()
            planned = json.loads(intent["intent_json"]) if intent else {}
            action_id = planned.get("action_id")
            operation = slot["operation"]
            if operation == "harvest" and intent and not planned.get("manager_quantity", 0):
                return self._finish(appointment, slot, planned["status"])
            if operation == "harvest" and intent:
                with self.store._connect() as c:
                    consent = c.execute(
                        """SELECT consent_json FROM v3_economic_worker_consents
                           WHERE world_id=? AND local_day=? AND phase=? AND ordinal=?""",
                        (self.world_id, appointment.day, appointment.phase, ordinal),
                    ).fetchone()
                if consent and json.loads(consent["consent_json"])["quantity"] == 0:
                    return self._finish(appointment, slot, "worker_declined")
            if operation == "work" and intent and planned["status"] != "consented":
                return self._finish(appointment, slot, planned["status"])
            if operation == "buy" and intent and planned["offer_id"] is None:
                return self._finish(appointment, slot, "declined")
            if operation == "eat" and intent and planned["status"] != "consented":
                return self._finish(appointment, slot, planned["status"])
            if operation == "list" and intent and planned["decision"]["action"] == "no_action":
                return self._finish(appointment, slot, "no_offer")
            if action_id and self.store.get_action_result(action_id):
                pass  # Recover through the original action and its receipt.
            elif operation == "buy" and self._existing_purchase(appointment, slot):
                pass  # Purchase settled, journal not yet committed.
            elif operation == "list" and self._existing_offer_effect(appointment, slot, planned):
                pass  # Offer/price/cancellation committed, journal not yet written.
            else:
                if operation == "work":
                    self._cancel_open_order(appointment, slot)
                return self._finish(appointment, slot, "missed")
        operation = slot["operation"]
        if operation == "harvest":
            return self._harvest(world, appointment, slot)
        if operation == "work":
            return self._work(world, appointment, slot)
        if operation == "list":
            return self._listing(world, appointment, slot)
        if operation == "buy":
            return self._buy(world, appointment, slot)
        if operation == "eat":
            return self._eat(world, appointment, slot)
        raise ValueError("Unrecognized economic appointment operation.")

    def _action(self, world, appointment, slot, intent, action_type, parameters, seconds):
        action_id = intent["action_id"]
        prior = self.store.get_action_result(action_id)
        if prior is not None:
            return prior
        if world.simulation_time != datetime.fromisoformat(intent["started_at"]):
            raise ValueError("Economic action cannot migrate to another virtual-time head.")
        if world.simulation_time + timedelta(seconds=seconds) > appointment.closes:
            return None
        actor_id = slot["actor_id"]
        actor = self.store.load_character(actor_id)
        people = [self.store.load_character(f"resident-{i:03d}") for i in range(12)]
        if actor is None or any(p is None or p.world_id != self.world_id for p in people):
            raise ValueError("Economic action requires twelve persisted actors.")
        proposal = ActionProposal(
            action_id=action_id, world_id=self.world_id,
            actor_character_id=actor_id, action_type=action_type,
            parameters=parameters,
            proposed_at=datetime.fromisoformat(intent["started_at"]),
        )
        return self.engine.step(
            world, actor, proposal=proposal, world_characters=people,
        ).result

    def _worker_consent(self, world, ap, slot, offer, make_consent):
        """Freeze the independent worker decision only AFTER the real offer."""
        key = (self.world_id, ap.day, ap.phase, slot["ordinal"])
        with self.store._connect() as c:
            old = c.execute(
                """SELECT consent_json FROM v3_economic_worker_consents
                   WHERE world_id=? AND local_day=? AND phase=? AND ordinal=?""",
                key,
            ).fetchone()
        if old:
            consent = json.loads(old["consent_json"])
        else:
            consent = make_consent()
            with self.store._connect() as c:
                c.execute("BEGIN IMMEDIATE")
                old = c.execute(
                    """SELECT consent_json FROM v3_economic_worker_consents
                       WHERE world_id=? AND local_day=? AND phase=? AND ordinal=?""",
                    key,
                ).fetchone()
                if old:
                    consent = json.loads(old["consent_json"])
                else:
                    from app.experiments.v3_dispatch import next_slot
                    snapshot = c.execute(
                        "SELECT state_json FROM world_snapshots WHERE world_id=?",
                        (self.world_id,),
                    ).fetchone()
                    if snapshot is None or snapshot["state_json"] != world.model_dump_json():
                        raise ValueError("Stale world at offered-worker consent CAS.")
                    if next_slot(c, self.world_id) != (ap, f"econ:{slot['ordinal']}"):
                        raise ValueError("Worker consent at obsolete economic slot.")
                    c.execute(
                        "INSERT INTO v3_economic_worker_consents VALUES(?,?,?,?,?)",
                        (*key, _json(consent)),
                    )
        if consent["agreement_id"] != offer.agreement_id:
            raise ValueError("Service agreement changed across worker decision replay.")
        return consent

    def _harvest(self, world, ap, slot):
        job = self.jobs[slot["organization_id"]]
        source_id = self.sources[job.organization_id]
        key = _key(self.world_id, ap.day, ap.phase, slot["ordinal"])

        def employer_decision():
            source = self.nature.get_source(source_id)
            intent = {
                "started_at": world.simulation_time.isoformat(),
                "action_id": str(uuid5(NAMESPACE_URL, key + ":harvest")),
                "manager_quantity": 0, "status": "manager_no_offer",
            }
            if source.last_advanced_day != ap.day:
                intent["status"] = "source_day_unavailable"
            elif source.available_quantity == 0:
                intent["status"] = "source_unavailable"
            else:
                manager = self.harvest_policy._opportunity(
                    actor_id=job.manager_id, source_id=source_id,
                    job=job, target=24,
                )
                choice = HarvestChoice.model_validate(self.harvest_policy.provider.decide(manager))
                intent["manager_quantity"] = min(choice.quantity, source.available_quantity, 6)
            return intent

        intent = self._record_intent(world, ap, slot["ordinal"], employer_decision)
        if not intent["manager_quantity"]:
            return self._finish(ap, slot, intent["status"])
        prior = self.store.get_action_result(intent["action_id"])
        if prior is None and world.simulation_time != datetime.fromisoformat(intent["started_at"]):
            return self._finish(ap, slot, "missed_stale_head")
        if prior is not None:
            # The completed action is authoritative after a restart, even if
            # the physical source has been exhausted by that very action.
            from app.simulation.harvest_compensation import HarvestServiceAgreement
            with self.store._connect() as c:
                saved_offer = c.execute(
                    """SELECT agreement_json FROM harvest_service_agreements_v1
                       WHERE world_id=? AND organization_id=? AND source_id=? AND worker_id=?""",
                    (self.world_id, job.organization_id, source_id, job.worker_id),
                ).fetchone()
            if saved_offer is None:
                raise AssertionError("Committed harvest has no employment service agreement.")
            offer = HarvestServiceAgreement.model_validate_json(saved_offer["agreement_json"])
        else:
            # The employer's offer must be persisted before the worker is asked
            # for consent; the offer alone creates no wage, stock or elapsed time.
            offer = self.compensation.offer(
                organization_id=job.organization_id, source_id=source_id,
                facility_id=job.facility_id, manager_id=job.manager_id,
                worker_id=job.worker_id, employment_contract_id=job.contract_id,
                fee_minor=self.fee_minor,
                occurred_at=datetime.fromisoformat(intent["started_at"]),
            )

        def worker_decision():
            worker = self.harvest_policy._opportunity(
                actor_id=job.worker_id, source_id=source_id, job=job,
                target=24,
            )
            choice = HarvestChoice.model_validate(
                self.harvest_policy.provider.decide(worker)
            )
            q = min(
                intent["manager_quantity"], choice.quantity,
                worker.available_quantity, 6,
            )
            return {"agreement_id": offer.agreement_id, "quantity": q,
                    "status": "consented" if q else "worker_declined"}

        consent = self._worker_consent(world, ap, slot, offer, worker_decision)
        quantity = consent["quantity"]
        if quantity <= 0:
            return self._finish(
                ap, slot, "worker_declined",
                receipts=("harvest-agreement:" + offer.agreement_id,),
            )
        if prior is None and world.simulation_time + timedelta(seconds=600 * quantity) > ap.closes:
            return self._finish(
                ap, slot, "missed_duration",
                receipts=("harvest-agreement:" + offer.agreement_id,),
            )
        if prior is None:
            self.compensation.accept(
                offer.agreement_id, job.worker_id,
                datetime.fromisoformat(intent["started_at"]),
            )
        result = self._action(
            world, ap, slot, intent, "harvest_renewable",
            {"source_id": source_id, "organization_id": job.organization_id,
             "facility_id": job.facility_id, "local_day": ap.day,
             "quantity": quantity},
            600 * quantity,
        )
        if result is None:
            return self._finish(ap, slot, "missed_duration")
        receipts = [
            "harvest-agreement:" + offer.agreement_id,
            *(f"event:{i}" for i in result.resulting_event_ids),
        ]
        if result.accepted:
            with self.store._connect() as c:
                material = c.execute(
                    """SELECT harvest_json FROM renewable_harvests
                       WHERE source_id=? AND organization_id=? AND day=?""",
                    (source_id, job.organization_id, ap.day),
                ).fetchone()
                salary = c.execute(
                    """SELECT receipt_json FROM harvest_service_payments_v1
                       WHERE world_id=? AND action_id=?""",
                    (self.world_id, intent["action_id"]),
                ).fetchone()
            if material is None or salary is None:
                raise AssertionError("Completed harvest is missing physical/payroll receipts.")
            from app.simulation.renewable_resources import RenewableHarvest
            from app.simulation.harvest_compensation import HarvestServicePayment
            m = RenewableHarvest.model_validate_json(material["harvest_json"])
            p = HarvestServicePayment.model_validate_json(salary["receipt_json"])
            if (m.quantity != quantity or p.harvest_id != m.harvest_id
                    or p.action_id != intent["action_id"]
                    or p.amount_minor != self.fee_minor):
                raise AssertionError("Harvest stock or service pay is not causally linked.")
            receipts.extend(("renewable-harvest:" + m.harvest_id,
                             "harvest-service-payment:" + p.harvest_id))
            if p.transaction_id:
                receipts.append("transaction:" + p.transaction_id)
        return self._finish(
            ap, slot, "committed" if result.accepted else "domain_rejected",
            intent["action_id"], receipts,
        )

    def _cancel_open_order(self, ap, slot):
        key = _key(self.world_id, ap.day, ap.phase, slot["ordinal"])
        job = self.jobs[slot["organization_id"]]
        with self.store._connect() as c:
            row = c.execute(
                """SELECT order_json FROM organization_production_orders
                   WHERE world_id=? AND idempotency_key=?""",
                (self.world_id, key),
            ).fetchone()
        if row is None:
            return
        from app.domain.organization import OrganizationProductionOrder
        order = OrganizationProductionOrder.model_validate_json(row["order_json"])
        if order.status == OrganizationProductionStatus.ACTIVE:
            self.orgs.cancel_production(order.order_id, job.manager_id, ap.closes)

    def _work(self, world, ap, slot):
        job = self.jobs[slot["organization_id"]]
        key = _key(self.world_id, ap.day, ap.phase, slot["ordinal"])
        def decide():
            data = {"started_at": world.simulation_time.isoformat(),
                    "action_id": str(uuid5(NAMESPACE_URL, key + ":work")),
                    "status": "no_offer"}
            contract = EmploymentEngine(
                self.store, EconomicEngine(self.store),
            ).get_contract(job.contract_id)
            if contract is None or contract.status != EmploymentStatus.ACTIVE:
                return data
            worker = self.store.load_character(job.worker_id)
            manager = self.store.load_character(job.manager_id)
            with self.store._connect() as c:
                facility = c.execute(
                    """SELECT location_id FROM organization_facilities
                       WHERE facility_id=? AND organization_id=? AND active=1""",
                    (job.facility_id, job.organization_id),
                ).fetchone()
                orgrow = c.execute(
                    "SELECT organization_json FROM organizations WHERE organization_id=?",
                    (job.organization_id,),
                ).fetchone()
                if facility is None or orgrow is None:
                    return data
                org = Organization.model_validate_json(orgrow["organization_json"])
                treasury = c.execute(
                    "SELECT balance_minor FROM economic_accounts WHERE account_id=?",
                    (org.treasury_account_id,),
                ).fetchone()
                wallet = c.execute(
                    """SELECT balance_minor FROM economic_accounts
                       WHERE world_id=? AND account_type='character' AND owner_id=? AND currency='RUB'""",
                    (self.world_id, job.worker_id),
                ).fetchone()
            if (worker is None or manager is None
                    or worker.body.location_id != facility["location_id"]
                    or manager.body.location_id != facility["location_id"]
                    or treasury is None or treasury["balance_minor"] < 100):
                return data
            request = WorkOpportunity(
                actor_id=job.worker_id, location_id=worker.body.location_id,
                workplace_location_id=facility["location_id"],
                contract_id=job.contract_id, wage_minor=100,
                wallet_minor=wallet["balance_minor"] if wallet else 0,
                hunger=worker.body.hunger, energy=worker.body.energy,
                initiative=worker.traits.get("initiative", 0.5),
                paid_duration_seconds=100,
            )
            choice = WorkChoice.model_validate(self.work_policy.decide(request))
            data["status"] = "consented" if choice.action == "work" else "declined"
            return data
        intent = self._record_intent(world, ap, slot["ordinal"], decide)
        if intent["status"] != "consented":
            return self._finish(ap, slot, intent["status"])
        previous = self.store.get_action_result(intent["action_id"])
        if previous is None and world.simulation_time != datetime.fromisoformat(intent["started_at"]):
            self._cancel_open_order(ap, slot)
            return self._finish(ap, slot, "missed_stale_head")
        if previous is None and world.simulation_time + timedelta(seconds=100) > ap.closes:
            self._cancel_open_order(ap, slot)
            return self._finish(ap, slot, "missed_duration")
        try:
            order = self.orgs.start_production(
                job.organization_id, job.manager_id, job.facility_id, job.recipe,
                required_labor_seconds=100, idempotency_key=key,
                occurred_at=datetime.fromisoformat(intent["started_at"]),
            )
        except OrganizationError:
            # Retain real absence of inputs/capacity rather than promise output.
            return self._finish(ap, slot, "production_unavailable")
        result = self._action(world, ap, slot, intent, "work", {
            "contract_id": job.contract_id, "duration_seconds": 100,
            "production_order_id": order.order_id,
        }, 100)
        if result is None:
            self._cancel_open_order(ap, slot)
            return self._finish(ap, slot, "missed_duration")
        receipts = [f"production-order:{order.order_id}", *(
            f"event:{i}" for i in result.resulting_event_ids
        )]
        if result.accepted:
            current = self.orgs.get_order(order.order_id)
            if current.status == OrganizationProductionStatus.COMPLETED:
                try:
                    payout = self.manager_pay.pay_completed_order(
                        order.order_id, job.manager_id, world.simulation_time,
                    )
                    receipts.append("manager-pay:" + payout.transaction_id)
                except (EconomicError, ManagerServiceError) as exc:
                    # Insufficient real treasury cannot become a subsidy.
                    if "Insufficient funds" not in str(exc):
                        raise
        else:
            self._cancel_open_order(ap, slot)
        return self._finish(
            ap, slot, "committed" if result.accepted else "domain_rejected",
            intent["action_id"], receipts,
        )

    def _listing(self, world, ap, slot):
        job = self.jobs[slot["organization_id"]]
        key = _key(self.world_id, ap.day, ap.phase, slot["ordinal"])
        started_at = world.simulation_time
        outer = self
        class FrozenPolicy:
            def decide(self, request):
                def propose():
                    chosen = EnterpriseDecision.model_validate(
                        AdaptiveEnterpriseProvider(
                            job.recipe.output_resource_type, initial_price_minor=95,
                            paired_order=outer.order,
                        ).decide(request)
                    )
                    return {"started_at": started_at.isoformat(),
                            "decision": chosen.model_dump(mode="json")}
                frozen = outer._record_intent(world, ap, slot["ordinal"], propose)
                return EnterpriseDecision.model_validate(frozen["decision"])
        # A committed effect can precede the journal. Always re-use the same
        # underlying idempotency key; never choose a new stock/price after crash.
        with self.store._connect() as c:
            previous = c.execute(
                """SELECT intent_json FROM v3_economic_slot_intents
                   WHERE world_id=? AND local_day=? AND phase=? AND ordinal=?""",
                (self.world_id, ap.day, ap.phase, slot["ordinal"]),
            ).fetchone()
        frozen = json.loads(previous["intent_json"]) if previous else None
        if frozen:
            if (world.simulation_time != datetime.fromisoformat(frozen["started_at"])
                    and not self._existing_offer_effect(ap, slot, frozen)):
                return self._finish(ap, slot, "missed_stale_head")
            choice = EnterpriseDecision.model_validate(frozen["decision"])
            if choice.action in ("reprice", "cancel"):
                old = self.enterprise.get_offer(choice.offer_id)
                if old and (choice.action == "reprice" and old.unit_price_minor == choice.unit_price_minor
                            or choice.action == "cancel" and old.status.value != "active"):
                    return self._finish(ap, slot, "committed", receipts=("offer:" + old.offer_id,))
        try:
            outcome = self.enterprise.decide(
                job.organization_id, job.manager_id,
                self.store.load_character(job.manager_id).body.location_id,
                datetime.fromisoformat(frozen["started_at"]) if frozen else started_at,
                FrozenPolicy(), key,
            )
        except EnterpriseError:
            return self._finish(ap, slot, "market_rejected")
        if outcome is None:
            return self._finish(ap, slot, "no_offer")
        receipt = getattr(outcome, "offer_id", None)
        return self._finish(
            ap, slot, "committed", receipts=(("offer:" + receipt,) if receipt else ()),
        )

    def _existing_purchase(self, ap, slot):
        key = f"household-choice:{self.world_id}:{slot['actor_id']}:{ap.day}"
        with self.store._connect() as c:
            return c.execute(
                "SELECT 1 FROM enterprise_purchases WHERE world_id=? AND idempotency_key=?",
                (self.world_id, key),
            ).fetchone() is not None

    def _existing_offer_effect(self, ap, slot, intent):
        if "decision" not in intent:
            return False
        choice = EnterpriseDecision.model_validate(intent["decision"])
        key = _key(self.world_id, ap.day, ap.phase, slot["ordinal"])
        if choice.action == "list":
            with self.store._connect() as c:
                return c.execute(
                    "SELECT 1 FROM enterprise_offers WHERE world_id=? AND idempotency_key=?",
                    (self.world_id, "enterprise-decision:" + key),
                ).fetchone() is not None
        if choice.action in ("cancel", "reprice"):
            offer = self.enterprise.get_offer(choice.offer_id)
            return bool(offer and (
                (choice.action == "cancel" and offer.status.value != "active")
                or (choice.action == "reprice" and offer.unit_price_minor == choice.unit_price_minor)
            ))
        return False

    def _buy(self, world, ap, slot):
        buyer = slot["actor_id"]
        key = f"household-choice:{self.world_id}:{buyer}:{ap.day}"
        def decide():
            request = self.household._request(self.world_id, buyer, ap.day)
            choice = HouseholdChoice.model_validate(self.household.provider.decide(request))
            eligible = [
                x for x in request.offers if x.location_id == request.location_id
                and x.resource_type == "flour" and x.unit == "units"
                and x.remaining_quantity > 0 and x.unit_price_minor <= request.wallet_minor
            ]
            selected = next((x for x in eligible if x.offer_id == choice.offer_id), None)
            return {"started_at": world.simulation_time.isoformat(),
                    "offer_id": selected.offer_id if choice.action == "buy" and selected else None}
        intent = self._record_intent(world, ap, slot["ordinal"], decide)
        with self.store._connect() as c:
            prior = c.execute(
                "SELECT purchase_json FROM enterprise_purchases WHERE world_id=? AND idempotency_key=?",
                (self.world_id, key),
            ).fetchone()
        if prior:
            from app.domain.enterprise import EnterprisePurchase
            purchase = EnterprisePurchase.model_validate_json(prior["purchase_json"])
            if purchase.buyer_character_id != buyer or purchase.buyer_organization_id is not None:
                raise AssertionError("Other buyer's purchase cannot satisfy a v3 slot.")
            return self._finish(ap, slot, "already_bought" if ap.phase == "postwork_market"
                                else "committed", receipts=(
                                    "purchase:" + purchase.purchase_id,
                                    "transaction:" + purchase.transaction_id,
                                    "personal-stack:" + purchase.received_stack_id,
                                ))
        if intent["offer_id"] is None:
            return self._finish(ap, slot, "declined")
        if world.simulation_time != datetime.fromisoformat(intent["started_at"]):
            return self._finish(ap, slot, "missed_stale_head")
        try:
            purchase = self.enterprise.purchase(
                intent["offer_id"], buyer, 1,
                datetime.fromisoformat(intent["started_at"]), key,
            )
        except EnterpriseError:
            return self._finish(ap, slot, "market_rejected")
        return self._finish(ap, slot, "committed", receipts=(
            "purchase:" + purchase.purchase_id,
            "transaction:" + purchase.transaction_id,
            "personal-stack:" + purchase.received_stack_id,
        ))

    def _eat(self, world, ap, slot):
        buyer = slot["actor_id"]
        key = _key(self.world_id, ap.day, ap.phase, slot["ordinal"])
        action_id = str(uuid5(NAMESPACE_URL, key + ":eat"))
        def decide():
            with self.store._connect() as c:
                consumed = c.execute(
                    """SELECT 1 FROM household_food_consumption
                       WHERE world_id=? AND buyer_character_id=? AND local_day=?""",
                    (self.world_id, buyer, ap.day),
                ).fetchone()
            if consumed:
                status = "already_ate"
            else:
                request = self.household._request(self.world_id, buyer, ap.day, opportunity="meal")
                choice = HouseholdChoice.model_validate(self.household.provider.decide(request))
                status = "consented" if choice.action == "eat" and request.owned_paid_flour else "declined"
            return {"started_at": world.simulation_time.isoformat(),
                    "action_id": action_id, "status": status}
        intent = self._record_intent(world, ap, slot["ordinal"], decide)
        if intent["status"] != "consented":
            return self._finish(ap, slot, intent["status"])
        if (self.store.get_action_result(intent["action_id"]) is None
                and world.simulation_time != datetime.fromisoformat(intent["started_at"])):
            return self._finish(ap, slot, "missed_stale_head")
        duration = world.properties.get("paid_food_duration_seconds", 1800)
        if type(duration) is not int or not 1 <= duration <= 86400:
            raise ValueError("Invalid paid meal duration.")
        result = self._action(
            world, ap, slot, intent, "eat_owned_flour", {"local_day": ap.day}, duration,
        )
        if result is None:
            return self._finish(ap, slot, "missed_duration")
        if result.accepted:
            with self.store._connect() as c:
                consumed = c.execute(
                    """SELECT quantity FROM household_food_consumption WHERE
                       world_id=? AND buyer_character_id=? AND local_day=?""",
                    (self.world_id, buyer, ap.day),
                ).fetchone()
            if consumed is None or consumed["quantity"] != 1:
                raise AssertionError("Paid meal lacks committed consumption receipt.")
        return self._finish(
            ap, slot, "committed" if result.accepted else "domain_rejected",
            intent["action_id"],
            (("paid-consumption:" + buyer + ":" + str(ap.day),)
             if result.accepted else ()) + tuple(
                 "event:" + event_id for event_id in result.resulting_event_ids
             ),
        )

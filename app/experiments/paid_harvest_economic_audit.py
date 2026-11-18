"""Issue #131: read-only matched P0/P20 baseline and committed economic stages.

No behavioral policy, sqlite table, clock, or inventory mutation. The parity
fingerprint intentionally excludes volatile UUIDs and the offered fee; raw IDs
remain in references for within-world joins. A match is a matched *economic
fixture*, NOT evidence of a direct price response by NeedsAwareHarvestProvider.
"""
from __future__ import annotations

from hashlib import sha256
import json

from app.domain.enterprise import EnterpriseOffer
from app.experiments.paired_market_opportunities import POLICY_VERSION
from app.domain.labor import EmploymentContract, EmploymentStatus
from app.domain.organization import (
    Organization, OrganizationFacility, OrganizationMembership,
    OrganizationResourceStack, OrganizationRole,
)
from app.simulation.harvest_compensation import (
    HarvestServiceAgreement, HarvestServicePayment,
)
from app.simulation.renewable_resources import RenewableSource, RenewableHarvest


def _canonical_hash(value: dict) -> str:
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                             ensure_ascii=False).encode("utf-8")).hexdigest()


def _account(c, world_id: str, owner_id: str, kind: str) -> tuple[str, int]:
    rows = c.execute(
        """SELECT account_id,balance_minor,account_json FROM economic_accounts
           WHERE world_id=? AND owner_id=? AND account_type=? AND currency='RUB'""",
        (world_id, owner_id, kind),
    ).fetchall()
    if len(rows) != 1:
        raise AssertionError("Expected one genuine local RUB account.")
    row = rows[0]
    account = json.loads(row["account_json"])
    ledger = c.execute(
        """SELECT COALESCE(SUM(amount_minor),0) AS amount
           FROM economic_ledger_entries WHERE world_id=? AND account_id=?""",
        (world_id, row["account_id"]),
    ).fetchone()["amount"]
    if (account["account_id"] != row["account_id"]
            or account["balance_minor"] != row["balance_minor"]
            or ledger != row["balance_minor"]):
        raise AssertionError("Opening account does not reconcile with the ledger.")
    return row["account_id"], row["balance_minor"]


def matched_pre_offer_manifest(store, world, jobs, sources, invited_buyers,
                               *, fee_minor: int, planned_days: int,
                               harvest_reserve_batches: int,
                               policy_configuration: dict, market_order=None) -> dict:
    """Observe BEFORE any harvest offer; no fee-dependent action has occurred.

    The manifest includes all 12 bodies/wallets, six real worker contracts and
    roles, company treasuries and local assets, each finite source, recipes,
    buyer invitation eligibility and actual initial local demand notices.
    Random per-run IDs are returned separately, never silently called equal.
    """
    if type(fee_minor) is not int or fee_minor not in (0, 20):
        raise ValueError("P0/P20 requires fee 0 or 20.")
    if (type(planned_days) is not int or planned_days < 1
            or type(harvest_reserve_batches) is not int
            or harvest_reserve_batches < 1):
        raise ValueError("Pre-offer schedule and local stock target must be positive.")
    if not isinstance(policy_configuration, dict) or not policy_configuration:
        raise AssertionError("Paired experiment needs an explicit pre-offer policy configuration.")
    if (market_order is None or
            policy_configuration.get("paired_market_public_order") !=
            market_order.public_policy() or
            market_order.public_policy().get("schema") != POLICY_VERSION):
        raise AssertionError("No versioned stable paired-market opportunity policy.")
    persisted_world = store.load_world(world.world_id)
    if (persisted_world is None or
            persisted_world.model_dump(mode="json") != world.model_dump(mode="json")):
        raise AssertionError("Pre-offer world properties/clock must match authoritative SQLite.")
    if len(jobs) != 6 or len(sources) != 6:
        raise AssertionError("Paired fixture must contain six workplaces/sources.")
    if len({j.manager_id for j in jobs} | {j.worker_id for j in jobs}) != 12:
        raise AssertionError("Every manager and distinct employee must be unique.")
    if {j.worker_id for j in jobs} & {j.manager_id for j in jobs}:
        raise AssertionError("No firm manager can receive worker harvest wages.")
    canonical_jobs = []
    references = []
    with store._connect() as c:
        if c.execute(
            "SELECT COUNT(*) AS n FROM harvest_service_agreements_v1 WHERE world_id=?",
            (world.world_id,),
        ).fetchone()["n"]:
            raise AssertionError("Not a pre-offer baseline: service terms already exist.")
        people = []
        for i in range(12):
            person = store.load_character(f"resident-{i:03d}")
            if person is None or person.world_id != world.world_id:
                raise AssertionError("The paired world must persist all 12 bodies.")
            _, balance = _account(c, world.world_id, person.character_id, "character")
            people.append({
                "actor": person.character_id,
                "locality": person.body.location_id,
                "initiative": person.traits.get("initiative", 0.5),
                "traits": dict(sorted(person.traits.items())),
                "skills": dict(sorted(person.skills.items())),
                # Compare private initial state without exporting memories,
                # beliefs, individual plans or relationships to the observer.
                "private_control_sha256": _canonical_hash(person.model_dump(
                    mode="json", exclude={
                        "created_at", "character_id", "world_id", "name",
                        "body", "traits", "skills",
                    },
                )),
                "body": person.body.model_dump(mode="json"),
                "wallet_minor": balance,
            })
        for (job, source_id), expected in zip(sources, jobs):
            if job != expected:
                raise AssertionError("Source order/worker binding differs.")
            orgrow = c.execute(
                "SELECT organization_json FROM organizations WHERE organization_id=? AND world_id=?",
                (job.organization_id, world.world_id),
            ).fetchone()
            facrow = c.execute(
                """SELECT facility_json FROM organization_facilities
                   WHERE facility_id=? AND world_id=? AND organization_id=? AND active=1""",
                (job.facility_id, world.world_id, job.organization_id),
            ).fetchone()
            contractrow = c.execute(
                """SELECT contract_json FROM employment_contracts
                   WHERE contract_id=? AND world_id=? AND worker_character_id=?""",
                (job.contract_id, world.world_id, job.worker_id),
            ).fetchone()
            source_row = c.execute(
                "SELECT source_json FROM renewable_sources WHERE source_id=? AND world_id=?",
                (source_id, world.world_id),
            ).fetchone()
            if any(x is None for x in (orgrow, facrow, contractrow, source_row)):
                raise AssertionError("Missing persisted firm, local source, facility or contract.")
            org = Organization.model_validate_json(orgrow["organization_json"])
            facility = OrganizationFacility.model_validate_json(facrow["facility_json"])
            contract = EmploymentContract.model_validate_json(contractrow["contract_json"])
            source = RenewableSource.model_validate_json(source_row["source_json"])
            roles = {}
            for actor in (job.manager_id, job.worker_id):
                rows = c.execute(
                    """SELECT membership_json FROM organization_memberships
                       WHERE world_id=? AND organization_id=? AND character_id=?
                         AND left_at IS NULL""",
                    (world.world_id, org.organization_id, actor),
                ).fetchall()
                if len(rows) != 1:
                    raise AssertionError("Expected one active local organization membership.")
                role = OrganizationMembership.model_validate_json(rows[0]["membership_json"])
                roles[actor] = role.role.value
            if (roles[job.manager_id] not in (OrganizationRole.MANAGER.value,
                                              OrganizationRole.FOUNDER.value)
                    or roles[job.worker_id] != OrganizationRole.WORKER.value
                    or contract.status != EmploymentStatus.ACTIVE
                    or contract.worker_character_id != job.worker_id
                    or contract.employer_character_id != job.manager_id
                    or contract.employer_organization_id != job.organization_id
                    or contract.employer_account_id != org.treasury_account_id
                    or contract.location_id != facility.location_id
                    or contract.currency != org.currency
                    or org.world_id != world.world_id
                    or source.location_id != facility.location_id
                    or source.world_id != world.world_id
                    or source.resource_type != job.recipe.inputs[0].resource_type
                    or source.unit != job.recipe.inputs[0].unit
                    or source.last_advanced_day != -1
                    or source.available_quantity != source.opening_quantity):
                raise AssertionError("Opening service authority, location or source mismatch.")
            _, treasury = _account(c, world.world_id, job.organization_id, "organization")
            _, worker_cash = _account(c, world.world_id, job.worker_id, "character")
            if contract.worker_account_id != _account(
                c, world.world_id, job.worker_id, "character"
            )[0]:
                raise AssertionError("Contract worker wallet does not match ledger.")
            inventory = []
            for row in c.execute(
                """SELECT stack_json FROM organization_resources
                   WHERE world_id=? AND organization_id=? ORDER BY resource_type,stack_id""",
                (world.world_id, job.organization_id),
            ):
                stack = OrganizationResourceStack.model_validate_json(row["stack_json"])
                inventory.append({
                    "locality": stack.location_id, "resource": stack.resource_type,
                    "unit": stack.unit, "quantity": stack.quantity,
                    "known_cost_minor": stack.inventory_cost_minor,
                })
            canonical_jobs.append({
                "manager": job.manager_id, "worker": job.worker_id,
                "roles": roles, "locality": facility.location_id,
                "facility_type": facility.facility_type,
                "facility_active": facility.active,
                "facility_parallel_capacity": facility.parallel_order_capacity,
                "organization_status": org.status.value, "currency": org.currency,
                "harvest_opportunity": {
                    "local_days": planned_days,
                    "daily_offer_slots_per_source": 1,
                    "target_local_stock_quantity": (
                        job.recipe.inputs[0].quantity * harvest_reserve_batches
                    ),
                    "max_units_per_accepted_action": 6,
                    "time_seconds_per_unit": (
                        world.properties["timed_harvest_physics_v1"][
                            f"{source.resource_type}|{source.unit}"
                        ]["seconds_per_unit"]
                    ),
                },
                "contract": {
                    "status": contract.status.value,
                    "hourly_wage_minor": contract.hourly_wage_minor,
                    "started_at": contract.started_at.isoformat(),
                    "schedule": (
                        contract.work_schedule.model_dump(mode="json")
                        if contract.work_schedule is not None else None
                    ),
                    "location": contract.location_id,
                    "accrued_work_seconds": contract.accrued_work_seconds,
                    "paid_amount_minor": contract.paid_amount_minor,
                },
                "treasury_minor": treasury, "worker_wallet_minor": worker_cash,
                "source": {
                    "resource": source.resource_type, "unit": source.unit,
                    "opening": source.opening_quantity, "available": source.available_quantity,
                    "capacity": source.capacity,
                    "regeneration_per_day": source.regeneration_per_day,
                    "last_advanced_day": source.last_advanced_day,
                },
                "inventory": sorted(inventory, key=lambda item: json.dumps(item, sort_keys=True)),
                "recipe": job.recipe.model_dump(mode="json"),
            })
            references.append({
                "manager": job.manager_id, "worker": job.worker_id,
                "organization_id": job.organization_id, "facility_id": job.facility_id,
                "contract_id": job.contract_id, "source_id": source_id,
            })
        initial_offers = [
            EnterpriseOffer.model_validate_json(row["offer_json"])
            for row in c.execute(
                "SELECT offer_json FROM enterprise_offers WHERE world_id=?",
                (world.world_id,),
            )
        ]
        notices = [dict(buyer=row["buyer_character_id"],
                        locality=row["location_id"], resource=row["resource_type"],
                        max_price_minor=row["max_price_minor"],
                        units_per_day=row["units_per_day"])
                   for row in c.execute(
                       """SELECT buyer_character_id,location_id,resource_type,
                                 max_price_minor,units_per_day
                          FROM household_demand_notices WHERE world_id=?
                          ORDER BY buyer_character_id,resource_type""",
                       (world.world_id,),
                   )]
    if set(invited_buyers) != {n["buyer"] for n in notices}:
        raise AssertionError("Invitation eligibility and actual local notices differ.")
    if len(invited_buyers) not in (6, 12):
        raise AssertionError("H6/H12 must only change food invitation eligibility.")
    canonical = {
        "world": world.world_id, "clock": world.simulation_time.isoformat(),
        "planned_days": planned_days,
        "harvest_reserve_batches": harvest_reserve_batches,
        "tick_seconds": world.tick_duration_seconds,
        # All persisted world policies, objects, geography and event-clock
        # starting fields matter. A changed feeding-relief coefficient must
        # fail P0/P20 matching, not disappear behind a partial hash.
        "world_state": persisted_world.model_dump(mode="json"),
        "scenario_policy": policy_configuration,
        "timed_physics": world.properties.get("timed_harvest_physics_v1"),
        "residents": people, "jobs": canonical_jobs, "invited_buyers": sorted(invited_buyers),
        "notices": notices,
        # Versioned public ordering and the real (possibly empty) market book
        # are frozen BEFORE the first fee-bearing offer. No future listing,
        # purchase or stock is required to match after treatment.
        "pre_treatment_offer_opportunities": market_order.opportunity_book(initial_offers),
    }
    return {
        "schema": "ace.paired_harvest_pre_offer.v3",
        "treatment_fee_minor": fee_minor,
        "matching_sha256": _canonical_hash(canonical),
        "matching": canonical,
        "raw_references": references,
        "identifier_note": "Raw UUIDs are independent DB handles; equal-price ranking uses the versioned public seller/initiative ordering, never an offer UUID.",
    }


def compare_fee_arms(p0: dict, p20: dict) -> dict:
    """Fail closed on any non-fee difference, including source and cash."""
    if p0["treatment_fee_minor"] != 0 or p20["treatment_fee_minor"] != 20:
        raise AssertionError("Expected P0 then P20.")
    if p0["matching"] != p20["matching"]:
        raise AssertionError("P0/P20 opening fixtures differ beyond harvest fee.")
    if p0["matching_sha256"] != p20["matching_sha256"]:
        raise AssertionError("Matching manifest hashes differ.")
    if (p0.get("schema") != "ace.paired_harvest_pre_offer.v3" or
            p20.get("schema") != "ace.paired_harvest_pre_offer.v3" or
            p0["matching_sha256"] != _canonical_hash(p0["matching"]) or
            p20["matching_sha256"] != _canonical_hash(p20["matching"])):
        raise AssertionError("Matching manifest schema/digest cannot be trusted.")
    public_policy = p0["matching"]["scenario_policy"].get("paired_market_public_order")
    if (not isinstance(public_policy, dict) or
            public_policy.get("schema") != POLICY_VERSION or
            public_policy.get("unknown_or_ambiguous_listing") != "reject" or
            public_policy.get("never_tie_break_by") !=
            ["offer_id", "stack_id", "created_at"] or
            public_policy.get("seller_slots") !=
            sorted(public_policy.get("seller_slots", [])) or
            len(set(public_policy["seller_slots"])) != 6):
        raise AssertionError("Missing or unsupported paired market order contract.")
    if "pre_treatment_offer_opportunities" not in p0["matching"]:
        raise AssertionError("Missing pre-treatment opportunity book.")
    return {
        "matched": True,
        "matching_kind": "normalized_pre_treatment_economic_contract",
        "sha256": p0["matching_sha256"],
        "only_intervention_in_matched_contract": "offered_fee_minor=0|20",
        "literal_raw_ids_equal": p0["raw_references"] == p20["raw_references"],
        "equal_price_seller_priority_uuid_independent": True,
        "future_equal_price_offer_tie_break_parity_verified": True,
        "future_opportunity_stock_or_purchase_parity_claimed": False,
        "market_priority_policy_schema": POLICY_VERSION,
        "identification_gate": (
            "Same public offers/price/seller imply same ranked opportunities; "
            "new post-treatment stock, income and voluntary choices may diverge. "
            "Independent-provider policies and true 30-day clock remain gated."
        ),
    }


def committed_economic_stages(store, world_id: str) -> dict:
    """Only persisted signed stages count; does NOT infer unit-level food ancestry."""
    with store._connect() as c:
        agreements = {
            r["agreement_id"]: HarvestServiceAgreement.model_validate_json(r["agreement_json"])
            for r in c.execute(
                "SELECT agreement_id,agreement_json FROM harvest_service_agreements_v1 WHERE world_id=?",
                (world_id,),
            )
        }
        receipts = []
        paid_total = grain_total = 0
        for row in c.execute(
            "SELECT * FROM harvest_service_payments_v1 WHERE world_id=? ORDER BY action_id",
            (world_id,),
        ):
            p = HarvestServicePayment.model_validate_json(row["receipt_json"])
            a = agreements.get(p.agreement_id)
            material_row = c.execute(
                "SELECT harvest_json FROM renewable_harvests WHERE harvest_id=?",
                (p.harvest_id,),
            ).fetchone()
            result_row = c.execute(
                "SELECT result_json FROM action_results WHERE action_id=? AND world_id=?",
                (p.action_id, world_id),
            ).fetchone()
            event_row = c.execute(
                "SELECT event_json FROM world_events WHERE event_id=? AND world_id=?",
                (p.harvest_event_id, world_id),
            ).fetchone()
            if a is None or material_row is None or result_row is None or event_row is None:
                raise AssertionError("Committed service lacks consent/action/material/event.")
            m = RenewableHarvest.model_validate_json(material_row["harvest_json"])
            action = json.loads(result_row["result_json"])
            event = json.loads(event_row["event_json"])
            if (a.status != "accepted" or a.accepted_at is None
                    or a.fee_minor != p.amount_minor
                    or a.worker_id != p.worker_id
                    or a.organization_id != p.organization_id
                    or m.harvest_id != p.harvest_id
                    or m.world_id != world_id
                    or m.organization_id != p.organization_id
                    or m.source_id != a.source_id
                    or not action["accepted"]
                    or event["correlation_id"] != p.action_id
                    or event["payload"]["harvest_id"] != p.harvest_id):
                raise AssertionError("Consent/action/finite material service provenance invalid.")
            if p.amount_minor == 0:
                if p.transaction_id is not None or p.debit_entry_id or p.credit_entry_id:
                    raise AssertionError("P0 service must not fabricate payroll.")
                if c.execute(
                    "SELECT 1 FROM economic_transactions WHERE world_id=? AND idempotency_key=?",
                    (world_id, f"harvest-pay:{p.action_id}"),
                ).fetchone():
                    raise AssertionError("P0 action has a hidden harvest-pay transaction.")
            elif p.amount_minor == 20:
                txrow = c.execute(
                    "SELECT transaction_json FROM economic_transactions WHERE transaction_id=?",
                    (p.transaction_id,),
                ).fetchone()
                entries = c.execute(
                    """SELECT entry_id,account_id,amount_minor FROM economic_ledger_entries
                       WHERE transaction_id=? AND world_id=?""",
                    (p.transaction_id, world_id),
                ).fetchall()
                if txrow is None or len(entries) != 2:
                    raise AssertionError("P20 must have exactly two ledger entries.")
                tx = json.loads(txrow["transaction_json"])
                employer_account, _ = _account(c, world_id, a.organization_id, "organization")
                worker_account, _ = _account(c, world_id, a.worker_id, "character")
                if (tx["reference_id"] != a.agreement_id
                        or tx["amount_minor"] != 20
                        or tx["kind"] != "wage_payment"
                        or tx["world_id"] != world_id
                        or tx["debit_account_id"] != employer_account
                        or tx["credit_account_id"] != worker_account
                        or p.employer_account_id != employer_account
                        or p.worker_account_id != worker_account
                        or {(x["entry_id"], x["account_id"], x["amount_minor"]) for x in entries}
                        != {(p.debit_entry_id, p.employer_account_id, -20),
                            (p.credit_entry_id, p.worker_account_id, 20)}):
                    raise AssertionError("P20 wage must be employer -20 / employee +20.")
                paid_total += 20
            else:
                raise AssertionError("Unregistered wage treatment in service receipt.")
            grain_total += m.quantity
            receipts.append({
                "action_id": p.action_id, "agreement_id": a.agreement_id,
                "worker_id": a.worker_id, "organization_id": a.organization_id,
                "source_id": a.source_id, "harvest_id": m.harvest_id,
                "material_quantity": m.quantity, "fee_minor": a.fee_minor,
                "transaction_id": p.transaction_id,
            })
        production = []
        for row in c.execute(
            """SELECT order_json FROM organization_production_orders
               WHERE world_id=? AND status='completed'""", (world_id,),
        ):
            order = json.loads(row["order_json"])
            costs = c.execute(
                """SELECT output_stack_id FROM organization_production_costs
                   WHERE world_id=? AND organization_id=? AND order_id=?""",
                (world_id, order["organization_id"], order["order_id"]),
            ).fetchone()
            events = [json.loads(x["event_json"]) for x in c.execute(
                "SELECT event_json FROM world_events WHERE world_id=?",
                (world_id,),
            )]
            if (order["completed_labor_seconds"] != order["required_labor_seconds"]
                    or costs is None
                    or not any(
                        event.get("payload", {}).get("order_id") == order["order_id"]
                        and event.get("payload", {}).get("output_stack_id") == costs["output_stack_id"]
                        and event.get("payload", {}).get("quantity") == order["recipe"]["output_quantity"]
                        for event in events
                    )):
                raise AssertionError("Completed production lacks real labor or output receipt.")
            production.append({"order_id": order["order_id"],
                               "organization_id": order["organization_id"],
                               "output_stack_id": costs["output_stack_id"],
                               "output_type": order["recipe"]["output_resource_type"],
                               "output_quantity": order["recipe"]["output_quantity"]})
        purchases = []
        for row in c.execute(
            """SELECT p.purchase_json,o.offer_json FROM enterprise_purchases p
               JOIN enterprise_offers o ON o.offer_id=p.offer_id
               WHERE p.world_id=?""", (world_id,),
        ):
            purchase = json.loads(row["purchase_json"])
            offer = json.loads(row["offer_json"])
            if purchase["buyer_organization_id"] is None and offer["resource_type"] == "flour":
                txrow = c.execute(
                    "SELECT transaction_json FROM economic_transactions WHERE transaction_id=? AND world_id=?",
                    (purchase["transaction_id"], world_id),
                ).fetchone()
                tx = json.loads(txrow["transaction_json"]) if txrow else None
                debits = c.execute(
                    """SELECT account_id,amount_minor FROM economic_ledger_entries
                       WHERE world_id=? AND transaction_id=?""",
                    (world_id, purchase["transaction_id"]),
                ).fetchall()
                wallet, _ = _account(c, world_id, purchase["buyer_character_id"], "character")
                seller, _ = _account(c, world_id, offer["seller_organization_id"], "organization")
                if (tx is None or purchase["amount_minor"] <= 0
                        or tx["kind"] != "enterprise_sale"
                        or tx["amount_minor"] != purchase["amount_minor"]
                        or tx["debit_account_id"] != wallet
                        or tx["credit_account_id"] != seller
                        or len(debits) != 2
                        or {(x["account_id"], x["amount_minor"]) for x in debits}
                        != {(wallet, -purchase["amount_minor"]),
                            (seller, purchase["amount_minor"])}):
                    raise AssertionError("Personal flour purchase lacks balanced real payment.")
                purchases.append({
                    "purchase_id": purchase["purchase_id"],
                    "buyer_id": purchase["buyer_character_id"],
                    "flour_quantity": purchase["quantity"],
                    "spent_minor": purchase["amount_minor"],
                    "transaction_id": purchase["transaction_id"],
                })
        meals = [dict(buyer_id=row["buyer_character_id"], day=row["local_day"],
                      quantity=row["quantity"])
                 for row in c.execute(
                     """SELECT buyer_character_id,local_day,quantity
                        FROM household_food_consumption
                        WHERE world_id=? AND resource_type='flour'
                        ORDER BY local_day,buyer_character_id""", (world_id,),
                 )]
        for buyer in {x["buyer_id"] for x in meals}:
            bought = sum(p["flour_quantity"] for p in purchases if p["buyer_id"] == buyer)
            eaten = sum(m["quantity"] for m in meals if m["buyer_id"] == buyer)
            if eaten > bought:
                raise AssertionError("Paid flour meals exceed buyer's real purchased units.")
        for receipt in receipts:
            agreement = agreements[receipt["agreement_id"]]
            if agreement.status != "accepted":
                raise AssertionError("Harvest without independent acceptance.")
        return {
            "schema": "ace.paid_harvest_committed_stages.v1",
            "offers_persisted": len(agreements),
            "accepted_agreements": sum(a.status == "accepted" for a in agreements.values()),
            "committed_harvests": len(receipts),
            "committed_grain_units": grain_total,
            "harvest_wage_minor": paid_total,
            "harvest_receipts": receipts,
            "completed_production_orders": len(production),
            "production_receipts": production,
            "paid_personal_flour_purchases": len(purchases),
            "flour_purchase_units": sum(x["flour_quantity"] for x in purchases),
            "flour_purchase_minor": sum(x["spent_minor"] for x in purchases),
            "purchase_receipts": purchases,
            "bought_and_consumed_flour_meals": len(meals),
            "meal_receipts": meals,
            "lineage_limit": "Stage receipts establish real operations, not a one-to-one harvest-to-meal unit genealogy.",
        }


# #168: a write-once, *pre-offer* binding of independent raw SQLite handles.
# The original matching digest omits UUIDs by design; it is NOT an attestation
# of their provenance. Capture the handles in SQLite before ecology/day 0 and
# before any offers, so a modified final registry cannot certify fake origins.
OPENING_REFS_CONTRACT = "ace.rc3_raw_preoffer_refs.v1"


def attest_rc3_raw_preoffer_references(store, world_id: str, manifest: dict) -> None:
    """Anchor the already-validated raw firm/source handles at fixture opening.

    Writes only observer/provenance metadata, not world state, ledger, stocks,
    Core time, or a domain action. Idempotent with exact values, never replaceable.
    """
    references = manifest["raw_references"]
    matching = manifest["matching"]
    digest = _canonical_hash({
        "contract": OPENING_REFS_CONTRACT,
        "world": world_id,
        "matching_sha256": manifest["matching_sha256"],
        "raw_references": references,
    })
    if (matching["world"] != world_id
            or len(references) != 6
            or len(matching["jobs"]) != 6
            or any(ref["manager"] != job["manager"]
                   or ref["worker"] != job["worker"]
                   for ref, job in zip(references, matching["jobs"]))):
        raise AssertionError("Unbound raw references cannot be pre-offer attested")
    with store._connect() as c:
        c.execute("BEGIN IMMEDIATE")
        c.execute("""CREATE TABLE IF NOT EXISTS rc3_opening_reference_attestations_v1 (
            world_id TEXT PRIMARY KEY,
            contract_version TEXT NOT NULL,
            matching_sha256 TEXT NOT NULL,
            references_json TEXT NOT NULL,
            attestation_sha256 TEXT NOT NULL
        )""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS rc3_opening_refs_no_update_v1
            BEFORE UPDATE ON rc3_opening_reference_attestations_v1
            BEGIN SELECT RAISE(ABORT, 'RC3 opening reference attestation is immutable'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS rc3_opening_refs_no_delete_v1
            BEFORE DELETE ON rc3_opening_reference_attestations_v1
            BEGIN SELECT RAISE(ABORT, 'RC3 opening reference attestation is immutable'); END""")
        row = c.execute(
            """SELECT contract_version,matching_sha256,references_json,attestation_sha256
               FROM rc3_opening_reference_attestations_v1 WHERE world_id=?""",
            (world_id,),
        ).fetchone()
        expected = (
            OPENING_REFS_CONTRACT, manifest["matching_sha256"],
            json.dumps(references, sort_keys=True, separators=(",", ":"), ensure_ascii=False),
            digest,
        )
        if row:
            if tuple(row) != expected:
                raise AssertionError("Restart has different pre-offer raw references")
            return
        world = store.load_world(world_id)
        if (world is None
                or world.model_dump(mode="json") != matching["world_state"]
                or world.simulation_tick != 0
                or world.simulation_time.isoformat() != matching["clock"]):
            raise AssertionError("Cannot retroactively attest elapsed RC3 opening")
        if c.execute(
            "SELECT 1 FROM harvest_service_agreements_v1 WHERE world_id=? LIMIT 1",
            (world_id,),
        ).fetchone() or c.execute(
            "SELECT 1 FROM enterprise_purchases WHERE world_id=? LIMIT 1",
            (world_id,),
        ).fetchone():
            raise AssertionError("Cannot attest after economic actions")
        c.execute(
            """INSERT INTO rc3_opening_reference_attestations_v1
               (world_id,contract_version,matching_sha256,references_json,attestation_sha256)
               VALUES (?,?,?,?,?)""", (world_id, *expected),
        )

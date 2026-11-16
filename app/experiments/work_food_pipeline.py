"""Observer-only diagnostic of executable work-to-food pipeline gates.

Called before each actual work opportunity. No actor identifiers or individual
snapshots are retained in output; the observer cannot authorize any action.
"""
from __future__ import annotations

from collections import Counter

from app.domain.enterprise import EnterpriseOffer
from app.domain.freight import FreightAgreement
from app.domain.organization import Organization, OrganizationFacility, OrganizationResourceStack
from app.simulation.enterprise_production_continuity import ProductionContinuityEngine


GATES = (
    ("inactive_contract", "contract"),
    ("facility_unavailable", "facility"),
    ("worker_away", "worker_here"),
    ("manager_away", "manager_here"),
    ("unfunded_payroll", "payroll"),
    ("new_orders_blocked", "orders_allowed"),
    ("facility_full", "capacity"),
    ("unreserved_inputs_missing", "inputs"),
    ("worker_body_unready", "body"),
)


def classify_work_gates(gates: dict[str, bool | None]) -> tuple[str, list[str]]:
    """A descriptive precedence order, not a claim of single causal failure."""
    if set(gates) != {key for _, key in GATES} or any(
        value is not None and type(value) is not bool for value in gates.values()
    ):
        raise ValueError("Expected exactly nine bool or unknown gates.")
    barriers = [label for label, key in GATES if gates[key] is False]
    return (barriers[0] if barriers else "ready_for_choice", barriers)


def _unreserved_local(c, organization_id, location, resource, unit):
    total = 0
    for row in c.execute(
        """SELECT stack_id, stack_json FROM organization_resources
           WHERE organization_id=? AND location_id=? AND resource_type=?""",
        (organization_id, location, resource),
    ):
        stack = OrganizationResourceStack.model_validate_json(row["stack_json"])
        if stack.unit != unit:
            continue
        reserved = c.execute(
            "SELECT COALESCE(SUM(quantity),0) n FROM organization_production_reservations WHERE stack_id=?",
            (stack.stack_id,),
        ).fetchone()["n"]
        offered = 0
        if c.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='enterprise_offers'"
        ).fetchone():
            offered = sum(
                EnterpriseOffer.model_validate_json(x["offer_json"]).remaining_quantity
                for x in c.execute(
                    "SELECT offer_json FROM enterprise_offers WHERE stack_id=? AND status='active'",
                    (stack.stack_id,),
                )
            )
        freight = 0
        if c.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='freight_agreements'"
        ).fetchone():
            freight = sum(
                agreement.quantity
                for x in c.execute(
                    "SELECT agreement_json FROM freight_agreements WHERE status IN ('offered','funded')"
                )
                if (agreement := FreightAgreement.model_validate_json(x["agreement_json"])).stack_id == stack.stack_id
            )
        free = stack.quantity - int(reserved) - offered - freight
        if free < 0:
            raise AssertionError("Reservations exceed physical local inventory.")
        total += free
    return total


class WorkFoodPipelineAudit:
    """Private store inputs, anonymous aggregate output, read-only SQL."""

    def __init__(self, store, world_id: str, wage_minor: int = 100):
        if not world_id or type(wage_minor) is not int or wage_minor <= 0:
            raise ValueError("A world and positive payable wage are required.")
        self.store = store
        self.world_id = world_id
        self.wage_minor = wage_minor
        self.primary = Counter()
        self.overlapping = Counter()
        self.states = Counter()

    def observe(self, job, people: dict, at) -> None:
        worker, manager = people[job.worker_id], people[job.manager_id]
        if worker.world_id != self.world_id or manager.world_id != self.world_id:
            raise ValueError("Cross-world work observation is forbidden.")
        with self.store._connect() as c:
            row = c.execute(
                "SELECT organization_json FROM organizations WHERE organization_id=? AND world_id=?",
                (job.organization_id, self.world_id),
            ).fetchone()
            if row is None:
                raise ValueError("Workplace organization not in observed world.")
            org = Organization.model_validate_json(row["organization_json"])
            contract = c.execute(
                """SELECT status,worker_character_id FROM employment_contracts
                   WHERE contract_id=? AND world_id=?""",
                (job.contract_id, self.world_id),
            ).fetchone()
            row = c.execute(
                """SELECT facility_json FROM organization_facilities
                   WHERE facility_id=? AND organization_id=? AND world_id=? AND active=1""",
                (job.facility_id, job.organization_id, self.world_id),
            ).fetchone()
            facility = OrganizationFacility.model_validate_json(row["facility_json"]) if row else None
            facility_usable = bool(
                facility and (not job.recipe.required_facility_type
                              or facility.facility_type == job.recipe.required_facility_type)
            )
            treasury = c.execute(
                "SELECT balance_minor FROM economic_accounts WHERE account_id=? AND world_id=?",
                (org.treasury_account_id, self.world_id),
            ).fetchone()
            orders_allowed = ProductionContinuityEngine._status(
                c, self.world_id, job.organization_id, at
            ).new_orders_allowed
            if facility_usable:
                occupied = c.execute(
                    "SELECT COUNT(*) n FROM organization_production_orders WHERE facility_id=? AND status='active'",
                    (job.facility_id,),
                ).fetchone()["n"]
                requirements = Counter()
                for req in job.recipe.inputs:
                    requirements[(req.resource_type, req.unit)] += req.quantity
                inputs_free = all(
                    _unreserved_local(c, job.organization_id, facility.location_id, resource, unit) >= qty
                    for (resource, unit), qty in requirements.items()
                )
            else:
                occupied = None
                inputs_free = None
        gates = {
            "contract": bool(contract and contract["status"] == "active"
                             and contract["worker_character_id"] == job.worker_id),
            "facility": facility_usable,
            "worker_here": worker.body.location_id == facility.location_id if facility else None,
            "manager_here": manager.body.location_id == facility.location_id if facility else None,
            "payroll": bool(treasury and treasury["balance_minor"] >= self.wage_minor),
            "orders_allowed": orders_allowed,
            "capacity": occupied < facility.parallel_order_capacity if occupied is not None else None,
            "inputs": inputs_free,
            "body": worker.body.energy >= 0.2 and worker.body.hunger <= 0.9,
        }
        primary, barriers = classify_work_gates(gates)
        self.primary[primary] += 1
        self.overlapping.update(barriers)
        for key in ("body", "inputs", "payroll"):
            self.states[key] += int(gates[key] is True)

    def summary(self) -> dict:
        observed = sum(self.primary.values())
        return {
            "observed_workplaces": observed,
            "primary_reasons": dict(sorted(self.primary.items())),
            "cooccurring_barriers": dict(sorted(self.overlapping.items())),
            "ready_for_choice": self.primary["ready_for_choice"],
            "body_ready": self.states["body"],
            "inputs_ready": self.states["inputs"],
            "payroll_ready": self.states["payroll"],
        }


def summarize_work_food_pipeline(days: list[dict]) -> dict:
    if not days:
        raise ValueError("At least one daily pipeline snapshot is required.")
    if any(day["day"] != n for n, day in enumerate(days, 1)):
        raise AssertionError("Daily pipeline timeline must be ordered.")

    def aggregate(rows):
        primary, overlap, totals = Counter(), Counter(), Counter()
        for day in rows:
            s = day["work_food_feasibility"]
            if s is None or sum(s["primary_reasons"].values()) != s["observed_workplaces"]:
                raise AssertionError("Invalid or missing work-stage partition.")
            primary.update(s["primary_reasons"])
            overlap.update(s["cooccurring_barriers"])
            for key in ("observed_workplaces", "ready_for_choice", "body_ready",
                        "inputs_ready", "payroll_ready"):
                totals[key] += s[key]
            for key in ("work_opportunities_issued", "work_completed", "paid_orders",
                        "flour_eaten", "harvested", "new_offers", "voluntary_work_declines",
                        "production_unavailable", "work_refusal_physiology"):
                totals[key] += day[key]
            reach = day["purchase_reachability"]
            if reach:
                for key in ("no_local_flour_offer", "unaffordable_local_flour",
                            "affordable_local_flour"):
                    totals[key] += reach["purchase_opportunity_categories"][key]
        return {**dict(totals), "primary_reasons": dict(sorted(primary.items())),
                "cooccurring_barriers": dict(sorted(overlap.items()))}

    return {
        "overall": aggregate(days),
        "last_ten_days": aggregate(days[-10:]),
        "limitations": [
            "Observed immediately before each actual attempt, not a forecast of a shift.",
            "Primary precedence is descriptive; simultaneous barriers remain recorded.",
            "Ready is not consent or a completed work action.",
            "Affordable local offers are later actor-local observations, not guaranteed trades.",
            "No individual actor trace or global observer knowledge enters decision providers.",
        ],
    }

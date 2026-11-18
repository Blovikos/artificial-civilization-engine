"""RC3 (#160) fail-closed, READ-ONLY independent opening-fixture matching.

Inputs are six-firm renewable_trial(..., transactional_world_time_setup=True)
pre-offer manifests, captured before zero-day ecology or any treatment decision.
Never compare post-treatment outcomes or assume that a public offer is a sale.
"""
from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import json
from collections.abc import Mapping

from app.experiments.paired_market_opportunities import POLICY_VERSION
from app.experiments.paid_harvest_economic_audit import compare_fee_arms


SCHEMA = "ace.rc3_economic_opening_prescreen.v1"
ARMS = {
    "V3-U12": (0, 12, 6),
    "V3-P12": (20, 12, 6),
    "V3-U6": (0, 6, 6),
    "V3-P6": (20, 6, 6),
    "V3-P12-R0": (20, 12, 0),
}
# Direction matters: the second arm differs only by the declared treatment.
PAIRS = (
    ("V3-U12", "V3-P12", "offered_fee"),
    ("V3-U6", "V3-P6", "offered_fee"),
    ("V3-U6", "V3-U12", "invitation"),
    ("V3-P6", "V3-P12", "invitation"),
    ("V3-P12-R0", "V3-P12", "renewal"),
)


# Prospectively copied from Research PR #157 RC3 candidate fixed trial arguments.
# Different shared laws are NOT a valid "matched" RC3 control.
RC3_FIXED_POLICY = {
    "days": 30, "adaptive": True, "individual_households": True,
    "individual_work_and_harvest": True, "learn_paid_work": False,
    "learn_livelihood_plans": False, "harvest_feasibility_audit": False,
    "work_food_pipeline_audit": False, "nutrition_readiness_audit": False,
    "care_clock_audit": False, "harvest_reserve_batches": 4,
    "food_capacity_profile": "dense-meals", "recovery_order": "sorted",
    "enforce_attendance": False, "individual_recovery": True,
    "finite_community_food": True, "coordinated_labor_market": True,
    "workforce_departure_day": None, "sequential_care": True,
    "community_meals_per_location": 0, "paid_morning_care": True,
    "paid_food_world_time": True, "paid_food_postmeal_rest": False,
    "afternoon_paid_meals": False, "prework_paid_market": False,
    "learn_local_food_shortages": False, "prework_flour_listing": False,
    "keep_afternoon_flour_listing": False, "afternoon_fresh_flour_only": False,
    "postpayroll_paid_market": False, "household_food_reserve_days": 0,
    "household_protected_cash_minor": 0, "adaptive_initial_price_minor": 95,
    "afternoon_purchase_order": "sorted", "afternoon_purchase_role_audit": False,
    "opening_flour_per_mill": 0, "opening_wallet_minor": 100,
    "adaptive_flour_price_minor": None, "firm_cash_discipline": True,
    "firm_crisis_management": False, "strict_persisted_clock": False,
    "transactional_world_time_setup": True,
}
RC3_PROVIDERS = {
    "resident": {
        "implementation": "NeedsAwareHarvestProvider + built-in household/care",
        "configuration": "built-in",
    },
    "enterprise": {
        "implementation": "OwnCashAdaptiveProvider/OwnFirmRecoveryProvider (scenario selected)",
        "configuration": "built-in",
    },
}
RC3_PHYSICS = {"grain|units": {
    "seconds_per_unit": 600, "max_duration_seconds": 3600,
    "labor_intensity": 0.5, "minimum_health": 0.3,
    "minimum_energy": 0.1, "maximum_hunger": 0.9,
    "maximum_thirst": 0.9, "maximum_acute_fatigue": 0.9,
}}

def _hash(data):
    return sha256(json.dumps(data, sort_keys=True, separators=(",", ":"),
                             ensure_ascii=False).encode("utf-8")).hexdigest()


def _difference(a, b, path="matching"):
    """Field-level diagnostic; NEVER dump private resident values."""
    if type(a) is not type(b):
        return path
    if isinstance(a, dict):
        for key in sorted(set(a) | set(b)):
            sub = f"{path}.{key}"
            if key not in a or key not in b:
                return sub
            difference = _difference(a[key], b[key], sub)
            if difference:
                return difference
    elif isinstance(a, list):
        if len(a) != len(b):
            return path + ".length"
        for i, (x, y) in enumerate(zip(a, b)):
            difference = _difference(x, y, f"{path}[{i}]")
            if difference:
                return difference
    elif a != b:
        return path
    return None


def _check_arm(arm: str, manifest: dict):
    fee, invitations, regen = ARMS[arm]
    if not isinstance(manifest, dict) or manifest.get("schema") != "ace.paired_harvest_pre_offer.v3":
        raise AssertionError(f"{arm}: unsupported pre-offer manifest schema")
    canonical = manifest.get("matching")
    if not isinstance(canonical, dict) or manifest.get("matching_sha256") != _hash(canonical):
        raise AssertionError(f"{arm}: untrusted pre-offer manifest digest")
    if manifest.get("treatment_fee_minor") != fee or type(manifest.get("treatment_fee_minor")) is not int:
        raise AssertionError(f"{arm}: unexpected offered fee")
    policy = canonical.get("scenario_policy", {})
    if not isinstance(policy, dict) or (policy.get("study_food_invites"),
            policy.get("regeneration_per_day"), policy.get("days"),
            policy.get("transactional_world_time_setup")) != (invitations, regen, 30, True):
        raise AssertionError(f"{arm}: unapproved treatment or non-v3 study policy")
    for field, expected in RC3_FIXED_POLICY.items():
        difference = (None if field in policy else f"matching.scenario_policy.{field}")
        if difference is None:
            difference = _difference(policy[field], expected, f"matching.scenario_policy.{field}")
        if difference:
            raise AssertionError(f"{arm}: unapproved RC3 fixed field {difference}")
    for name, expected in (("providers", RC3_PROVIDERS),):
        difference = _difference(policy.get(name), expected, f"matching.scenario_policy.{name}")
        if difference:
            raise AssertionError(f"{arm}: unapproved RC3 provider {difference}")
    if type(policy.get("initial_fatigue")) is not bool or type(policy.get("seed")) is not int:
        raise AssertionError(f"{arm}: missing RC3 blocked seed/body stratum")
    difference = _difference(canonical.get("timed_physics"), RC3_PHYSICS,
                             "matching.timed_physics")
    if difference:
        raise AssertionError(f"{arm}: unapproved fixed harvest physics at {difference}")
    if canonical.get("world_state", {}).get("properties", {}).get("paid_flour_hunger_relief") != 0.85:
        raise AssertionError(
            f"{arm}: unapproved physical nutrition at matching.world_state.properties.paid_flour_hunger_relief"
        )
    if (policy.get("timed_harvest_fee_minor") is not None or
            policy.get("paired_market_public_order", {}).get("schema") != POLICY_VERSION):
        # Fee deliberately excluded from canonical policy, not ignored as an uncontrolled flag.
        raise AssertionError(f"{arm}: missing UUID-free public ordering or leaked fee")
    public = policy["paired_market_public_order"]
    if (public.get("never_tie_break_by") != ["offer_id", "stack_id", "created_at"] or
            public.get("unknown_or_ambiguous_listing") != "reject" or
            len(public.get("seller_slots", [])) != 6 or
            len(set(public["seller_slots"])) != 6):
        raise AssertionError(f"{arm}: public seller tie policy is not frozen")
    jobs, residents = canonical.get("jobs"), canonical.get("residents")
    if not isinstance(jobs, list) or len(jobs) != 6 or not isinstance(residents, list) or len(residents) != 12:
        raise AssertionError(f"{arm}: not a twelve-body, six-firm opening fixture")
    ids = {p["actor"] for p in residents}
    if ids != {f"resident-{i:03d}" for i in range(12)}:
        raise AssertionError(f"{arm}: missing or duplicated independent resident")
    managers = {j["manager"] for j in jobs}
    workers = {j["worker"] for j in jobs}
    if (len(managers) != 6 or len(workers) != 6 or managers & workers or
            managers | workers != ids):
        raise AssertionError(f"{arm}: independent manager and worker rights absent")
    if (any(p["wallet_minor"] != 100 or "private_control_sha256" not in p
            for p in residents) or any(
            j["roles"].get(j["manager"]) not in ("manager", "founder")
            or j["roles"].get(j["worker"]) != "worker"
            or j["contract"]["status"] != "active"
            or j["treasury_minor"] != 2300
            or j["worker_wallet_minor"] != 100
            or j["source"]["opening"] != 6
            or j["source"]["available"] != 6
            or j["source"]["capacity"] != 12
            or j["source"]["last_advanced_day"] != -1
            or j["source"]["regeneration_per_day"] != regen
            for j in jobs)):
        raise AssertionError(f"{arm}: ledger, employment or finite opening stock invalid")
    if sum(p["wallet_minor"] for p in residents) + sum(
            j["treasury_minor"] for j in jobs) != 15000:
        raise AssertionError(f"{arm}: unauthorized opening cash")
    expected_invited = {x for job in (jobs[:3] if invitations == 6 else jobs)
                        for x in (job["manager"], job["worker"])}
    if canonical.get("invited_buyers") != sorted(expected_invited):
        raise AssertionError(f"{arm}: H6/H12 invitation not restricted to public firm slots")
    notices = canonical.get("notices")
    if not isinstance(notices, list) or len(notices) != invitations or {
            n["buyer"] for n in notices} != expected_invited or any(
            n["resource"] != "flour" for n in notices):
        raise AssertionError(f"{arm}: invitation does not match public local notices")
    if canonical.get("pre_treatment_offer_opportunities") != []:
        raise AssertionError(f"{arm}: RC3 requires zero initial retail listings")
    if (canonical.get("planned_days") != 30 or
            canonical.get("clock") != "2035-01-01T00:00:00+00:00"):
        raise AssertionError(f"{arm}: unapproved opening world/UTC horizon")
    references = manifest.get("raw_references", [])
    keys = ("manager", "worker", "organization_id", "facility_id", "contract_id", "source_id")
    if (not isinstance(references, list) or len(references) != 6
            or any(not isinstance(r, dict) or set(r) != set(keys)
                   or any(not isinstance(r[k], str) or not r[k] for k in keys)
                   for r in references)
            or any(len({r[name] for r in references}) != 6
                   for name in keys)):
        raise AssertionError(f"{arm}: duplicated or absent real firm/source references")
    if any((r["manager"], r["worker"]) != (j["manager"], j["worker"])
           for r, j in zip(references, jobs)):
        raise AssertionError(f"{arm}: raw references conflict with pre-offer public firm slots")


def _normalized(canonical: dict, aspect: str) -> dict:
    value = deepcopy(canonical)
    if aspect == "invitation":
        value.pop("invited_buyers")
        value.pop("notices")
        value["scenario_policy"]["study_food_invites"] = "<invitation>"
    elif aspect == "renewal":
        value["scenario_policy"]["regeneration_per_day"] = "<renewal>"
        for job in value["jobs"]:
            job["source"]["regeneration_per_day"] = "<renewal>"
    return value


def compare_rc3_opening_arms(manifests: Mapping[str, dict]) -> dict:
    """Assert all five independently initialized fixtures, before outcomes.

    P: fee only. H: public notices/invitation eligibility only. R: renewal
    policy and rate only, NEVER opening inventory or resources. Reject
    unregistered mutations with precise field paths, not private values.
    """
    if not isinstance(manifests, Mapping) or set(manifests) != set(ARMS):
        raise AssertionError("RC3 requires exactly the five registered opening arms")
    for arm in ARMS:
        _check_arm(arm, manifests[arm])
    comparisons = []
    for left_name, right_name, treatment in PAIRS:
        left, right = manifests[left_name], manifests[right_name]
        a, b = left["matching"], right["matching"]
        if treatment == "offered_fee":
            # Diagnose the first changed field before the legacy aggregate
            # comparator, which otherwise emits only "beyond harvest fee".
            difference = _difference(a, b)
            if difference:
                raise AssertionError(
                    f"{left_name}/{right_name}: non-{treatment} opening mismatch at {difference}"
                )
            compare_fee_arms(left, right)
            normalized_a, normalized_b = a, b
        else:
            normalized_a = _normalized(a, treatment)
            normalized_b = _normalized(b, treatment)
            if treatment == "invitation":
                short = {r["buyer"]: r for r in a["notices"]}
                long = {r["buyer"]: r for r in b["notices"]}
                if any(long.get(buyer) != notice for buyer, notice in short.items()):
                    raise AssertionError(f"{left_name}/{right_name}: H6 changed an existing public notice")
        difference = _difference(normalized_a, normalized_b)
        if difference:
            raise AssertionError(
                f"{left_name}/{right_name}: non-{treatment} opening mismatch at {difference}"
            )
        if _hash(normalized_a) != _hash(normalized_b):
            raise AssertionError(f"{left_name}/{right_name}: canonical type/value mismatch")
        comparisons.append({
            "left": left_name, "right": right_name,
            "only_allowed_difference": treatment,
            "matched": True,
            "normalized_sha256": _hash(normalized_a),
            "opening_listings": len(a["pre_treatment_offer_opportunities"]),
        })
    return {
        "schema": SCHEMA,
        "matched": True,
        "pair_count": len(comparisons),
        "pairs": comparisons,
        "scope": "opening authoritative fixtures before any decision, not post-treatment parity",
        "fee_identification": "offered-fee total transfer effect; provider is currently fee-blind",
        "equal_price_scope": "UUID-free public priority policy only; real later listings need separate test",
    }


def verify_rc3_preoffer_raw_references(store, world_id: str, manifest: dict) -> str:
    """Verify the *historically anchored* independent UUIDs against real SQLite.

    Crucial: final-day organizations/contracts/sources alone do not prove
    opening identity. The anchor was written only at the pre-offer fixture
    boundary and is append-only. A missing anchor is an engineering HOLD.
    This is an auditor-only read; no actor receives private/global evidence.
    """
    import sqlite3

    from app.domain.economy import EconomicAccount
    from app.domain.labor import EmploymentContract
    from app.domain.organization import Organization, OrganizationFacility
    from app.simulation.renewable_resources import RenewableSource
    from app.experiments.paid_harvest_economic_audit import (
        OPENING_REFS_CONTRACT, _canonical_hash,
    )

    matching = manifest["matching"]
    refs = manifest["raw_references"]
    if matching["world"] != world_id:
        raise AssertionError("Raw pre-offer binding is from a foreign world")
    expected_digest = _canonical_hash({
        "contract": OPENING_REFS_CONTRACT, "world": world_id,
        "matching_sha256": manifest["matching_sha256"],
        "raw_references": refs,
    })
    with store._connect() as c:
        try:
            rows = c.execute(
                """SELECT contract_version,matching_sha256,references_json,attestation_sha256
                   FROM rc3_opening_reference_attestations_v1 WHERE world_id=?""",
                (world_id,),
            ).fetchall()
        except sqlite3.OperationalError as error:
            raise AssertionError("No trusted pre-offer raw reference attestation") from error
        if len(rows) != 1:
            raise AssertionError("Missing or duplicated opening reference attestation")
        row = rows[0]
        if (row["contract_version"] != OPENING_REFS_CONTRACT
                or row["matching_sha256"] != manifest["matching_sha256"]
                or row["attestation_sha256"] != expected_digest
                or row["references_json"] != json.dumps(
                    refs, sort_keys=True, separators=(",", ":"), ensure_ascii=False
                )):
            raise AssertionError("Forged or modified RC3 raw opening reference binding")

        # An authoritative immutable dispatcher plan independently captures
        # which worker and manager could act for each real organization.
        plan = c.execute(
            """SELECT phase,operation,actor_id,organization_id
               FROM v3_economic_slot_plan WHERE world_id=?""",
            (world_id,),
        ).fetchall()
        for phase, op in (("harvest", "harvest"), ("work", "work"),
                          ("prework_market", "list"), ("postwork_market", "list")):
            actual = sorted((p["actor_id"], p["organization_id"])
                            for p in plan if p["phase"] == phase and p["operation"] == op)
            expected = sorted((ref["worker"] if op != "list" else ref["manager"],
                               ref["organization_id"]) for ref in refs)
            if actual != expected:
                raise AssertionError("Raw firm ownership differs from immutable dispatcher plan")

        # Final persisted identities are a second, independent consistency
        # check, not a substitute for the earlier pre-offer attestation.
        for slot, (ref, job) in enumerate(zip(refs, matching["jobs"])):
            if (ref["worker"] != job["worker"] or ref["manager"] != job["manager"]
                    or job["roles"].get(ref["worker"]) != "worker"
                    or job["roles"].get(ref["manager"]) not in ("founder", "manager")):
                raise AssertionError(f"Opening raw worker/manager slot mismatch: {slot}")
            org_row = c.execute(
                "SELECT organization_json FROM organizations WHERE world_id=? AND organization_id=?",
                (world_id, ref["organization_id"]),
            ).fetchone()
            fac_row = c.execute(
                """SELECT facility_json FROM organization_facilities
                   WHERE world_id=? AND organization_id=? AND facility_id=?""",
                (world_id, ref["organization_id"], ref["facility_id"]),
            ).fetchone()
            contract_row = c.execute(
                """SELECT contract_json FROM employment_contracts
                   WHERE world_id=? AND contract_id=? AND worker_character_id=?""",
                (world_id, ref["contract_id"], ref["worker"]),
            ).fetchone()
            source_row = c.execute(
                "SELECT source_json FROM renewable_sources WHERE world_id=? AND source_id=?",
                (world_id, ref["source_id"]),
            ).fetchone()
            if any(r is None for r in (org_row, fac_row, contract_row, source_row)):
                raise AssertionError(f"Absent or foreign opening raw entity: firm slot {slot}")
            org = Organization.model_validate_json(org_row["organization_json"])
            facility = OrganizationFacility.model_validate_json(fac_row["facility_json"])
            contract = EmploymentContract.model_validate_json(contract_row["contract_json"])
            source = RenewableSource.model_validate_json(source_row["source_json"])

            # Trust neither organization/contract JSON nor an account UUID on
            # its own. The actual economic_accounts row is authoritative for
            # ownership and must agree with its persisted JSON representation.
            # Keep this a read-only final-registry check, not a reconstruction
            # of the immutable pre-offer anchor.
            def verify_account(account_id: str, owner_id: str, kind: str) -> None:
                account_row = c.execute(
                    """SELECT account_id,world_id,owner_id,account_type,currency,
                              balance_minor,allow_overdraft,account_json
                       FROM economic_accounts WHERE account_id=?""",
                    (account_id,),
                ).fetchone()
                if account_row is None:
                    raise AssertionError(f"Missing {kind} account: firm slot {slot}")
                try:
                    account = EconomicAccount.model_validate_json(
                        account_row["account_json"]
                    )
                except ValueError as error:
                    raise AssertionError(
                        f"Corrupt {kind} account JSON: firm slot {slot}"
                    ) from error
                if (account_row["account_id"] != account_id
                        or account_row["world_id"] != world_id
                        or account_row["owner_id"] != owner_id
                        or account_row["account_type"] != kind
                        or account_row["currency"] != org.currency
                        or account.account_id != account_id
                        or account.world_id != world_id
                        or account.owner_id != owner_id
                        or account.account_type.value != kind
                        or account.currency != org.currency
                        or account.balance_minor != account_row["balance_minor"]
                        or int(account.allow_overdraft) != account_row["allow_overdraft"]):
                    raise AssertionError(
                        f"Raw {kind} account ownership/linkage mismatch: firm slot {slot}"
                    )

            verify_account(org.treasury_account_id, ref["organization_id"], "organization")
            verify_account(contract.worker_account_id, ref["worker"], "character")
            if (org.organization_id != ref["organization_id"]
                    or org.world_id != world_id
                    or org.currency != job["currency"]
                    or facility.facility_id != ref["facility_id"]
                    or facility.world_id != world_id
                    or facility.organization_id != ref["organization_id"]
                    or facility.location_id != job["locality"]
                    or facility.facility_type != job["facility_type"]
                    or contract.contract_id != ref["contract_id"]
                    or contract.world_id != world_id
                    or contract.worker_character_id != ref["worker"]
                    or contract.employer_character_id != ref["manager"]
                    or contract.employer_organization_id != ref["organization_id"]
                    or contract.employer_account_id != org.treasury_account_id
                    or contract.location_id != facility.location_id
                    or contract.currency != org.currency
                    or source.source_id != ref["source_id"]
                    or source.world_id != world_id
                    or source.location_id != facility.location_id
                    or source.resource_type != job["source"]["resource"]
                    or source.unit != job["source"]["unit"]
                    or source.opening_quantity != job["source"]["opening"]
                    or source.capacity != job["source"]["capacity"]
                    or source.regeneration_per_day != job["source"]["regeneration_per_day"]):
                raise AssertionError(f"Persisted raw entity linkage mismatch: firm slot {slot}")
    return expected_digest

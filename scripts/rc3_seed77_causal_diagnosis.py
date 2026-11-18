"""#169: bounded single already-exposed seed77 RC3 observational causal waterfall.

Recreate exactly the publicly exposed deterministic RC3 E1.0/H12/P20/R6 world,
using real six-firm domain dispatcher. Five independent arms are created only
as untouched pre-offer fixtures; only one arm is advanced. Read-only auditor
observes *before* decisions, but never passes global data to actor providers.
No cohorts, no additional stock/cash, no post-hoc provider interventions.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import timedelta
import csv
import json
from pathlib import Path
import subprocess
import tempfile

from qa_rc3_one_world import build, MAX_STEPS
from app.experiments.rc3_economic_prescreen import ARMS, compare_rc3_opening_arms
from app.experiments.rc3_economic_receipts import audited_rc3_economic_joins
from app.experiments.rc3_study_evidence import export_rc3_joined_one_world
from app.experiments.v3_dispatch import next_slot
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.causal_time import V3_START_UTC, V3_END_UTC

ROOT = Path("rc3-169-evidence")
RESIDENTS = tuple(f"resident-{i:03d}" for i in range(12))
PHASES = ("care", "harvest", "prework_market", "work", "postwork_market")
STATUS = "EXPOSED_ENGINEERING_OBSERVATION_NOT_CAUSAL_ESTIMATE"


def _actor_slot(actor):
    return "person-" + actor.rsplit("-", 1)[-1]


def _body(store, actor):
    person = store.load_character(actor)
    return {
        "resident_pseudonym": _actor_slot(actor),
        "hunger": person.body.hunger, "energy": person.body.energy,
        "acute_fatigue": person.body.physical_condition.acute_fatigue,
    }


def _all_bodies(store):
    return [_body(store, actor) for actor in RESIDENTS]


def _local_purchase_facts(dispatcher, actor, day):
    # Authorized auditor-only point-in-time observation of exactly the same
    # request created for the real actor; NEVER fed back into their provider.
    request = dispatcher.economic.household._request(dispatcher.world_id, actor, day)
    local = [
        o for o in request.offers
        if o.location_id == request.location_id and o.resource_type == "flour"
        and o.unit == "units" and o.remaining_quantity > 0
    ]
    affordable = [o for o in local if o.unit_price_minor <= request.wallet_minor]
    return {
        "local_stocked_offers": len(local),
        "affordable_offers": len(affordable),
        "unaffordable_offers": len(local) - len(affordable),
        "paid_flour_already_owned": request.owned_paid_flour,
        "wallet_can_pay_cheapest": bool(affordable),
        "hunger": request.hunger,
        # Do not export actor wallets, locations, offer UUIDs, or private plans.
    }


def _work_facts(dispatcher, fixture, org):
    job = next(j for j in fixture.jobs if j.organization_id == org)
    worker = fixture.store.load_character(job.worker_id)
    manager = fixture.store.load_character(job.manager_id)
    with fixture.store._connect() as c:
        f = c.execute(
            "SELECT location_id,active FROM organization_facilities WHERE facility_id=?",
            (job.facility_id,),
        ).fetchone()
        treasury = c.execute(
            """SELECT balance_minor FROM economic_accounts
               WHERE world_id=? AND owner_id=? AND account_type='organization'""",
            (fixture.world.world_id, org),
        ).fetchone()
        contract = c.execute(
            "SELECT contract_json FROM employment_contracts WHERE contract_id=?",
            (job.contract_id,),
        ).fetchone()
    return {
        "worker": _actor_slot(job.worker_id),
        "worker_hunger": worker.body.hunger,
        "worker_energy": worker.body.energy,
        "worker_acute_fatigue": worker.body.physical_condition.acute_fatigue,
        "worker_hunger_gate": worker.body.hunger > 0.9,
        "worker_energy_gate": worker.body.energy < 0.2,
        "worker_at_workplace": bool(f and worker.body.location_id == f["location_id"]),
        "manager_at_workplace": bool(f and manager.body.location_id == f["location_id"]),
        "facility_active": bool(f and f["active"]),
        "payroll_100_minor_affordable": bool(treasury and treasury["balance_minor"] >= 100),
        "contract_present": contract is not None,
    }


def _harvest_facts(dispatcher, fixture, org):
    job = next(j for j in fixture.jobs if j.organization_id == org)
    source_id = dispatcher.economic.sources[org]
    source = dispatcher.economic.nature.get_source(source_id)
    worker = fixture.store.load_character(job.worker_id)
    manager = fixture.store.load_character(job.manager_id)
    return {
        "worker": _actor_slot(job.worker_id),
        "worker_hunger": worker.body.hunger,
        "worker_energy": worker.body.energy,
        "worker_acute_fatigue": worker.body.physical_condition.acute_fatigue,
        "worker_provider_hunger_gate": worker.body.hunger > 0.95,
        "worker_provider_energy_gate": worker.body.energy < 0.2,
        "physical_hunger_gate": worker.body.hunger > 0.9,
        "manager_provider_hunger_gate": manager.body.hunger > 0.95,
        "manager_provider_energy_gate": manager.body.energy < 0.2,
        "source_available": source.available_quantity,
        "source_day_advanced": source.last_advanced_day,
    }


def _pre_slot(dispatcher, fixture, ap, token):
    if ap.phase == "care":
        actor = token
        return "care", _actor_slot(actor), _body(fixture.store, actor)
    if not token or not token.startswith("econ:"):
        return None
    with fixture.store._connect() as c:
        slot = c.execute(
            """SELECT operation,actor_id,organization_id
               FROM v3_economic_slot_plan WHERE world_id=? AND phase=? AND ordinal=?""",
            (fixture.world.world_id, ap.phase, int(token[5:])),
        ).fetchone()
    if slot is None:
        raise AssertionError("Absent real economic decision plan")
    operation = slot["operation"]
    actor = slot["actor_id"]
    if operation == "buy":
        facts = _local_purchase_facts(dispatcher, actor, ap.day)
    elif operation == "eat":
        facts = _local_purchase_facts(dispatcher, actor, ap.day)
    elif operation == "work":
        facts = _work_facts(dispatcher, fixture, slot["organization_id"])
    elif operation == "harvest":
        facts = _harvest_facts(dispatcher, fixture, slot["organization_id"])
    else:
        facts = {"manager": _actor_slot(actor)}
    return operation, _actor_slot(actor), facts


def _source_days(store, manifests, joins, world_id):
    refs = manifests["V3-P12"]["raw_references"]
    slots = {r["source_id"]: k for k, r in enumerate(refs)}
    opening = {r["source_id"]: manifests["V3-P12"]["matching"]["jobs"][k]["source"]["opening"]
               for k, r in enumerate(refs)}
    regen = defaultdict(int)
    harvest = defaultdict(int)
    with store._connect() as c:
        for row in c.execute(
            """SELECT source_id,day,generated_quantity
               FROM renewable_regeneration WHERE source_id IN
               (SELECT source_id FROM renewable_sources WHERE world_id=?)""",
            (world_id,),
        ):
            regen[(row["day"], row["source_id"])] += row["generated_quantity"]
        for row in c.execute(
            """SELECT source_id,day,harvest_json FROM renewable_harvests
               WHERE source_id IN (SELECT source_id FROM renewable_sources WHERE world_id=?)""",
            (world_id,),
        ):
            harvest[(row["day"], row["source_id"])] += json.loads(row["harvest_json"])["quantity"]

    days = []
    for day in range(30):
        by_firm = []
        for source_id, slot in sorted(slots.items(), key=lambda x: x[1]):
            initial, generated, used = (
                opening[source_id], regen[(day, source_id)], harvest[(day, source_id)]
            )
            ending = initial + generated - used
            if ending < 0:
                raise AssertionError("Source conservation goes negative")
            by_firm.append({
                "firm_public_slot": slot,
                "opening": initial, "within_day_regenerated": generated,
                "real_harvested": used, "closing": ending,
            })
            opening[source_id] = ending
        days.append(by_firm)
    for physical in joins["source_conservation"]:
        source_id = physical["source_id"]
        # Jan31 day=30 is a NEXT-day-opening pulse only; do not attribute
        # it to day 29 or day 30 of the study.
        predicted_final = opening[source_id] + regen[(30, source_id)]
        if predicted_final != physical["closing_quantity"]:
            raise AssertionError("Daily physical waterfall fails terminal source journal")
    return days, {
        "jan31_next_day_opening_pulses": sum((30, r) in regen for r in slots),
        "jan31_next_day_opening_units_excluded": sum(regen[(30, r)] for r in slots),
    }


def main():
    ROOT.mkdir(exist_ok=True)
    raw_path = ROOT / "phase_days.json"
    csv_path = ROOT / "causal_days.csv"
    result = {
        "schema": "ace.rc3.seed77.causes_observed.v1",
        "status": "INCOMPLETE",
        "source_sha": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        "seed": 77, "arm": "V3-P12", "fatigue": False, "residents": 12,
        "horizon_days": 30, "cohort_authorized": False, "future_arms_dispatched": 0,
        "actual_worlds_advanced": 0, "observations": [],
        "observer_only": True,
    }
    try:
        with tempfile.TemporaryDirectory(prefix="ace-rc3-169-") as tmp:
            fixtures, manifests = {}, {}
            for name in ARMS:
                fixtures[name], manifests[name] = build(Path(tmp) / name, name)
            compare_rc3_opening_arms(manifests)
            f = fixtures["V3-P12"]
            store, world_id = f.store, f.world.world_id
            dispatcher = f.dispatcher()
            result["actual_worlds_advanced"] = 1
            phase_start_bodies = {}
            slot_events = []
            steps = 0
            elapsed_total_seconds = 0
            for _ in range(MAX_STEPS):
                world = store.load_world(world_id)
                if world.simulation_time == V3_END_UTC:
                    break
                with store._connect() as c:
                    ap, token = next_slot(c, world_id)
                observed = None
                if ap and world.simulation_time >= ap.opens:
                    key = (ap.day, ap.phase)
                    if key not in phase_start_bodies:
                        phase_start_bodies[key] = {
                            "day": ap.day, "phase": ap.phase,
                            "actual_utc": world.simulation_time.isoformat(),
                            "bodies": _all_bodies(store),
                        }
                    observed = _pre_slot(dispatcher, f, ap, token)
                outcome = dispatcher.step()
                after = store.load_world(world_id)
                delta = int((after.simulation_time - world.simulation_time).total_seconds())
                if delta < 0 or delta > 86400:
                    raise AssertionError("Impossible Core time regression or jump")
                steps += 1
                elapsed_total_seconds += delta
                if observed is None:
                    continue
                operation, actor, facts = observed
                if operation == "care":
                    with store._connect() as c:
                        decision = c.execute(
                            """SELECT decision FROM daily_recovery_decisions
                               WHERE world_id=? AND actor_id=? AND local_day=?""",
                            (world_id, token, ap.day),
                        ).fetchone()
                    if decision is None:
                        continue  # A due-at-head drain, not a care decision.
                    status = decision["decision"]
                elif (getattr(outcome, "operation", None) == operation
                      and getattr(outcome, "day", None) == ap.day):
                    status = outcome.status
                else:
                    continue  # A zero-duration due event, not an economic result.
                if status == "domain_rejected" and getattr(outcome, "action_id", None):
                    rejected = store.get_action_result(outcome.action_id)
                    if rejected is None or rejected.accepted:
                        raise AssertionError("Domain rejection without persisted action result")
                    facts["domain_failure_code"] = rejected.failure_code
                slot_events.append({
                    "day": ap.day, "phase": ap.phase,
                    "operation": operation, "actor": actor,
                    "actual_utc": world.simulation_time.isoformat(),
                    "elapsed_seconds": delta, "status": status,
                    "facts": facts,
                })
            else:
                raise AssertionError("Bounded seed77 world did not finish in MAX_STEPS")
            if (store.load_world(world_id).simulation_time != V3_END_UTC
                    or elapsed_total_seconds != 30 * 86400):
                raise AssertionError("Missing or inconsistent genuine final Core UTC")
            # Independently verifies 12 + 360 and financial/physical lineage.
            joined = export_rc3_joined_one_world(
                store, world_id, arm="V3-P12", opening_manifests=manifests,
            )
            joins = audited_rc3_economic_joins(store, world_id)
            source_days, next_pulse = _source_days(store, manifests, joins, world_id)

            output_by_order = {r["order_id"]: r for r in joins["production_receipts"]}
            receipts_by_day = defaultdict(lambda: {
                "harvests": 0, "grain_units": 0, "harvest_wages_minor": 0,
                "completed_production_orders": 0, "produced_flour_units": 0,
                "verified_work_sessions": 0, "verified_work_wages_minor": 0,
                "verified_manager_service_pay_minor": 0,
                "paid_purchases": 0, "paid_purchase_minor": 0, "paid_and_eaten": 0,
            })
            with store._connect() as c:
                rows = c.execute(
                    """SELECT r.local_day,r.phase,p.operation,r.status,r.receipt_ids_json
                       FROM v3_economic_slot_results r
                       JOIN v3_economic_slot_plan p ON
                         p.world_id=r.world_id AND p.phase=r.phase AND p.ordinal=r.ordinal
                       WHERE r.world_id=?""", (world_id,),
                ).fetchall()
                counted_purchases = set()
                manager_payment_ids = set()
                for r in rows:
                    ids = json.loads(r["receipt_ids_json"])
                    day = r["local_day"]
                    if r["operation"] == "harvest" and r["status"] == "committed":
                        receipts_by_day[day]["harvests"] += 1
                        receipts_by_day[day]["harvest_wages_minor"] += 20
                        for token in ids:
                            if token.startswith("renewable-harvest:"):
                                h = c.execute(
                                    "SELECT harvest_json FROM renewable_harvests WHERE harvest_id=?",
                                    (token.split(":", 1)[1],),
                                ).fetchone()
                                if h is None:
                                    raise AssertionError("Orphan observed harvest")
                                receipts_by_day[day]["grain_units"] += json.loads(h["harvest_json"])["quantity"]
                    if r["operation"] == "work" and r["status"] == "committed":
                        for token in ids:
                            if token.startswith("production-order:"):
                                order_id = token.split(":", 1)[1]
                                prod = output_by_order.get(order_id)
                                if prod:
                                    receipts_by_day[day]["completed_production_orders"] += 1
                                    if prod["output_type"] == "flour":
                                        receipts_by_day[day]["produced_flour_units"] += prod["output_quantity"]
                    if r["operation"] == "work":
                        for token in ids:
                            if token.startswith("manager-pay:"):
                                txid = token.split(":", 1)[1]
                                if txid in manager_payment_ids:
                                    raise AssertionError("Duplicate real management service receipt")
                                manager_payment_ids.add(txid)
                                tx = c.execute(
                                    "SELECT transaction_json FROM economic_transactions WHERE world_id=? AND transaction_id=?",
                                    (world_id, txid),
                                ).fetchone()
                                if tx is None:
                                    raise AssertionError("Missing signed management payment")
                                receipts_by_day[day]["verified_manager_service_pay_minor"] += json.loads(
                                    tx["transaction_json"]
                                )["amount_minor"]
                    if r["operation"] == "buy":
                        for token in ids:
                            if token.startswith("purchase:"):
                                pid = token.split(":", 1)[1]
                                if pid in counted_purchases:
                                    continue  # Same real purchase appears in both daily market slots.
                                counted_purchases.add(pid)
                                p = c.execute(
                                    "SELECT purchase_json FROM enterprise_purchases WHERE purchase_id=?",
                                    (pid,),
                                ).fetchone()
                                if p is None:
                                    raise AssertionError("Orphan observed purchase")
                                purchase = json.loads(p["purchase_json"])
                                receipts_by_day[day]["paid_purchases"] += 1
                                receipts_by_day[day]["paid_purchase_minor"] += purchase["amount_minor"]
                for row in c.execute(
                    "SELECT record_json FROM work_records WHERE world_id=?", (world_id,),
                ):
                    work = json.loads(row["record_json"])
                    timestamp = work["occurred_at"].replace("Z", "+00:00")
                    day_index = ( __import__("datetime").datetime.fromisoformat(timestamp)
                                  - V3_START_UTC ).days
                    if not 0 <= day_index < 30:
                        raise AssertionError("Work receipt outside study day")
                    receipts_by_day[day_index]["verified_work_sessions"] += 1
                    receipts_by_day[day_index]["verified_work_wages_minor"] += work["wage_paid_minor"]
                    if work["wage_paid_minor"] and not work["transaction_id"]:
                        raise AssertionError("Work wages lack settlement transaction")
                for eaten in joins["paid_and_eaten_joins"]:
                    receipts_by_day[eaten["day"]]["paid_and_eaten"] += 1
            days = []
            for day in range(30):
                events = [x for x in slot_events if x["day"] == day]
                summary = {}
                for phase in PHASES:
                    phase_events = [x for x in events if x["phase"] == phase]
                    counts = Counter((x["operation"], x["status"]) for x in phase_events)
                    buyers = [x for x in phase_events if x["operation"] == "buy"]
                    blocked = Counter()
                    for x in buyers:
                        facts = x["facts"]
                        if x["status"] in ("committed", "already_bought"):
                            continue
                        if not facts["local_stocked_offers"]:
                            blocked["no_local_stocked_offer"] += 1
                        elif not facts["affordable_offers"]:
                            blocked["unaffordable_local_offer"] += 1
                        else:
                            blocked["affordable_but_skipped_or_rejected"] += 1
                    workers = [x for x in phase_events if x["operation"] in ("harvest", "work")]
                    summary[phase] = {
                        "completed_decisions": len(phase_events),
                        "statuses": {op + ":" + status: n for (op, status), n in sorted(counts.items())},
                        "real_action_seconds": sum(x["elapsed_seconds"] for x in phase_events),
                        "worker_energy_below_0_2": sum(
                            x["facts"].get("worker_energy", 1) < 0.2 for x in workers
                        ),
                        "worker_hunger_above_0_9": sum(
                            x["facts"].get("worker_hunger", 0) > 0.9 for x in workers
                        ),
                        "buyer_blockers": dict(blocked),
                        "first_actual_utc": phase_events[0]["actual_utc"] if phase_events else None,
                    }
                day_end = [x for x in joined["daily_12"] if x["utc_day_index"] == day + 1]
                days.append({
                    "study_day": day + 1, "local_day": day,
                    "phase": summary, "source_per_public_firm": source_days[day],
                    "source_opening": sum(x["opening"] for x in source_days[day]),
                    "source_within_day_regen": sum(x["within_day_regenerated"] for x in source_days[day]),
                    "source_real_harvest": sum(x["real_harvested"] for x in source_days[day]),
                    "source_closing": sum(x["closing"] for x in source_days[day]),
                    **receipts_by_day[day],
                    "day_end_severe_hunger": sum(x["severe_hunger"] for x in day_end),
                    "day_end_mean_energy": sum(x["energy"] for x in day_end) / 12,
                    "day_end_mean_hunger": sum(x["hunger"] for x in day_end) / 12,
                    "day_end_bodies": [{
                        k: x[k] for k in (
                            "resident_pseudonym", "hunger", "energy", "acute_fatigue"
                        )
                    } for x in day_end],
                })
            if (sum(d["harvests"] for d in days) != joined["aggregate"]["finite_harvest_actions"]
                    or sum(d["grain_units"] for d in days) != joined["aggregate"]["finite_harvest_units"]
                    or sum(d["harvest_wages_minor"] for d in days) != joined["aggregate"]["harvest_wages_minor"]
                    or sum(d["completed_production_orders"] for d in days) != joined["aggregate"]["completed_production_orders"]
                    or sum(d["paid_purchases"] for d in days) != joined["aggregate"]["paid_purchases"]
                    or sum(d["paid_and_eaten"] for d in days) != joined["aggregate"]["paid_and_eaten_person_days"]
                    or sum(d["day_end_severe_hunger"] for d in days) != joined["aggregate"]["severe_hunger_person_days"]):
                raise AssertionError("Daily causal waterfall differs from real audited 30-day receipt joins")
            result.update({
                "status": STATUS, "steps": steps,
                "actual_total_elapsed_seconds": elapsed_total_seconds,
                "action_seconds_in_observed_slots": sum(x["elapsed_seconds"] for x in slot_events),
                "quiet_and_due_elapsed_seconds": elapsed_total_seconds - sum(
                    x["elapsed_seconds"] for x in slot_events
                ),
                "terminal_utc": store.load_world(world_id).simulation_time.isoformat(),
                "opening_raw_binding_sha256": joined["opening_raw_references_attestation_sha256"],
                "core_chain_sha256": joined["core_boundary_chain_sha256"],
                "candidate_config_sha256": joined["candidate_config_sha256"],
                "aggregate": joined["aggregate"],
                "source_day30_next_day": next_pulse,
                "phase_opening_bodies": list(phase_start_bodies.values()),
                "day_causal_waterfall": days,
                "slot_observations": slot_events,
                "interpretation_limit": (
                    "Single historically exposed deterministic seed 77; actor provider outputs "
                    "are observed but never altered. These coexisting blockers do not prove a "
                    "single-factor treatment effect. No global history enters actor decisions."
                ),
            })
            flat = []
            for d in days:
                item = {k: v for k, v in d.items() if k not in (
                    "phase", "source_per_public_firm", "day_end_bodies",
                )}
                for phase in PHASES:
                    p = d["phase"][phase]
                    for key, value in p.items():
                        if key == "statuses":
                            item[phase + "_statuses_json"] = json.dumps(value, sort_keys=True)
                        elif key == "buyer_blockers":
                            item[phase + "_buyer_blockers_json"] = json.dumps(value, sort_keys=True)
                        else:
                            item[phase + "_" + key] = value
                flat.append(item)
            with csv_path.open("w", newline="", encoding="utf-8") as stream:
                writer = csv.DictWriter(stream, fieldnames=list(flat[0]))
                writer.writeheader()
                writer.writerows(flat)
    except Exception as exc:
        result["status"] = "HOLD_UNVERIFIED"
        result["error_type"] = type(exc).__name__
        result["diagnostic"] = str(exc)[:400]
        raise
    finally:
        raw_path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        print("RC3_169_CAUSAL", json.dumps({
            k: result.get(k) for k in ("status", "steps", "aggregate", "source_sha", "diagnostic")
        }), flush=True)


if __name__ == "__main__":
    main()

"""Independent QA #132 single-world end-to-end dispatcher probe.

One bounded engineering world only; no paid provider, no 80-world cohort.
This script is deliberately outside the normal ace-vps pytest matrix.
Domain mechanics and preregistered fixture are unmodified.
"""
from dataclasses import replace
from datetime import timedelta
import json
from pathlib import Path
import sys
import tempfile
import traceback
import shutil
from contextlib import nullcontext

from app.experiments.renewable_economy import renewable_trial, SixFirmTimeFixture
from app.experiments.paid_harvest_economic_audit import committed_economic_stages
from app.experiments.v3_dispatch import CALENDAR_VERSION, next_slot
from app.experiments.v3_economic_slots import EconomicSlotOutcome
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.causal_time import (
    CoreWorldIntervalReceiptV1, CoreWorldIntervalRequestV1,
    V3_START_UTC, V3_END_UTC,
)

RESIDENTS = tuple(f"resident-{i:03d}" for i in range(12))
DAY = 86400
MAX_STEPS = 10000


def build(root):
    f = renewable_trial(
        output=root, seed=77, days=30,
        adaptive=True, regeneration_per_day=6,
        individual_households=True, individual_work_and_harvest=True,
        harvest_reserve_batches=4, coordinated_labor_market=True,
        firm_cash_discipline=True, individual_recovery=True,
        sequential_care=True, paid_morning_care=True,
        paid_food_world_time=True, finite_community_food=True,
        community_meals_per_location=0, food_capacity_profile="dense-meals",
        opening_wallet_minor=100, opening_flour_per_mill=0,
        study_food_invites=12, timed_harvest_fee_minor=20,
        transactional_world_time_setup=True,
    )
    assert isinstance(f, SixFirmTimeFixture)
    return f


def population(store, wid, initial_age=None, elapsed=0):
    people = [store.load_character(i) for i in RESIDENTS]
    assert len(people) == 12 and all(p and p.world_id == wid for p in people), (
        "missing or foreign resident in persisted twelve-person state"
    )
    with store._connect() as c:
        rows = c.execute(
            "SELECT character_id FROM character_snapshots WHERE world_id=?",
            (wid,),
        ).fetchall()
    assert {r["character_id"] for r in rows} == set(RESIDENTS)
    ages = {p.character_id: p.body.age_days for p in people}
    if initial_age is not None:
        for i in RESIDENTS:
            # Age must include both decision actions and the ordinary quiet
            # interval after the final decision, including midnight.
            actual = ages[i] - initial_age[i]
            expected = elapsed / DAY
            assert abs(actual - expected) <= 1e-5, (
                f"resident {i}: age delta {actual} vs elapsed days {expected}"
            )
    return people, ages


def economic_state(store, wid):
    with store._connect() as c:
        cash = c.execute(
            "SELECT SUM(balance_minor) AS total, MIN(balance_minor) AS minimum, "
            "COUNT(*) AS n FROM economic_accounts WHERE world_id=?", (wid,),
        ).fetchone()
        unrestricted = c.execute(
            "SELECT MIN(balance_minor) AS minimum FROM economic_accounts "
            "WHERE world_id=? AND allow_overdraft=0", (wid,),
        ).fetchone()
        unreconciled = c.execute(
            """SELECT a.account_id FROM economic_accounts a WHERE a.world_id=?
               AND a.balance_minor != (SELECT COALESCE(SUM(e.amount_minor),0)
               FROM economic_ledger_entries e WHERE e.account_id=a.account_id)""",
            (wid,),
        ).fetchall()
        ledger = c.execute(
            "SELECT COUNT(*) AS n FROM economic_ledger_entries WHERE world_id=?", (wid,),
        ).fetchone()["n"]
        payments = c.execute(
            "SELECT COUNT(*) AS n FROM harvest_service_payments_v1 WHERE world_id=?", (wid,),
        ).fetchone()["n"]
        harvests = c.execute("SELECT COUNT(*) AS n FROM renewable_harvests").fetchone()["n"]
        purchases = c.execute(
            "SELECT COUNT(*) AS n FROM enterprise_purchases WHERE world_id=?", (wid,),
        ).fetchone()["n"]
        meals = c.execute(
            "SELECT COUNT(*) AS n FROM household_food_consumption WHERE world_id=?", (wid,),
        ).fetchone()["n"]
        return dict(cash_minor=cash["total"] or 0, min_account_minor=cash["minimum"],
                    min_non_overdraft_minor=unrestricted["minimum"],
                    unmatched_ledger_accounts=len(unreconciled),
                    accounts=cash["n"], ledger_entries=ledger,
                    harvest_payments=payments, physical_harvests=harvests,
                    purchases=purchases, consumed_meals=meals)


def diagnostic(store, wid):
    world = store.load_world(wid)
    last = store.list_events(wid)
    event = last[-1] if last else None
    with store._connect() as c:
        first, token = next_slot(c, wid)
        intervals = c.execute(
            "SELECT COUNT(*) AS n FROM core_world_intervals_v1 WHERE world_id=?",
            (wid,),
        ).fetchone()["n"]
    return {
        "clock_utc": world.simulation_time.isoformat(),
        "elapsed_seconds": int((world.simulation_time-V3_START_UTC).total_seconds()),
        "tick": world.simulation_tick,
        "last_event": None if event is None else {
            "id": event.event_id,
            "type": str(event.event_type),
            "occurred_at": event.occurred_at.isoformat(),
        },
        "next_appointment": None if first is None else {
            "day": first.day, "phase": first.phase, "opens": first.opens.isoformat(),
            "closes": first.closes.isoformat(), "token": token,
        },
        "quiet_intervals": intervals,
        "economy": economic_state(store, wid),
    }


def main():
    output = Path("qa132-dispatch-evidence")
    output.mkdir(exist_ok=True)
    report = {"source_domain_sha": "7f6f62ce5453edeab0ca98bdae088debaf2be0a4",
              "worlds": 1, "seed": 77, "H": 12, "P": 20, "R": 6,
              "status": "INCOMPLETE"}
    try:
        with nullcontext(tempfile.mkdtemp(prefix="ace-qa132-")) as directory:
            f = build(Path(directory) / "one-world")
            wid = f.world.world_id
            start = f.store.load_world(wid)
            assert start.simulation_time == V3_START_UTC
            _, initial_age = population(f.store, wid)
            initial_cash = economic_state(f.store, wid)["cash_minor"]
            runner = f.dispatcher()
            report["initial_cash_minor"] = initial_cash
            last_day = -1
            last_slot_time = None
            restart_on_day_15 = False
            restart_after_last_slot = False
            replay_checked = False
            terminal_was_seen = False
            for iteration in range(MAX_STEPS):
                before = f.store.load_world(wid)
                elapsed = int((before.simulation_time - V3_START_UTC).total_seconds())
                assert 0 <= elapsed <= 30*DAY, "world clock left strict horizon"
                if before.simulation_time == V3_END_UTC:
                    terminal_was_seen = True
                    break
                day = min(elapsed // DAY, 29)
                if day != last_day:
                    population(f.store, wid, initial_age, elapsed)
                    print(f"QA132 day={day} elapsed={elapsed} tick={before.simulation_tick}", flush=True)
                    last_day = day
                if day >= 15 and not restart_on_day_15:
                    reopened = SQLiteStore(f.store.database_path)
                    f = replace(f, store=reopened, world=reopened.load_world(wid))
                    runner = f.dispatcher()
                    restart_on_day_15 = True
                    assert f.store.load_world(wid) == before
                with f.store._connect() as c:
                    first, token = next_slot(c, wid)
                if first is None and not restart_after_last_slot:
                    # Prove final ordinary time is applied AFTER the last
                    # opportunity, not just after the last scheduled decision.
                    last_slot_time = before.simulation_time.isoformat()
                    reopened = SQLiteStore(f.store.database_path)
                    f = replace(f, store=reopened, world=reopened.load_world(wid))
                    runner = f.dispatcher()
                    restart_after_last_slot = True
                try:
                    outcome = runner.step()
                except Exception:
                    report["blocker_iteration"] = iteration
                    raise
                after = f.store.load_world(wid)
                assert before.simulation_time <= after.simulation_time <= V3_END_UTC
                assert after.simulation_tick >= before.simulation_tick
                if (isinstance(outcome, EconomicSlotOutcome)
                        and not replay_checked and outcome.action_id is not None):
                    cash_before = economic_state(f.store, wid)
                    state_before = [f.store.load_character(i).model_dump_json() for i in RESIDENTS]
                    same = runner.economic.run(after, first, token)
                    assert same == outcome, "economic action replay changed outcome"
                    assert cash_before == economic_state(f.store, wid)
                    assert state_before == [f.store.load_character(i).model_dump_json() for i in RESIDENTS]
                    replay_checked = True
                if isinstance(outcome, CoreWorldIntervalReceiptV1) and restart_after_last_slot:
                    # Exact-ID replay must be a pure read after SQLite reopen.
                    bound = V3_END_UTC
                    cap = min(3600, int((bound-before.simulation_time).total_seconds()))
                    request = CoreWorldIntervalRequestV1(
                        world_id=wid, interval_id=f"{CALENDAR_VERSION}:{before.simulation_tick}",
                        start_utc=before.simulation_time, expected_tick=before.simulation_tick,
                        max_seconds=cap,
                    )
                    people, _ = population(f.store, wid)
                    snapshot = [p.model_dump_json() for p in people]
                    assert runner.core.commit(request, after, people) == outcome
                    assert snapshot == [f.store.load_character(i).model_dump_json() for i in RESIDENTS]
                # No daily forced no-action charge: only legitimate actions or quiet.
                if after.simulation_time == before.simulation_time:
                    assert after.simulation_tick == before.simulation_tick
            assert terminal_was_seen or f.store.load_world(wid).simulation_time == V3_END_UTC, (
                f"did not reach cutoff within {MAX_STEPS} dispatcher steps"
            )
            final = f.store.load_world(wid)
            assert final.simulation_time == V3_END_UTC
            elapsed = int((final.simulation_time - V3_START_UTC).total_seconds())
            assert elapsed == 2_592_000
            people, ages = population(f.store, wid, initial_age, elapsed)
            econ = economic_state(f.store, wid)
            assert econ["cash_minor"] == initial_cash, "money minted or destroyed"
            assert econ["accounts"] >= 18, "the six treasuries and 12 wallets must persist"
            # The initial-capital SYSTEM funding account deliberately permits
            # negative balances; non-overdraft accounts may not go negative.
            assert econ["min_non_overdraft_minor"] is not None
            assert econ["min_non_overdraft_minor"] >= 0
            assert econ["unmatched_ledger_accounts"] == 0, "account/ledger imbalance"
            assert econ["physical_harvests"] == econ["harvest_payments"], (
                "physical harvest vs service compensation receipt mismatch"
            )
            assert restart_on_day_15 and restart_after_last_slot
            assert last_slot_time < V3_END_UTC.isoformat(), "final quiet tail missing"
            lineage = committed_economic_stages(f.store, wid)
            assert lineage["committed_harvests"] == econ["harvest_payments"]
            assert lineage["bought_and_consumed_flour_meals"] <= lineage["flour_purchase_units"]
            report["committed_provenance"] = {
                field: lineage[field] for field in (
                    "offers_persisted", "accepted_agreements", "committed_harvests",
                    "committed_grain_units", "harvest_wage_minor",
                    "completed_production_orders", "paid_personal_flour_purchases",
                    "flour_purchase_units", "flour_purchase_minor",
                    "bought_and_consumed_flour_meals"
                )
            }
            report.update(diagnostic(f.store, wid))
            report.update({"status": "PASS", "steps": iteration + 1,
                           "post_last_slot_start_utc": last_slot_time,
                           "restart_day15": restart_on_day_15,
                           "restart_after_last_slot": restart_after_last_slot,
                           "economic_replay_checked": replay_checked,
                           "age_deltas_days": {i: ages[i]-initial_age[i] for i in RESIDENTS}})
    except BaseException as err:
        report["status"] = "BLOCKED"
        report["error"] = f"{type(err).__name__}: {err}"
        if "f" in locals() and "wid" in locals():
            try:
                report.update(diagnostic(f.store, wid))
            except Exception as diagnostic_error:
                report["diagnostic_error"] = str(diagnostic_error)
        traceback.print_exc()
        raise
    finally:
        (output / "summary.json").write_text(
            json.dumps(report, sort_keys=True, indent=2, default=str), encoding="utf-8"
        )
        print("QA132_RESULT " + json.dumps(report, sort_keys=True, default=str), flush=True)
        if "directory" in locals():
            shutil.rmtree(directory, ignore_errors=True)


if __name__ == "__main__":
    main()

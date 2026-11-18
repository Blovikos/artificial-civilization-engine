"""QA #132 / RC3: one already-exposed seed-77 real 30-day joined proof.

Run ONLY in the bounded ace-heavy job. Five fresh pre-offer worlds are built
for parity, but exactly ONE (V3-P12) is dispatched for 30 real UTC days.
Nothing here creates meals/history or changes economic/biological rules.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import replace
from datetime import timedelta
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import traceback

from app.experiments.renewable_economy import renewable_trial, SixFirmTimeFixture
from app.experiments.rc3_economic_prescreen import (
    ARMS, _hash, compare_rc3_opening_arms,
)
from app.experiments.rc3_economic_receipts import audited_rc3_economic_joins
from app.experiments.rc3_study_evidence import export_rc3_joined_one_world
from app.experiments.v3_dispatch import next_slot
from app.experiments.v3_economic_slots import EconomicSlotOutcome
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.causal_time import V3_START_UTC, V3_END_UTC, WorldIntervalBlocked
from app.simulation.v3_day_evidence import export_v3_day_evidence

RESIDENTS = tuple(f"resident-{i:03d}" for i in range(12))
MAX_STEPS = 4700
ROOT = Path("qa132-rc3-evidence")
EXPECTED_DOMAIN = "3629077d2f4bdc3d14fe77ce35dfdd7013769c73"
SOURCE_PATHS = (
    "app/experiments/rc3_study_evidence.py",
    "app/experiments/rc3_economic_prescreen.py",
    "app/experiments/rc3_economic_receipts.py",
    "app/simulation/v3_day_evidence.py",
    "app/experiments/v3_dispatch.py",
    ".github/workflows/tests.yml",
    "docs/experiments/RESEARCH_V3_RC3_FREEZE_CONFIG.json",
)


def build(root: Path, name: str):
    fee, invites, renewal = ARMS[name]
    f = renewable_trial(
        output=root, seed=77, days=30,
        adaptive=True, regeneration_per_day=renewal,
        individual_households=True, individual_work_and_harvest=True,
        harvest_reserve_batches=4, coordinated_labor_market=True,
        firm_cash_discipline=True, individual_recovery=True,
        sequential_care=True, paid_morning_care=True,
        paid_food_world_time=True, finite_community_food=True,
        community_meals_per_location=0, food_capacity_profile="dense-meals",
        opening_wallet_minor=100, opening_flour_per_mill=0,
        study_food_invites=invites, timed_harvest_fee_minor=fee,
        transactional_world_time_setup=True, initial_fatigue=False,
    )
    assert isinstance(f, SixFirmTimeFixture)
    manifest = json.loads(
        (root / "paid-harvest-pre-offer.json").read_text(encoding="utf-8")
    )
    return f, manifest


def sql_digest(store, world_id):
    """Hash every SQLite application table row; never expose cognition data."""
    h = sha256()
    with store._connect() as c:
        tables = [r[0] for r in c.execute(
            "SELECT name FROM sqlite_master WHERE type='table' "
            "AND name NOT LIKE 'sqlite_%' ORDER BY name"
        )]
        for table in tables:
            quoted = '"' + table.replace('"', '""') + '"'
            rows = sorted(json.dumps(tuple(row), default=str)
                          for row in c.execute(f"SELECT * FROM {quoted}"))
            h.update(json.dumps([table, rows], separators=(",", ":")).encode())
    return h.hexdigest()


def accounts(store, world_id):
    with store._connect() as c:
        rows = c.execute(
            "SELECT account_id,balance_minor,allow_overdraft "
            "FROM economic_accounts WHERE world_id=?", (world_id,),
        ).fetchall()
        assert len(rows) >= 19
        assert all(r["balance_minor"] >= 0 for r in rows if not r["allow_overdraft"])
        for row in rows:
            amount = c.execute(
                "SELECT COALESCE(SUM(amount_minor),0) FROM economic_ledger_entries "
                "WHERE account_id=?", (row["account_id"],),
            ).fetchone()[0]
            assert amount == row["balance_minor"], "Unbalanced persisted account journal"
        return {
            "account_count": len(rows),
            "total_minor": sum(r["balance_minor"] for r in rows),
            "min_non_overdraft_minor": min(r["balance_minor"] for r in rows
                                        if not r["allow_overdraft"]),
            "ledger_rows": c.execute(
                "SELECT COUNT(*) FROM economic_ledger_entries WHERE world_id=?",
                (world_id,),
            ).fetchone()[0],
        }


def backup(store, path):
    with sqlite3.connect(str(store.database_path)) as source:
        with sqlite3.connect(str(path)) as destination:
            source.backup(destination)
    return SQLiteStore(path)


def privileged_delete_one(copy_store, table, where, args):
    """Fault model: DB operator defeated an append-only DELETE guard.

    Never modify authoritative world; only a fully isolated SQLite backup.
    """
    with copy_store._connect() as c:
        for row in c.execute(
            "SELECT name FROM sqlite_master WHERE type='trigger' AND tbl_name=?",
            (table,),
        ).fetchall():
            name = '"' + row["name"].replace('"', '""') + '"'
            c.execute(f"DROP TRIGGER {name}")
        n = c.execute(f"DELETE FROM {table} WHERE {where}", args).rowcount
        assert n == 1


def rejection(report, label, callback, *expected):
    try:
        callback()
    except expected as exc:
        report["negative_controls"][label] = {
            "status": "rejected", "exception": type(exc).__name__,
            "diagnostic": str(exc)[:220],
        }
    except Exception as exc:
        report["negative_controls"][label] = {
            "status": "unexpected_exception", "exception": type(exc).__name__,
            "diagnostic": str(exc)[:220],
        }
        report["failures"].append(label + ": unexpected error type")
    else:
        report["negative_controls"][label] = {"status": "ACCEPTED_FORGED"}
        report["failures"].append(label + ": missing fail-closed rejection")


def main():
    ROOT.mkdir(exist_ok=True)
    report = {
        "schema": "ace.qa132.rc3_seed77_joined_adversarial.v1",
        "status": "INCOMPLETE",
        "baseline_main_sha": "dc132c3285b065a96fc47d2e2625f143c475aac5",
        "source_domain_sha": EXPECTED_DOMAIN,
        "executed_sha": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], text=True,
        ).strip(),
        "offline": True, "scientific_freeze": False,
        "cohort_worlds_dispatched": 1,
        "seed": 77, "arm": "V3-P12", "E": "E1.0", "H": 12, "P": 20, "R": 6,
        "negative_controls": {}, "failures": [],
        "source_blob_sha": {},
    }
    try:
        report["source_blob_sha"] = {
            p: subprocess.check_output(["git", "hash-object", p], text=True).strip()
            for p in SOURCE_PATHS
        }
        with tempfile.TemporaryDirectory(prefix="ace-rc3-qa132-") as temp:
            directory = Path(temp)
            fixtures, manifests = {}, {}
            for name in ARMS:
                fixtures[name], manifests[name] = build(directory / name, name)
                print("QA132_RC3_PRE_OFFER", name, flush=True)
            opening = compare_rc3_opening_arms(manifests)
            assert opening["matched"] and opening["pair_count"] == 5
            report["opening_pairs"] = opening["pair_count"]
            f = fixtures["V3-P12"]
            wid = f.world.world_id
            assert manifests["V3-P12"]["matching"]["world"] == wid
            assert f.store.load_world(wid).simulation_time == V3_START_UTC
            first_ages = {
                i: f.store.load_character(i).body.age_days for i in RESIDENTS
            }
            first_cash = accounts(f.store, wid)
            assert first_cash["total_minor"] == 0
            dispatcher = f.dispatcher()
            restarted = False
            replayed = False
            steps = 0
            for steps in range(1, MAX_STEPS + 1):
                before = f.store.load_world(wid)
                if before.simulation_time == V3_END_UTC:
                    break
                assert V3_START_UTC <= before.simulation_time < V3_END_UTC
                if before.simulation_time >= V3_START_UTC + timedelta(days=15) and not restarted:
                    reopened = SQLiteStore(f.store.database_path)
                    f = replace(f, store=reopened, world=reopened.load_world(wid))
                    dispatcher = f.dispatcher()
                    assert f.store.load_world(wid) == before
                    restarted = True
                with f.store._connect() as c:
                    slot, token = next_slot(c, wid)
                outcome = dispatcher.step()
                after = f.store.load_world(wid)
                assert before.simulation_time <= after.simulation_time <= V3_END_UTC
                assert after.simulation_tick >= before.simulation_tick
                if after.simulation_time == before.simulation_time:
                    assert after.simulation_tick == before.simulation_tick
                if (isinstance(outcome, EconomicSlotOutcome)
                        and outcome.action_id is not None and not replayed):
                    before_replay = sql_digest(f.store, wid)
                    again = dispatcher.economic.run(after, slot, token)
                    assert again == outcome
                    assert sql_digest(f.store, wid) == before_replay
                    replayed = True
                elapsed = int((after.simulation_time - V3_START_UTC).total_seconds())
                if elapsed % 86400 == 0 and elapsed:
                    print(f"QA132_RC3_DAY {elapsed // 86400} tick={after.simulation_tick}", flush=True)
            final = f.store.load_world(wid)
            assert final.simulation_time == V3_END_UTC, (
                f"stopped at {final.simulation_time} after {steps} steps"
            )
            assert int((final.simulation_time - V3_START_UTC).total_seconds()) == 2592000
            assert restarted and replayed
            for resident_id in RESIDENTS:
                person = f.store.load_character(resident_id)
                assert person.world_id == wid
                assert abs(person.body.age_days - first_ages[resident_id] - 30) < 1e-5
            core = export_v3_day_evidence(f.store, wid)
            assert len(core["boundaries"]) == 31
            assert [b["day_index"] for b in core["boundaries"]] == list(range(31))
            assert core["opening_resident_samples"] == 12
            assert core["day_end_resident_samples"] == 360
            assert all(len(b["residents"]) == 12 for b in core["boundaries"])
            assert core["boundaries"][0]["boundary_utc"] == V3_START_UTC.isoformat()
            assert core["boundaries"][-1]["boundary_utc"] == V3_END_UTC.isoformat()
            before_export = sql_digest(f.store, wid)
            joined = export_rc3_joined_one_world(
                f.store, wid, arm="V3-P12", opening_manifests=manifests,
            )
            assert sql_digest(f.store, wid) == before_export
            assert joined["day_end_person_samples"] == 360
            assert len(joined["daily_12"]) == 360
            assert joined["core_boundary_chain_sha256"] == core["final_chain_sha256"]
            assert joined["terminal_utc"] == V3_END_UTC.isoformat()
            assert joined["matched_opening_pairs"] == 5
            assert joined["candidate_is_ratified"] is False
            assert joined["initial_energy_stratum"] == "rested_E1.0"
            for entry in joined["daily_12"]:
                body = core["boundaries"][entry["utc_day_index"]]["residents"][
                    int(entry["resident_pseudonym"].split("-")[-1])
                ]["body"]
                assert entry["hunger"] == body["hunger"]
                assert entry["energy"] == body["energy"]
                assert entry["age_days"] == body["age_days"]
            aggregate = joined["aggregate"]
            assert aggregate["finite_harvest_actions"] > 0
            assert aggregate["finite_harvest_units"] > 0
            assert aggregate["harvest_wages_minor"] > 0
            assert aggregate["paid_purchases"] > 0
            assert aggregate["paid_and_eaten_person_days"] > 0
            assert aggregate["completed_production_orders"] > 0
            economics = audited_rc3_economic_joins(f.store, wid)
            assert aggregate["paid_purchases"] == len(economics["personal_purchase_joins"])
            assert aggregate["paid_and_eaten_person_days"] == len(economics["paid_and_eaten_joins"])
            assert aggregate["finite_harvest_actions"] == len(economics["finite_harvest_joins"])
            assert len(economics["source_conservation"]) == 6
            for source in economics["source_conservation"]:
                assert source["opening_quantity"] + source["regenerated_quantity"] - (
                    source["harvested_quantity"]
                ) == source["closing_quantity"]
                assert 0 <= source["closing_quantity"] <= source["capacity"]
            end_cash = accounts(f.store, wid)
            assert end_cash["total_minor"] == first_cash["total_minor"] == 0
            with f.store._connect() as c:
                midnight_pulses = c.execute(
                    "SELECT r.source_id,r.generated_quantity "
                    "FROM renewable_regeneration r JOIN renewable_sources s "
                    "ON s.source_id=r.source_id WHERE s.world_id=? AND r.day=30",
                    (wid,),
                ).fetchall()
                assert c.execute(
                    "SELECT COUNT(*) FROM renewable_harvests WHERE day>=30 AND "
                    "source_id IN (SELECT source_id FROM renewable_sources WHERE world_id=?)",
                    (wid,),
                ).fetchone()[0] == 0
                assert c.execute(
                    "SELECT COUNT(*) FROM core_v3_day_bodies_v1 WHERE world_id=?",
                    (wid,),
                ).fetchone()[0] == 372
                assert c.execute(
                    "SELECT COUNT(*) FROM core_v3_day_boundaries_v1 WHERE world_id=?",
                    (wid,),
                ).fetchone()[0] == 31
            saved = json.dumps(joined, sort_keys=True, allow_nan=False)
            for blocked in ('"world_id"', '"resident_id"', '"private_memory"',
                            '"thoughts"', '"model_prompt"', '"api_key"',
                            '"source_id"', '"account_id"', "resident-000"):
                assert blocked not in saved, "Observer leaked a private or raw identifier"
            reopened = SQLiteStore(f.store.database_path)
            assert export_rc3_joined_one_world(
                reopened, wid, arm="V3-P12", opening_manifests=manifests,
            ) == joined
            assert sql_digest(reopened, wid) == before_export
            report.update({
                "status": "POSITIVE_JOINED_PASS",
                "steps": steps, "terminal": final.simulation_time.isoformat(),
                "elapsed_seconds": 2592000, "terminal_tick": final.simulation_tick,
                "opening_people": core["opening_resident_samples"],
                "person_days": core["day_end_resident_samples"],
                "boundaries": len(core["boundaries"]),
                "restart_day15": restarted, "economic_replay_idempotent": replayed,
                "read_only_sql_sha256": before_export,
                "core_chain_sha256": core["final_chain_sha256"],
                "config_sha256": joined["candidate_config_sha256"],
                "economy": aggregate, "money": end_cash,
                "source_day30_next_day_opening_pulses": len(midnight_pulses),
                "source_day30_next_day_opening_quantity": sum(
                    x["generated_quantity"] for x in midnight_pulses
                ),
            })
            (ROOT / "joined_one_world.json").write_text(
                json.dumps(joined, sort_keys=True, indent=2, allow_nan=False) + "\n",
                encoding="utf-8",
            )
            # Adversarial probes operate on isolated copies / in-memory manifests.
            missing = {k: v for k, v in manifests.items() if k != "V3-U6"}
            rejection(report, "missing_fifth_opening",
                      lambda: export_rc3_joined_one_world(
                          f.store, wid, arm="V3-P12", opening_manifests=missing,
                      ), AssertionError)
            changed = deepcopy(manifests)
            changed["V3-U12"]["matching"]["residents"][11]["body"]["hunger"] = 0.8
            changed["V3-U12"]["matching_sha256"] = _hash(
                changed["V3-U12"]["matching"]
            )
            rejection(report, "rehashed_private_body_mutation",
                      lambda: export_rc3_joined_one_world(
                          f.store, wid, arm="V3-P12", opening_manifests=changed,
                      ), AssertionError)
            forged = deepcopy(manifests)
            old_org = forged["V3-P12"]["raw_references"][0]["organization_id"]
            forged["V3-P12"]["raw_references"][0]["organization_id"] = "forged-" + old_org
            rejection(report, "forged_raw_organization_reference",
                      lambda: export_rc3_joined_one_world(
                          f.store, wid, arm="V3-P12", opening_manifests=forged,
                      ), AssertionError)
            rejection(report, "cross_world_outcome",
                      lambda: export_rc3_joined_one_world(
                          f.store, "forged-world", arm="V3-P12", opening_manifests=manifests,
                      ), AssertionError, WorldIntervalBlocked)
            day_copy = backup(f.store, directory / "missing-day.sqlite")
            privileged_delete_one(day_copy, "core_v3_day_bodies_v1",
                                  "world_id=? AND day_index=30 AND resident_id=?",
                                  (wid, "resident-011"))
            rejection(report, "deleted_last_utc_body",
                      lambda: export_rc3_joined_one_world(
                          day_copy, wid, arm="V3-P12", opening_manifests=manifests,
                      ), WorldIntervalBlocked, AssertionError)
            meal_copy = backup(f.store, directory / "missing-purchase.sqlite")
            with meal_copy._connect() as c:
                purchase_id = c.execute(
                    "SELECT purchase_id FROM enterprise_purchases WHERE world_id=? LIMIT 1",
                    (wid,),
                ).fetchone()["purchase_id"]
            privileged_delete_one(meal_copy, "enterprise_purchases",
                                  "purchase_id=?", (purchase_id,))
            rejection(report, "missing_paid_purchase_receipt",
                      lambda: export_rc3_joined_one_world(
                          meal_copy, wid, arm="V3-P12", opening_manifests=manifests,
                      ), AssertionError, WorldIntervalBlocked)
            assert sql_digest(f.store, wid) == before_export, (
                "Negative probes mutated the real world"
            )
            if report["failures"]:
                report["status"] = "ENGINEERING_HOLD"
            else:
                report["status"] = "ENGINEERING_PASS_ONE_WORLD_ONLY"
    except BaseException as error:
        if report["status"] not in ("ENGINEERING_HOLD", "ENGINEERING_PASS_ONE_WORLD_ONLY"):
            report["status"] = "ENGINEERING_HOLD"
        report["error_type"] = type(error).__name__
        report["error"] = str(error)[:500]
        traceback.print_exc()
        raise
    finally:
        (ROOT / "summary.json").write_text(
            json.dumps(report, indent=2, sort_keys=True, default=str) + "\n",
            encoding="utf-8",
        )
        print("QA132_RC3_RESULT", json.dumps(report, sort_keys=True, default=str), flush=True)
    if report["failures"]:
        raise SystemExit("RC3 adversarial negatives failed closed incorrectly: " +
                         ", ".join(report["failures"]))


if __name__ == "__main__":
    main()

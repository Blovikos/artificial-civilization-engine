"""#169: daily causal source/time auditor negative guards without 30-day dispatch."""
from pathlib import Path
import sqlite3
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from rc3_seed77_causal_diagnosis import _source_days, _local_purchase_facts
from qa_rc3_one_world import sql_digest

from app.persistence.sqlite_store import SQLiteStore
from app.simulation.renewable_resources import RenewableResourceEngine
from test_rc3_economic_prescreen import five_openings


def _audit(f, manifest):
    nature = RenewableResourceEngine(f.store)
    return {
        "source_conservation": [
            nature.audit_source(ref["source_id"])
            for ref in manifest["raw_references"]
        ],
    }


def test_opening_waterfall_follows_six_real_sources_and_excludes_day30(five_openings):
    manifests, fixtures = five_openings
    f, manifest = fixtures["V3-P12"], manifests["V3-P12"]
    days, terminal = _source_days(
        f.store, manifests, _audit(f, manifest), f.world.world_id,
    )
    assert len(days) == 30
    assert all(len(day) == 6 for day in days)
    assert sum(row["opening"] for row in days[0]) == 36
    assert all(sum(x["real_harvested"] for x in day) == 0 for day in days)
    assert all(sum(x["closing"] for x in day) == 36 for day in days)
    assert terminal["jan31_next_day_opening_units_excluded"] == 0


def test_false_day30_regeneration_cannot_be_credited_to_study_days(
    five_openings, tmp_path,
):
    manifests, fixtures = five_openings
    f, manifest = fixtures["V3-P12"], manifests["V3-P12"]
    original_verified_audit = _audit(f, manifest)
    snapshot = tmp_path / "isolated-negative.sqlite"
    with sqlite3.connect(str(f.store.database_path)) as original:
        with sqlite3.connect(str(snapshot)) as destination:
            original.backup(destination)
    isolated = SQLiteStore(snapshot)
    with isolated._connect() as c:
        c.execute(
            "INSERT INTO renewable_regeneration(source_id,day,generated_quantity) VALUES(?,?,?)",
            (manifest["raw_references"][0]["source_id"], 30, 1),
        )
    with pytest.raises(AssertionError, match="terminal source journal"):
        _source_days(isolated, manifests, original_verified_audit, f.world.world_id)
    # The authoritative original was not changed by negative mutation.
    assert _source_days(f.store, manifests, original_verified_audit, f.world.world_id)[1][
        "jan31_next_day_opening_units_excluded"
    ] == 0


def test_auditor_local_price_visibility_is_read_only_and_never_an_offer(
    five_openings,
):
    manifests, fixtures = five_openings
    f = fixtures["V3-P12"]
    dispatcher = f.dispatcher()
    before = sql_digest(f.store, f.world.world_id)
    facts = _local_purchase_facts(dispatcher, "resident-006", 0)
    assert facts["local_stocked_offers"] == 0
    assert facts["affordable_offers"] == 0
    assert facts["paid_flour_already_owned"] == 0
    assert sql_digest(f.store, f.world.world_id) == before

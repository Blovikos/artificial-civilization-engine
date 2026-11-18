"""Independent QA #132 RC3 negatives against the integrated real dispatcher.

These are read-only provenance, negative-control and restart checks. The
30-day seed-77 positive join belongs to scripts/qa_rc3_one_world.py on
ace-heavy. Never change domain parameters or freeze a scientific cohort.
"""
from copy import deepcopy
from hashlib import sha256
import json

import pytest

from app.experiments.rc3_economic_prescreen import _hash, compare_rc3_opening_arms
from app.experiments.rc3_study_evidence import export_rc3_joined_one_world
from app.persistence.sqlite_store import SQLiteStore
from app.simulation.causal_time import WorldIntervalBlocked
from app.simulation.v3_day_evidence import export_v3_day_evidence
from test_rc3_economic_prescreen import five_openings


def _sql_state(store, world_id):
    """Digest persisted rows, including event/ledger/evidence, without exposing private JSON."""
    tables = (
        ("world_snapshots", "world_id=?"),
        ("character_snapshots", "world_id=?"),
        ("core_v3_day_boundaries_v1", "world_id=?"),
        ("core_v3_day_bodies_v1", "world_id=?"),
        ("economic_accounts", "world_id=?"),
        ("economic_ledger_entries", "world_id=?"),
        ("world_events", "world_id=?"),
        ("v3_economic_slot_results", "world_id=?"),
    )
    digest = sha256()
    with store._connect() as c:
        for table, predicate in tables:
            rows = c.execute(f"SELECT * FROM {table} WHERE {predicate}", (world_id,)).fetchall()
            canonical = sorted(json.dumps(tuple(row), default=str) for row in rows)
            digest.update(json.dumps([table, canonical]).encode())
    return digest.hexdigest()


@pytest.mark.parametrize("field", ("last_body", "provider", "treasury", "source_stock"))
def test_qa_rc3_recomputed_matching_hash_does_not_legalize_non_treatment_mutation(
    five_openings, field,
):
    original, _fixtures = five_openings
    modified = deepcopy(original)
    target = modified["V3-P12"]
    matching = target["matching"]
    if field == "last_body":
        matching["residents"][11]["body"]["hunger"] = 0.72
    elif field == "provider":
        matching["scenario_policy"]["providers"]["resident"]["configuration"] = "adversarial"
    elif field == "treasury":
        matching["jobs"][0]["treasury_minor"] += 1
    elif field == "source_stock":
        matching["jobs"][5]["source"]["available"] -= 1
    target["matching_sha256"] = _hash(matching)
    with pytest.raises(AssertionError):
        compare_rc3_opening_arms(modified)


def test_qa_rc3_incomplete_positive_rejected_without_observer_side_effects(five_openings):
    manifests, fixtures = five_openings
    f = fixtures["V3-P12"]
    wid = f.world.world_id
    f.dispatcher().step()  # One authoritative Core transition, 12 genuine opening bodies.
    before = _sql_state(f.store, wid)
    with pytest.raises(WorldIntervalBlocked, match="360"):
        export_rc3_joined_one_world(
            f.store, wid, arm="V3-P12", opening_manifests=manifests,
        )
    assert _sql_state(f.store, wid) == before
    reopened = SQLiteStore(f.store.database_path)
    assert _sql_state(reopened, wid) == before
    assert export_v3_day_evidence(
        reopened, wid, require_complete=False,
    )["opening_resident_samples"] == 12


def test_qa_rc3_foreign_world_identifier_fails_before_reading_history(five_openings):
    manifests, fixtures = five_openings
    f = fixtures["V3-P12"]
    with pytest.raises(AssertionError, match="pre-offer world"):
        export_rc3_joined_one_world(
            f.store, "foreign-world-not-in-registered-manifest",
            arm="V3-P12", opening_manifests=manifests,
        )

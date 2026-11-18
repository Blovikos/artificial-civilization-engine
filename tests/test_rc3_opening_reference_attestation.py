"""#168: independent raw opening handles must be proven BEFORE any outcome.

Never change QA #166 negatives or domain laws. No 30-day dispatch here.
"""
from copy import deepcopy
import json
import sqlite3

import pytest

from app.experiments.rc3_economic_prescreen import (
    ARMS, compare_rc3_opening_arms, verify_rc3_preoffer_raw_references,
)
from app.persistence.sqlite_store import SQLiteStore
from test_rc3_economic_prescreen import five_openings


def _anchored(five_openings):
    manifests, fixtures = five_openings
    for fixture in fixtures.values():
        fixture.dispatcher()  # Core opening only; immutable plan, zero outcomes.
    return manifests, fixtures


def _copy_db(store, path):
    with sqlite3.connect(str(store.database_path)) as original:
        with sqlite3.connect(str(path)) as clone:
            original.backup(clone)
    return SQLiteStore(path)


def test_independent_valid_arms_preoffer_binding_and_restart(five_openings):
    manifests, fixtures = _anchored(five_openings)
    assert compare_rc3_opening_arms(manifests)["matched"]
    assert manifests["V3-U12"]["raw_references"] != manifests["V3-P12"]["raw_references"]
    for arm in ARMS:
        f = fixtures[arm]
        actual = verify_rc3_preoffer_raw_references(
            f.store, f.world.world_id, manifests[arm],
        )
        assert len(actual) == 64
        reopened = SQLiteStore(f.store.database_path)
        assert verify_rc3_preoffer_raw_references(
            reopened, f.world.world_id, manifests[arm],
        ) == actual
        # Idempotent dispatcher creation does not attest a second opening.
        f.dispatcher()
        with reopened._connect() as c:
            assert c.execute(
                "SELECT COUNT(*) FROM rc3_opening_reference_attestations_v1 WHERE world_id=?",
                (f.world.world_id,),
            ).fetchone()[0] == 1


@pytest.mark.parametrize("key", (
    "organization_id", "facility_id", "contract_id", "source_id", "worker", "manager",
))
def test_forged_raw_identifier_rejected_even_if_matching_hash_unchanged(
    five_openings, key,
):
    manifests, fixtures = _anchored(five_openings)
    arm = "V3-P12"
    f = fixtures[arm]
    forged = deepcopy(manifests[arm])
    forged["raw_references"][0][key] = "forged-" + forged["raw_references"][0][key]
    with pytest.raises(AssertionError, match="raw|reference"):
        verify_rc3_preoffer_raw_references(f.store, f.world.world_id, forged)


@pytest.mark.parametrize("key", ("organization_id", "facility_id", "contract_id", "source_id"))
def test_cross_slot_valid_but_wrong_uuid_is_rejected(five_openings, key):
    manifests, fixtures = _anchored(five_openings)
    f = fixtures["V3-P12"]
    forged = deepcopy(manifests["V3-P12"])
    forged["raw_references"][0][key] = forged["raw_references"][1][key]
    with pytest.raises(AssertionError, match="raw|reference"):
        verify_rc3_preoffer_raw_references(f.store, f.world.world_id, forged)


@pytest.mark.parametrize("key,table,id_column", (
    ("organization_id", "organizations", "organization_id"),
    ("facility_id", "organization_facilities", "facility_id"),
    ("contract_id", "employment_contracts", "contract_id"),
    ("source_id", "renewable_sources", "source_id"),
))
def test_foreign_persisted_registry_is_not_an_opening_proof(
    five_openings, tmp_path, key, table, id_column,
):
    manifests, fixtures = _anchored(five_openings)
    f = fixtures["V3-P12"]
    ref = manifests["V3-P12"]["raw_references"][0]
    cloned = _copy_db(f.store, tmp_path / (table + ".sqlite"))
    with cloned._connect() as c:
        c.execute(
            f"UPDATE {table} SET world_id=? WHERE {id_column}=?",
            ("foreign-world", ref[key]),
        )
    with pytest.raises(AssertionError, match="foreign|Absent|linkage"):
        verify_rc3_preoffer_raw_references(
            cloned, f.world.world_id, manifests["V3-P12"],
        )


@pytest.mark.parametrize("corruption", ("contract_manager", "facility_org", "source_location", "slot_plan"))
def test_same_world_mismatched_relationship_rejected(five_openings, tmp_path, corruption):
    manifests, fixtures = _anchored(five_openings)
    f = fixtures["V3-P12"]
    refs = manifests["V3-P12"]["raw_references"]
    original = refs[0]
    cloned = _copy_db(f.store, tmp_path / (corruption + ".sqlite"))
    with cloned._connect() as c:
        if corruption == "contract_manager":
            row = c.execute(
                "SELECT contract_json FROM employment_contracts WHERE contract_id=?",
                (original["contract_id"],),
            ).fetchone()
            contract = json.loads(row["contract_json"])
            contract["employer_character_id"] = refs[1]["manager"]
            c.execute(
                "UPDATE employment_contracts SET contract_json=? WHERE contract_id=?",
                (json.dumps(contract), original["contract_id"]),
            )
        elif corruption == "facility_org":
            c.execute(
                "UPDATE organization_facilities SET organization_id=? WHERE facility_id=?",
                (refs[1]["organization_id"], original["facility_id"]),
            )
        elif corruption == "source_location":
            row = c.execute(
                "SELECT source_json FROM renewable_sources WHERE source_id=?",
                (original["source_id"],),
            ).fetchone()
            source = json.loads(row["source_json"])
            source["location_id"] = "foreign-location"
            c.execute(
                "UPDATE renewable_sources SET source_json=? WHERE source_id=?",
                (json.dumps(source), original["source_id"]),
            )
        else:
            c.execute(
                """UPDATE v3_economic_slot_plan SET organization_id=?
                   WHERE world_id=? AND phase='harvest' AND actor_id=?""",
                (refs[1]["organization_id"], f.world.world_id, original["worker"]),
            )
    with pytest.raises(AssertionError, match="linkage|ownership|entity|plan"):
        verify_rc3_preoffer_raw_references(
            cloned, f.world.world_id, manifests["V3-P12"],
        )


def test_missing_preoffer_record_fails_closed_and_update_delete_blocked(
    five_openings, tmp_path,
):
    manifests, fixtures = _anchored(five_openings)
    f = fixtures["V3-P12"]
    wid = f.world.world_id
    with f.store._connect() as c:
        with pytest.raises(sqlite3.IntegrityError, match="immutable"):
            c.execute(
                "UPDATE rc3_opening_reference_attestations_v1 SET matching_sha256=? WHERE world_id=?",
                ("forged", wid),
            )
        with pytest.raises(sqlite3.IntegrityError, match="immutable"):
            c.execute(
                "DELETE FROM rc3_opening_reference_attestations_v1 WHERE world_id=?",
                (wid,),
            )
    cloned = _copy_db(f.store, tmp_path / "missing-attestation.sqlite")
    with cloned._connect() as c:
        c.execute("DROP TRIGGER rc3_opening_refs_no_delete_v1")
        c.execute(
            "DELETE FROM rc3_opening_reference_attestations_v1 WHERE world_id=?",
            (wid,),
        )
    with pytest.raises(AssertionError, match="attestation"):
        verify_rc3_preoffer_raw_references(cloned, wid, manifests["V3-P12"])

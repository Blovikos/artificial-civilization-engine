"""Independent QA #132 stacked Economist #170/#171 provenance and rollback gates.

Tests deliberately preserve original QA #166 and all production mechanics.
The two relationship mutations use isolated SQLite backups; they MUST be
rejected even though the historical raw UUID attestation stays unchanged.
"""
from copy import deepcopy
import json
from pathlib import Path
import sqlite3

import pytest

from app.experiments.paid_harvest_economic_audit import (
    attest_rc3_raw_preoffer_references,
)
from app.experiments.rc3_economic_prescreen import (
    compare_rc3_opening_arms, verify_rc3_preoffer_raw_references,
)
from app.persistence.sqlite_store import SQLiteStore
from test_rc3_economic_prescreen import five_openings


def _opening(five_openings):
    manifests, fixtures = five_openings
    assert compare_rc3_opening_arms(manifests)["matched"]
    f = fixtures["V3-P12"]
    f.dispatcher()  # Valid immutable dispatcher plan; no decisions.
    world_id = f.world.world_id
    assert len(verify_rc3_preoffer_raw_references(
        f.store, world_id, manifests["V3-P12"]
    )) == 64
    return manifests, f


def _copy(store, path: Path):
    with sqlite3.connect(str(store.database_path)) as src:
        with sqlite3.connect(str(path)) as dest:
            src.backup(dest)
    return SQLiteStore(path)


def test_qa_original_raw_org_forgery_stays_red(five_openings):
    manifests, f = _opening(five_openings)
    forged = deepcopy(manifests["V3-P12"])
    forged["raw_references"][0]["organization_id"] = (
        "forged-" + forged["raw_references"][0]["organization_id"]
    )
    with pytest.raises(AssertionError, match="raw|reference"):
        verify_rc3_preoffer_raw_references(
            f.store, f.world.world_id, forged,
        )
    # An unmodified manifest remains valid after the negative control.
    assert len(verify_rc3_preoffer_raw_references(
        f.store, f.world.world_id, manifests["V3-P12"]
    )) == 64


def test_qa_cross_worker_payroll_wallet_forgery_fails_closed(
    five_openings, tmp_path,
):
    """Change only persisted worker_account_id, not worker/contract/raw UUIDs."""
    manifests, f = _opening(five_openings)
    refs = manifests["V3-P12"]["raw_references"]
    cloned = _copy(f.store, tmp_path / "worker_wallet.sqlite")
    with cloned._connect() as c:
        wallet = c.execute(
            """SELECT account_id FROM economic_accounts
               WHERE world_id=? AND account_type='character' AND owner_id=?""",
            (f.world.world_id, refs[1]["worker"]),
        ).fetchone()["account_id"]
        row = c.execute(
            "SELECT contract_json FROM employment_contracts WHERE contract_id=?",
            (refs[0]["contract_id"],),
        ).fetchone()
        forged = json.loads(row["contract_json"])
        assert forged["worker_account_id"] != wallet
        forged["worker_account_id"] = wallet
        c.execute(
            "UPDATE employment_contracts SET contract_json=? WHERE contract_id=?",
            (json.dumps(forged), refs[0]["contract_id"]),
        )
    # Persisted wages must never be certified for another worker's wallet.
    with pytest.raises(AssertionError, match="account|wallet|linkage|raw"):
        verify_rc3_preoffer_raw_references(
            cloned, f.world.world_id, manifests["V3-P12"],
        )
    assert len(verify_rc3_preoffer_raw_references(
        f.store, f.world.world_id, manifests["V3-P12"]
    )) == 64


def test_qa_org_treasury_rerouted_to_other_real_firm_fails_closed(
    five_openings, tmp_path,
):
    """Two internally matching JSON rows, but treasury is owned by another firm."""
    manifests, f = _opening(five_openings)
    refs = manifests["V3-P12"]["raw_references"]
    cloned = _copy(f.store, tmp_path / "treasury.sqlite")
    with cloned._connect() as c:
        other = c.execute(
            "SELECT organization_json FROM organizations WHERE organization_id=?",
            (refs[1]["organization_id"],),
        ).fetchone()
        other_treasury = json.loads(other["organization_json"])["treasury_account_id"]
        orgrow = c.execute(
            "SELECT organization_json FROM organizations WHERE organization_id=?",
            (refs[0]["organization_id"],),
        ).fetchone()
        org = json.loads(orgrow["organization_json"])
        assert org["treasury_account_id"] != other_treasury
        org["treasury_account_id"] = other_treasury
        c.execute(
            "UPDATE organizations SET organization_json=? WHERE organization_id=?",
            (json.dumps(org), refs[0]["organization_id"]),
        )
        contractrow = c.execute(
            "SELECT contract_json FROM employment_contracts WHERE contract_id=?",
            (refs[0]["contract_id"],),
        ).fetchone()
        contract = json.loads(contractrow["contract_json"])
        contract["employer_account_id"] = other_treasury
        c.execute(
            "UPDATE employment_contracts SET contract_json=? WHERE contract_id=?",
            (json.dumps(contract), refs[0]["contract_id"]),
        )
        owner = c.execute(
            "SELECT owner_id,account_type FROM economic_accounts WHERE account_id=?",
            (other_treasury,),
        ).fetchone()
        assert owner["owner_id"] == refs[1]["organization_id"]
        assert owner["account_type"] == "organization"
    # Same currency and an existing account are not sufficient: owner must match.
    with pytest.raises(AssertionError, match="treasury|account|ownership|linkage"):
        verify_rc3_preoffer_raw_references(
            cloned, f.world.world_id, manifests["V3-P12"],
        )
    assert len(verify_rc3_preoffer_raw_references(
        f.store, f.world.world_id, manifests["V3-P12"]
    )) == 64


def test_qa_failed_attestation_insert_does_not_leave_partial_anchor(
    five_openings, tmp_path,
):
    """SQLite AFTER INSERT crash must roll back the entire provenance record."""
    manifests, f = _opening(five_openings)
    cloned = _copy(f.store, tmp_path / "attestation_rollback.sqlite")
    world_id = f.world.world_id
    with cloned._connect() as c:
        c.execute("DROP TRIGGER rc3_opening_refs_no_delete_v1")
        c.execute(
            "DELETE FROM rc3_opening_reference_attestations_v1 WHERE world_id=?",
            (world_id,),
        )
        c.execute(
            """CREATE TRIGGER qa_fault_opening_refs AFTER INSERT
               ON rc3_opening_reference_attestations_v1
               BEGIN SELECT RAISE(ABORT,'qa injected post-insert failure'); END"""
        )
    with pytest.raises(sqlite3.IntegrityError, match="qa injected"):
        attest_rc3_raw_preoffer_references(
            cloned, world_id, manifests["V3-P12"],
        )
    with cloned._connect() as c:
        assert c.execute(
            "SELECT COUNT(*) FROM rc3_opening_reference_attestations_v1 WHERE world_id=?",
            (world_id,),
        ).fetchone()[0] == 0
        c.execute("DROP TRIGGER qa_fault_opening_refs")
    # Recovery on the untouched opening is allowed exactly once.
    attest_rc3_raw_preoffer_references(cloned, world_id, manifests["V3-P12"])
    assert len(verify_rc3_preoffer_raw_references(
        cloned, world_id, manifests["V3-P12"]
    )) == 64
    with cloned._connect() as c:
        assert c.execute(
            "SELECT COUNT(*) FROM rc3_opening_reference_attestations_v1 WHERE world_id=?",
            (world_id,),
        ).fetchone()[0] == 1

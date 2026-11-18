"""#168: economic account owner certificates must reject persisted registry forgeries.

The independent QA #173 tests remain untouched; this owner suite checks both
SQLite row and account_json views, using disposable database copies only.
"""
import json
import sqlite3

import pytest

from app.experiments.rc3_economic_prescreen import (
    compare_rc3_opening_arms, verify_rc3_preoffer_raw_references,
)
from app.persistence.sqlite_store import SQLiteStore
from test_rc3_economic_prescreen import five_openings


def _open(five_openings):
    manifests, fixtures = five_openings
    assert compare_rc3_opening_arms(manifests)["matched"]
    f = fixtures["V3-P12"]
    f.dispatcher()  # Persist the opening plan; do not dispatch any decision.
    return manifests["V3-P12"], f


def _clone(store, target):
    with sqlite3.connect(str(store.database_path)) as original:
        with sqlite3.connect(str(target)) as clone:
            original.backup(clone)
    return SQLiteStore(target)


def _account_ids(c, refs, kind):
    ref = refs[0]
    if kind == "character":
        row = c.execute(
            "SELECT contract_json FROM employment_contracts WHERE contract_id=?",
            (ref["contract_id"],),
        ).fetchone()
        account_id = json.loads(row["contract_json"])["worker_account_id"]
        other_owner = refs[1]["worker"]
    else:
        row = c.execute(
            "SELECT organization_json FROM organizations WHERE organization_id=?",
            (ref["organization_id"],),
        ).fetchone()
        account_id = json.loads(row["organization_json"])["treasury_account_id"]
        other_owner = refs[1]["organization_id"]
    assert c.execute(
        "SELECT owner_id FROM economic_accounts WHERE account_id=?",
        (account_id,),
    ).fetchone()["owner_id"] != other_owner
    return account_id, other_owner


def test_account_provenance_valid_independent_arms_and_reopen(five_openings):
    manifests, fixtures = five_openings
    assert compare_rc3_opening_arms(manifests)["matched"]
    assert manifests["V3-U12"]["raw_references"] != manifests["V3-P12"]["raw_references"]
    for arm, f in fixtures.items():
        f.dispatcher()
        digest = verify_rc3_preoffer_raw_references(
            f.store, f.world.world_id, manifests[arm],
        )
        assert len(digest) == 64
        assert verify_rc3_preoffer_raw_references(
            SQLiteStore(f.store.database_path), f.world.world_id, manifests[arm],
        ) == digest


@pytest.mark.parametrize("kind", ["character", "organization"])
@pytest.mark.parametrize("mutation", [
    "missing", "foreign_world", "wrong_owner", "wrong_type", "wrong_currency",
    "json_world", "json_owner", "json_type", "json_currency", "json_account_id",
    "stale_balance", "json_overdraft",
])
def test_raw_account_registry_corruption_fails_closed(
    five_openings, tmp_path, kind, mutation,
):
    manifest, f = _open(five_openings)
    witness = verify_rc3_preoffer_raw_references(f.store, f.world.world_id, manifest)
    cloned = _clone(f.store, tmp_path / f"{kind}-{mutation}.sqlite")
    with cloned._connect() as c:
        account_id, other_owner = _account_ids(c, manifest["raw_references"], kind)
        row = c.execute(
            "SELECT * FROM economic_accounts WHERE account_id=?",
            (account_id,),
        ).fetchone()
        if mutation == "missing":
            c.execute("DELETE FROM economic_accounts WHERE account_id=?", (account_id,))
        elif mutation in ("foreign_world", "wrong_owner", "wrong_type", "wrong_currency",
                          "stale_balance"):
            field, forged = {
                "foreign_world": ("world_id", "foreign-rc3-world"),
                "wrong_owner": ("owner_id", "unrecognized-" + other_owner),
                "wrong_type": ("account_type", (
                    "organization" if kind == "character" else "character"
                )),
                "wrong_currency": ("currency", "EUR"),
                "stale_balance": ("balance_minor", row["balance_minor"] + 1),
            }[mutation]
            c.execute(
                f"UPDATE economic_accounts SET {field}=? WHERE account_id=?",
                (forged, account_id),
            )
        else:
            account = json.loads(row["account_json"])
            field, forged = {
                "json_world": ("world_id", "foreign-rc3-world"),
                "json_owner": ("owner_id", other_owner),
                "json_type": ("account_type", (
                    "organization" if kind == "character" else "character"
                )),
                "json_currency": ("currency", "EUR"),
                "json_account_id": ("account_id", "forged-account-id"),
                "json_overdraft": ("allow_overdraft", True),
            }[mutation]
            account[field] = forged
            c.execute(
                "UPDATE economic_accounts SET account_json=? WHERE account_id=?",
                (json.dumps(account), account_id),
            )
    # The binding, world, firm IDs, worker IDs and all other accounts are valid.
    with pytest.raises(AssertionError, match=r"account|wallet|linkage|ownership"):
        verify_rc3_preoffer_raw_references(cloned, f.world.world_id, manifest)
    # Isolated mutation never poisons the actual historical opening witness.
    assert verify_rc3_preoffer_raw_references(
        SQLiteStore(f.store.database_path), f.world.world_id, manifest,
    ) == witness

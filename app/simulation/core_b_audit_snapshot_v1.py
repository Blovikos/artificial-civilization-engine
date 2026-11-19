"""Core #247: fail-closed, read-only validation for a borrowed B audit snapshot.

The owner of a borrowed connection keeps full transaction and close ownership.
This is an observer-only precondition, not a SQLite writer/transaction manager.
"""
from __future__ import annotations

import os
from pathlib import Path
import sqlite3

from app.persistence.sqlite_store import SQLiteStore


def validate_borrowed_audit_snapshot_v1(
    store: SQLiteStore,
    connection: sqlite3.Connection,
    blocked: type[ValueError],
) -> None:
    """Require a clean, active, read-only snapshot of this store's on-disk DB.

    query_only can be enabled *after* uncommitted DML; total_changes makes
    that unsafe case fail closed. It also conservatively rejects reused
    connections with historical committed DML. Auditors must borrow a fresh
    SELECT-only connection, not a previously used writer.
    """
    if not isinstance(connection, sqlite3.Connection):
        raise blocked("Borrowed audit snapshot requires a SQLite connection")
    if not connection.in_transaction:
        raise blocked("Borrowed audit snapshot requires an active transaction")
    if connection.total_changes != 0:
        raise blocked("Borrowed audit snapshot connection has prior writes")

    # PRAGMA query_only is necessary but does not imply an active BEGIN or
    # prevent earlier uncommitted writes; all three gates are independent.
    try:
        mode = connection.execute("PRAGMA query_only").fetchone()
        databases = connection.execute("PRAGMA database_list").fetchall()
        claimed = store.database_path
        if (not isinstance(claimed, str)
                or claimed == ":memory:" or claimed.startswith("file:")):
            raise blocked("Borrowed audit snapshot needs a file-backed store")
        if mode is None or mode[0] != 1:
            raise blocked("Borrowed audit snapshot must use PRAGMA query_only=ON")
        # Reject temporary table shadowing and ATTACH aliases in unqualified
        # evidence queries; the trusted Economist path has only main.
        if (len(databases) != 1 or databases[0][1] != "main"
                or not databases[0][2]):
            raise blocked("Borrowed audit snapshot needs one on-disk main DB")
        expected = Path(claimed).resolve(strict=True)
        actual = Path(databases[0][2]).resolve(strict=True)
        if not expected.is_file() or not actual.is_file():
            raise blocked("Borrowed audit snapshot has no on-disk DB identity")
        if not os.path.samefile(expected, actual):
            raise blocked("Borrowed audit snapshot refers to a foreign store")
        # A deferred BEGIN alone has no pinned SQLite read snapshot until its
        # first actual read. This SELECT pins main within the caller's BEGIN.
        connection.execute("SELECT name FROM main.sqlite_master LIMIT 1").fetchone()
    except (sqlite3.Error, OSError) as exc:
        raise blocked("Borrowed audit snapshot identity/read check failed") from exc

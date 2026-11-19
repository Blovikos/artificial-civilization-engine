"""Core #247: fail-closed, read-only validation for a borrowed B audit snapshot.

The owner of a borrowed connection keeps full transaction and close ownership.
This is an observer-only precondition, not a SQLite writer/transaction manager.
"""
from __future__ import annotations

import os
from contextlib import closing
from pathlib import Path
import sqlite3

from app.persistence.sqlite_store import SQLiteStore



def _schema_state(connection: sqlite3.Connection) -> tuple:
    """Read the schema and generation in one pinned, connection-local snapshot.

    SQLite total_changes deliberately excludes DDL such as ALTER TABLE and
    CREATE TABLE AS SELECT. Inspecting the schema alone on the borrowed
    connection cannot reveal that those changes are not committed.
    """
    entries = tuple(tuple(row) for row in connection.execute(
        "SELECT type,name,tbl_name,sql FROM main.sqlite_master "
        "ORDER BY type,name,tbl_name,sql"
    ).fetchall())
    version = connection.execute("PRAGMA main.schema_version").fetchone()
    if version is None:
        raise sqlite3.DatabaseError("Absent main schema generation")
    return version[0], entries


def validate_borrowed_audit_snapshot_v1(
    store: SQLiteStore,
    connection: sqlite3.Connection,
    blocked: type[ValueError],
) -> None:
    """Require a clean, active, read-only snapshot of this store's on-disk DB.

    query_only can be enabled *after* uncommitted DML; total_changes makes
    that unsafe DML case fail closed; a separate committed-schema comparison\n    guards against uncommitted DDL. It also conservatively rejects reused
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
        # First SELECT pins the caller's deferred BEGIN. A read-only second
        # connection examines only the committed *schema*, never the world
        # evidence. The actual v1/v2/Economist proofs still share precisely
        # one caller-owned snapshot. Divergence fails closed: SQLite DDL can
        # mutate a transaction without increasing total_changes (e.g. CTAS),
        # even if query_only was enabled afterwards.
        borrowed_schema = _schema_state(connection)
        with closing(sqlite3.connect(expected.as_uri() + "?mode=ro", uri=True)) as baseline:
            baseline.execute("BEGIN")
            committed_schema = _schema_state(baseline)
        if borrowed_schema != committed_schema:
            raise blocked("Borrowed audit snapshot contains uncommitted schema changes")
    except (sqlite3.Error, OSError) as exc:
        raise blocked("Borrowed audit snapshot identity/read check failed") from exc

"""Validate managed SQLite ledgers without creating or modifying a database."""

from collections.abc import Generator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from pathlib import Path
import sqlite3
import uuid

from app.database import Base

EXPECTED_HEAD_REVISION = "0005_day5_sqlite_and_offline_ops"
BUSINESS_TABLES = (
    "users", "products", "suppliers", "sales", "sale_items", "purchases",
    "purchase_items", "sales_returns", "return_items", "stock_movements",
)


@dataclass(frozen=True)
class LedgerInfo:
    instance_id: str
    environment: str
    initialized: bool
    has_admin: bool
    counts: dict[str, int]


class IncompatibleLedger(ValueError):
    """The file does not match the current SmartRetail ledger contract."""


@contextmanager
def open_sqlite_file(
    path: Path, *, mode: str = "ro", immutable: bool = False, timeout: float = 2.0,
) -> Generator[sqlite3.Connection, None, None]:
    uri = f"{path.resolve().as_uri()}?mode={mode}"
    if immutable:
        uri += "&immutable=1"
    with closing(sqlite3.connect(uri, uri=True, timeout=timeout)) as connection:
        connection.execute("PRAGMA trusted_schema = OFF")
        connection.execute("PRAGMA foreign_keys = ON")
        yield connection


def collect_record_counts(connection: sqlite3.Connection) -> dict[str, int]:
    tables = (*BUSINESS_TABLES, "categories", "document_counters", "store_settings")
    return {table: connection.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0] for table in tables}


def inspect_ledger(path: Path, *, immutable: bool, check_integrity: bool = True) -> LedgerInfo:
    with open_sqlite_file(path, immutable=immutable) as connection:
        if check_integrity:
            if connection.execute("PRAGMA integrity_check(1)").fetchall() != [("ok",)]:
                raise IncompatibleLedger("SQLite integrity check failed.")
            if connection.execute("PRAGMA foreign_key_check").fetchone() is not None:
                raise IncompatibleLedger("SQLite foreign-key check failed.")
        tables = {
            name for (name,) in connection.execute("SELECT name FROM sqlite_schema WHERE type = 'table'")
        }
        required = {"alembic_version", *Base.metadata.tables.keys()}
        if not required.issubset(tables):
            raise IncompatibleLedger("Required SmartRetail tables are missing.")
        if connection.execute("SELECT version_num FROM alembic_version").fetchall() != [(EXPECTED_HEAD_REVISION,)]:
            raise IncompatibleLedger(f"Backup requires SmartRetail schema {EXPECTED_HEAD_REVISION}.")
        for table in Base.metadata.sorted_tables:
            columns = {column[1] for column in connection.execute(f'PRAGMA table_info("{table.name}")')}
            if not set(table.columns.keys()).issubset(columns):
                raise IncompatibleLedger(f"Required columns are missing from {table.name}.")
        stores = connection.execute(
            "SELECT setup_mode, db_instance_id, setup_completed FROM store_settings WHERE singleton_key = 1"
        ).fetchall()
        if len(stores) != 1 or stores[0][0] not in {"PRODUCTION", "DEMO"}:
            raise IncompatibleLedger("The ledger is missing a valid store identity.")
        mode, instance, initialized = stores[0]
        try:
            instance_id = str(uuid.UUID(str(instance)))
        except ValueError as exc:
            raise IncompatibleLedger("The ledger database instance ID is invalid.") from exc
        has_admin = connection.execute(
            "SELECT 1 FROM users WHERE role = 'admin' AND is_active = 1 LIMIT 1"
        ).fetchone() is not None
        return LedgerInfo(instance_id, mode.lower(), bool(initialized), has_admin, collect_record_counts(connection))


def sqlite_sidecars(path: Path) -> tuple[Path, ...]:
    sidecars = (Path(f"{path}{suffix}") for suffix in ("-wal", "-shm", "-journal"))
    return tuple(sidecar for sidecar in sidecars if sidecar.exists() or sidecar.is_symlink())

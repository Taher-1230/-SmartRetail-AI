"""Validate managed SQLite ledgers without creating or modifying a database."""

from collections.abc import Generator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from pathlib import Path
import sqlite3
import uuid

from app.database import Base
from app.services.sqlite_schema_022 import SCHEMA_022

LEGACY_022_REVISION = "0005_day5_sqlite_and_offline_ops"
EXPECTED_HEAD_REVISION = "0011_day6_wedding_orders"
BUSINESS_TABLES = (
    "users", "products", "suppliers", "sales", "sale_items", "purchases",
    "purchase_items", "sales_returns", "return_items", "stock_movements",
    "customers", "journal_entries", "journal_postings", "payments",
    "payment_allocations", "legacy_reconciliations", "cash_sessions", "expenses",
    "retail_orders", "order_items", "order_tenders", "order_events",
)


@dataclass(frozen=True)
class LedgerInfo:
    instance_id: str
    environment: str
    initialized: bool
    has_admin: bool
    counts: dict[str, int]
    schema_version: str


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


def _ledger_contract(connection: sqlite3.Connection) -> tuple[str, dict[str, set[str]]]:
    tables = {
        name for _, name, kind, *_ in connection.execute("PRAGMA table_list")
        if kind == "table"
    }
    if "alembic_version" not in tables:
        raise IncompatibleLedger("The ledger has no SmartRetail schema version.")
    versions = connection.execute("SELECT version_num FROM alembic_version").fetchall()
    if versions == [(LEGACY_022_REVISION,)]:
        version = LEGACY_022_REVISION
        required = {name: set(columns) for name, columns in SCHEMA_022.items()}
        objects = connection.execute(
            "SELECT 1 FROM sqlite_schema WHERE type IN ('trigger', 'view') LIMIT 1"
        ).fetchone()
        if objects:
            raise IncompatibleLedger("The 0.2.2 ledger contains unexpected triggers or views.")
    elif versions == [(EXPECTED_HEAD_REVISION,)]:
        version = EXPECTED_HEAD_REVISION
        required = {name: set(table.columns.keys()) for name, table in Base.metadata.tables.items()}
        required["alembic_version"] = {"version_num"}
    else:
        raise IncompatibleLedger("This SmartRetail schema revision is unsupported.")
    if not required.keys() <= tables:
        raise IncompatibleLedger("Required SmartRetail tables are missing.")
    for name, expected_columns in required.items():
        columns = {column[1] for column in connection.execute(f'PRAGMA table_info("{name}")')}
        if not expected_columns <= columns:
            raise IncompatibleLedger(f"Required columns are missing from {name}.")
    return version, required


def collect_record_counts(connection: sqlite3.Connection) -> dict[str, int]:
    _, contract = _ledger_contract(connection)
    return _record_counts(connection, contract)


def _record_counts(connection: sqlite3.Connection, contract: dict[str, set[str]]) -> dict[str, int]:
    tables = sorted(contract.keys() - {"alembic_version"})
    return {table: connection.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0] for table in tables}


def inspect_ledger(path: Path, *, immutable: bool, check_integrity: bool = True) -> LedgerInfo:
    with open_sqlite_file(path, immutable=immutable) as connection:
        if check_integrity:
            if connection.execute("PRAGMA integrity_check(1)").fetchall() != [("ok",)]:
                raise IncompatibleLedger("SQLite integrity check failed.")
            if connection.execute("PRAGMA foreign_key_check").fetchone() is not None:
                raise IncompatibleLedger("SQLite foreign-key check failed.")
        version, contract = _ledger_contract(connection)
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
        counts = _record_counts(connection, contract)
        return LedgerInfo(instance_id, mode.lower(), bool(initialized), has_admin, counts, version)


def sqlite_sidecars(path: Path) -> tuple[Path, ...]:
    sidecars = (Path(f"{path}{suffix}") for suffix in ("-wal", "-shm", "-journal"))
    return tuple(sidecar for sidecar in sidecars if sidecar.exists() or sidecar.is_symlink())

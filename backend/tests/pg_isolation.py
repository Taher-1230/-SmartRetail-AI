"""Strict temporary-schema isolation utilities for PostgreSQL integration tests.

Supavisor Session Pooler ignores libpq startup ``options=-csearch_path=...``.
Every isolated PostgreSQL integration test must bind ``SET search_path`` on every
DBAPI connect event and assert ``current_schema()`` before executing DDL or DML.
"""

import re
import uuid

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.orm import Session

SAFE_TEMP_SCHEMA_RE = re.compile(r"^tmp_[a-z0-9_]{4,48}$")


def validate_temp_schema_name(schema_name: str) -> str:
    cleaned = schema_name.strip()
    if cleaned == "public" or not SAFE_TEMP_SCHEMA_RE.match(cleaned):
        raise ValueError(
            f'Refusing unsafe schema "{schema_name}": isolated tests must use a tmp_* schema name.'
        )
    return cleaned


def new_temp_schema_name(prefix: str = "tmp_test") -> str:
    safe_prefix = re.sub(r"[^a-z0-9_]", "_", prefix.lower()).strip("_")
    if not safe_prefix.startswith("tmp_"):
        safe_prefix = f"tmp_{safe_prefix}"
    return validate_temp_schema_name(f"{safe_prefix}_{uuid.uuid4().hex[:10]}")


def create_isolated_pg_schema_engine(database_url: str, schema_name: str) -> Engine:
    """Create a PostgreSQL SQLAlchemy engine strictly bound to a ``tmp_*`` schema."""
    safe_schema = validate_temp_schema_name(schema_name)
    if database_url.startswith("sqlite"):
        raise ValueError("create_isolated_pg_schema_engine requires a PostgreSQL URL.")

    engine = create_engine(database_url, connect_args={"prepare_threshold": None})

    @event.listens_for(engine, "connect")
    def _enforce_search_path(dbapi_conn, _conn_record) -> None:  # type: ignore[no-untyped-def]
        with dbapi_conn.cursor() as cur:
            cur.execute(f'SET search_path TO "{safe_schema}"')
        dbapi_conn.commit()

    return engine


def assert_isolated_schema_active(db: Session, expected_schema: str) -> None:
    """Abort immediately if the session ever points to ``public`` or an unexpected schema."""
    safe_schema = validate_temp_schema_name(expected_schema)
    active = db.execute(text("SELECT current_schema()")).scalar_one()
    if active != safe_schema or active == "public":
        raise RuntimeError(
            f'Database isolation violation: active schema is "{active}", expected "{safe_schema}".'
        )

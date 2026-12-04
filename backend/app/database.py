from collections.abc import Generator
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings


class Base(DeclarativeBase):
    """Declarative base for all SQLAlchemy ORM models."""


class DatabaseConfigurationError(RuntimeError):
    """Raised when DATABASE_URL is missing or misconfigured."""


def normalize_postgres_url(raw_url: str) -> str:
    """Normalize PostgreSQL URLs to use psycopg v3 driver and SSL when targeting remote hosts."""
    trimmed = raw_url.strip()
    if not trimmed:
        raise DatabaseConfigurationError(
            "DATABASE_URL is not configured. Copy backend/.env.example to backend/.env "
            "and set your Supabase PostgreSQL Session Pooler connection string."
        )

    if trimmed.startswith("postgres://"):
        trimmed = "postgresql+psycopg://" + trimmed[len("postgres://") :]
    elif trimmed.startswith("postgresql://"):
        trimmed = "postgresql+psycopg://" + trimmed[len("postgresql://") :]

    parsed = urlparse(trimmed)
    if parsed.scheme.startswith("postgresql"):
        query_params = dict(parse_qsl(parsed.query))
        is_local = parsed.hostname in {"localhost", "127.0.0.1", "::1"}
        if not is_local and "sslmode" not in query_params:
            query_params["sslmode"] = "require"
        rebuilt = parsed._replace(query=urlencode(query_params))
        return urlunparse(rebuilt)

    return trimmed


_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None


def reset_engine() -> None:
    """Dispose the cached engine cleanly (used in tests and config switches)."""
    global _engine, _session_factory
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _session_factory = None


def get_engine() -> Engine:
    """Lazily initialize the SQLAlchemy engine after validating DATABASE_URL."""
    global _engine, _session_factory
    if _engine is None:
        settings = get_settings()
        db_url = normalize_postgres_url(settings.database_url)
        if db_url.startswith("sqlite"):
            _engine = create_engine(
                db_url,
                connect_args={"check_same_thread": False},
            )

            @event.listens_for(_engine, "connect")
            def _sqlite_pragma(dbapi_conn, _conn_record) -> None:  # type: ignore[no-untyped-def]
                cur = dbapi_conn.cursor()
                cur.execute("PRAGMA foreign_keys=ON")
                cur.close()
        else:
            connect_args: dict[str, object] = {}
            if db_url.startswith("postgresql+psycopg"):
                # Safe for both Supabase Session Pooler and Transaction Pooler
                connect_args["prepare_threshold"] = None

            _engine = create_engine(
                db_url,
                pool_pre_ping=True,
                pool_size=5,
                max_overflow=5,
                connect_args=connect_args,
            )
        _session_factory = sessionmaker(bind=_engine, autoflush=False, autocommit=False)
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    if _session_factory is None:
        get_engine()
    assert _session_factory is not None
    return _session_factory


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a scoped database session."""
    session_factory = get_session_factory()
    db = session_factory()
    try:
        yield db
    finally:
        db.close()

"""Dual-database (PostgreSQL + local SQLite WAL) engine, session, and transaction control."""

from collections.abc import Callable, Generator
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
import random
import sqlite3
import threading
import time
from typing import TypeVar
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse
import weakref

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings
from app.utils.app_paths import AppDataPaths, resolve_app_data_paths

T = TypeVar("T")

MIN_SQLITE_VERSION = (3, 35, 0)

_IMMEDIATE_BEGIN_FLAG: ContextVar[bool] = ContextVar("_smartretail_immediate_begin", default=False)
_maintenance_lock = threading.RLock()
_maintenance_mode = False
_maintenance_cond = threading.Condition(_maintenance_lock)
_active_db_requests = 0
_tracked_sessions: weakref.WeakSet[Session] = weakref.WeakSet()
_immediate_engines: weakref.WeakSet[Engine] = weakref.WeakSet()


class Base(DeclarativeBase):
    """Declarative base for all SQLAlchemy ORM models."""


class DatabaseConfigurationError(RuntimeError):
    """Raised when DATABASE_URL or runtime paths are missing or misconfigured."""


class DatabaseCompatibilityError(RuntimeError):
    """Raised when SQLite runtime or schema compatibility fails verification."""


class MaintenanceModeError(RuntimeError):
    """Raised when an operation is attempted during restore maintenance."""


class DrainTimeoutError(RuntimeError):
    """Raised when active database operations exceed the restore drain deadline."""


def verify_sqlite_runtime_version() -> tuple[int, int, int]:
    """Ensure Python sqlite3 supports RETURNING, strict partial indexes, and Online Backup API."""
    ver = sqlite3.sqlite_version_info
    if ver < MIN_SQLITE_VERSION:
        raise DatabaseCompatibilityError(
            f"SQLite runtime {sqlite3.sqlite_version} is unsupported; requires >= 3.35.0."
        )
    return ver


def is_maintenance_mode() -> bool:
    with _maintenance_lock:
        return _maintenance_mode


@contextmanager
def track_db_request() -> Generator[None, None, None]:
    """Track active HTTP/service DB work so restore maintenance can drain cleanly."""
    global _active_db_requests
    with _maintenance_lock:
        if _maintenance_mode:
            raise MaintenanceModeError("Database restore maintenance is in progress.")
        if get_settings().uses_managed_desktop_database and (resolve_desktop_app_paths().config / "restore-pending.json").exists():
            raise MaintenanceModeError("An interrupted ledger restore requires recovery.")
        _active_db_requests += 1
    try:
        yield
    finally:
        with _maintenance_lock:
            _active_db_requests = max(0, _active_db_requests - 1)
            if _active_db_requests == 0:
                _maintenance_cond.notify_all()


@contextmanager
def exclusive_database_maintenance(*, drain_timeout_seconds: float = 5.0) -> Generator[None, None, None]:
    """Claim maintenance once, stop admitting requests, and drain active users."""
    global _maintenance_mode
    with _maintenance_cond:
        if _maintenance_mode:
            raise MaintenanceModeError("Database restore maintenance is already in progress.")
        _maintenance_mode = True
    try:
        deadline = time.monotonic() + drain_timeout_seconds
        with _maintenance_cond:
            while _active_db_requests:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise DrainTimeoutError("Active database operations did not finish before the restore deadline.")
                _maintenance_cond.wait(timeout=remaining)
        yield
    finally:
        with _maintenance_cond:
            _maintenance_mode = False
            _maintenance_cond.notify_all()


def normalize_postgres_url(raw_url: str) -> str:
    """Normalize PostgreSQL URLs to psycopg v3 or preserve valid SQLite URLs cleanly."""
    trimmed = raw_url.strip()
    if not trimmed:
        raise DatabaseConfigurationError(
            "DATABASE_URL is not configured. Desktop mode defaults to local SQLite; "
            "web mode requires a PostgreSQL connection string in backend/.env."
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


def resolve_desktop_app_paths() -> AppDataPaths:
    settings = get_settings()
    return resolve_app_data_paths(
        app_env=settings.app_env,
        desktop_mode=settings.desktop_mode,
        explicit_root=settings.desktop_data_dir,
        active_env=settings.active_env,
    )


def resolve_effective_database_url() -> str:
    """Resolve the managed desktop SQLite path or the configured database URL."""
    settings = get_settings()
    if settings.uses_managed_desktop_database:
        paths = resolve_desktop_app_paths()
        return f"sqlite+pysqlite:///{paths.db_file.as_posix()}"

    explicit = settings.database_url.strip()
    if explicit:
        return normalize_postgres_url(explicit)

    raise DatabaseConfigurationError(
        "DATABASE_URL is not configured. Copy backend/.env.example to backend/.env "
        "and set your PostgreSQL connection string, or run in desktop mode for local SQLite."
    )


def resolve_sqlite_db_path_from_url(db_url: str) -> Path | None:
    """Extract filesystem Path from a sqlite URL, or None for :memory: / non-sqlite."""
    if not db_url.startswith("sqlite"):
        return None
    if ":memory:" in db_url:
        return None
    # Handle sqlite+pysqlite:///C:/... or sqlite:////abs/path
    idx = db_url.find("///")
    if idx == -1:
        return None
    raw_path = db_url[idx + 3 :]
    if raw_path.startswith("/") and len(raw_path) > 2 and raw_path[2] == ":":
        # Windows drive URL like /C:/Users/...
        raw_path = raw_path[1:]
    raw_path = raw_path.split("?", 1)[0]
    if not raw_path or raw_path == ":memory:":
        return None
    return Path(raw_path).resolve()


def _configure_sqlite_engine(engine: Engine, *, is_memory: bool) -> None:
    verify_sqlite_runtime_version()
    _immediate_engines.add(engine)

    @event.listens_for(engine, "connect")
    def _on_sqlite_connect(dbapi_conn, _conn_record) -> None:  # type: ignore[no-untyped-def]
        cur = dbapi_conn.cursor()
        try:
            cur.execute("PRAGMA foreign_keys = ON")
            cur.execute("PRAGMA trusted_schema = OFF")
            cur.execute("PRAGMA recursive_triggers = ON")
            cur.execute("PRAGMA busy_timeout = 5000")
            cur.execute("PRAGMA temp_store = MEMORY")
            if not is_memory:
                cur.execute("PRAGMA journal_mode = WAL")
                cur.execute("PRAGMA synchronous = FULL")
        finally:
            cur.close()
        # Let SQLAlchemy manage BEGIN / BEGIN IMMEDIATE explicitly without implicit pysqlite BEGIN
        dbapi_conn.isolation_level = None

    @event.listens_for(engine, "begin")
    def _on_sqlite_begin(conn) -> None:  # type: ignore[no-untyped-def]
        if _IMMEDIATE_BEGIN_FLAG.get(False):
            conn.exec_driver_sql("BEGIN IMMEDIATE")
        else:
            conn.exec_driver_sql("BEGIN")


def create_app_engine(db_url: str) -> Engine:
    """Create a configured SQLAlchemy Engine for PostgreSQL or SQLite."""
    normalized = normalize_postgres_url(db_url)
    if normalized.startswith("sqlite"):
        db_file = resolve_sqlite_db_path_from_url(normalized)
        is_memory = db_file is None
        if db_file is not None:
            db_file.parent.mkdir(parents=True, exist_ok=True)
        engine = create_engine(
            normalized,
            connect_args={"check_same_thread": False, "timeout": 30.0},
        )
        _configure_sqlite_engine(engine, is_memory=is_memory)
        return engine

    connect_args: dict[str, object] = {}
    if normalized.startswith("postgresql+psycopg"):
        # Safe for both Supabase Session Pooler and Transaction Pooler
        connect_args["prepare_threshold"] = None

    return create_engine(
        normalized,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=5,
        connect_args=connect_args,
    )


_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None


def reset_engine() -> None:
    """Close tracked sessions and dispose the cached engine cleanly."""
    global _engine, _session_factory
    for sess in list(_tracked_sessions):
        try:
            sess.close()
        except Exception:
            pass
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _session_factory = None


def get_engine() -> Engine:
    """Lazily initialize the SQLAlchemy engine using explicit URL or desktop SQLite default."""
    global _engine, _session_factory
    if _engine is None:
        with _maintenance_lock:
            if _maintenance_mode:
                raise MaintenanceModeError("Database is temporarily closed for restore maintenance.")
            db_url = resolve_effective_database_url()
            _engine = create_app_engine(db_url)
            _session_factory = sessionmaker(
                bind=_engine,
                autoflush=False,
                autocommit=False,
                expire_on_commit=False,
            )
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    if _session_factory is None:
        get_engine()
    assert _session_factory is not None
    return _session_factory


def open_tracked_session() -> Session:
    factory = get_session_factory()
    sess = factory()
    _tracked_sessions.add(sess)
    return sess


@contextmanager
def request_db_session() -> Generator[Session, None, None]:
    """Track a request for exactly as long as its database session is usable."""
    with track_db_request():
        db = open_tracked_session()
        try:
            yield db
        finally:
            try:
                db.close()
            finally:
                _tracked_sessions.discard(db)


def get_db() -> Generator[Session, None, None]:
    with request_db_session() as db:
        yield db


def _is_sqlite_busy_error(exc: OperationalError) -> bool:
    msg = str(exc).lower()
    return "database is locked" in msg or "database table is locked" in msg or "busy" in msg


@event.listens_for(Session, "after_flush")
def _mark_pending_flushes(session: Session, _flush_context) -> None:  # type: ignore[no-untyped-def]
    session.info["has_pending_flushes"] = True


@event.listens_for(Session, "after_commit")
def _clear_pending_on_commit(session: Session) -> None:
    session.info["has_pending_flushes"] = False


@event.listens_for(Session, "after_rollback")
def _clear_pending_on_rollback(session: Session) -> None:
    session.info["has_pending_flushes"] = False


def run_in_write_transaction(
    db: Session,
    fn: Callable[[Session], T],
    *,
    max_busy_retries: int = 4,
) -> T:
    """Execute a complete write unit-of-work safely across SQLite (BEGIN IMMEDIATE) and PostgreSQL.

    Safety guarantees:
    1. Refuses to proceed if the caller already holds uncommitted ORM changes (new/dirty/deleted
       or flushed-but-uncommitted rows) so pending business state is never silently discarded.
    2. On SQLite engines created via create_app_engine(), ends any clean read-only autobegin
       snapshot (if present) and acquires ``BEGIN IMMEDIATE`` BEFORE executing business reads.
    3. Retries ONLY when lock acquisition fails prior to committing or producing side effects.
    4. Rolls back cleanly on any error.
    """
    if db.new or db.dirty or db.deleted or db.info.get("has_pending_flushes"):
        raise RuntimeError(
            "Refusing to begin an isolated write transaction while uncommitted session changes exist."
        )

    bind = db.get_bind()
    dialect_name = bind.dialect.name
    engine_obj = bind.engine if hasattr(bind, "engine") else bind
    uses_immediate = engine_obj in _immediate_engines

    if dialect_name != "sqlite":
        # Preserve PostgreSQL transaction and SELECT ... FOR UPDATE locking behavior.
        try:
            result = fn(db)
            db.commit()
            return result
        except Exception:
            db.rollback()
            raise

    # Close any prior clean read-only snapshot so BEGIN IMMEDIATE starts at transaction boundary
    if db.in_transaction():
        db.rollback()

    attempt = 0
    while True:
        attempt += 1
        token = _IMMEDIATE_BEGIN_FLAG.set(uses_immediate)
        try:
            with db.begin():
                result = fn(db)
            return result
        except OperationalError as exc:
            db.rollback()
            if attempt < max_busy_retries and _is_sqlite_busy_error(exc):
                time.sleep(0.03 * attempt + random.uniform(0.0, 0.025))
                continue
            raise
        except Exception:
            db.rollback()
            raise
        finally:
            _IMMEDIATE_BEGIN_FLAG.reset(token)


def check_sqlite_integrity(db_path: Path) -> tuple[bool, list[str]]:
    """Verify PRAGMA quick_check/integrity_check and PRAGMA foreign_key_check on a SQLite file."""
    verify_sqlite_runtime_version()
    conn = sqlite3.connect(str(db_path), timeout=5.0)
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        integrity_rows = conn.execute("PRAGMA integrity_check").fetchall()
        integrity_msgs = [str(r[0]) for r in integrity_rows if str(r[0]).lower() != "ok"]
        fk_rows = conn.execute("PRAGMA foreign_key_check").fetchall()
        fk_msgs = [f"FK violation: {row}" for row in fk_rows]
        errors = integrity_msgs + fk_msgs
        return len(errors) == 0, errors
    finally:
        conn.close()

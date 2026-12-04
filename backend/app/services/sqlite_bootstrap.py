"""SQLite desktop database bootstrap, Alembic migration orchestration, and integrity/crash recovery."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
import json
import logging
import os
from pathlib import Path
import shutil
import sqlite3
import sys
import uuid

from alembic import command
from alembic.config import Config
from sqlalchemy import func, select, text

from app.config import get_settings
from app.database import (
    DatabaseCompatibilityError,
    check_sqlite_integrity,
    get_engine,
    reset_engine,
    resolve_effective_database_url,
    resolve_sqlite_db_path_from_url,
    verify_sqlite_runtime_version,
)
from app.models import StoreSetting, User
from app.utils.app_paths import (
    AppDataPaths,
    check_disk_space_bytes,
    read_db_state,
    resolve_app_data_paths,
    try_restrict_windows_acl,
    write_db_state,
)

logger = logging.getLogger(__name__)

EXPECTED_HEAD_REVISION = "0005_day5_sqlite_and_offline_ops"


@dataclass
class BootstrapStatus:
    mode: str
    active_environment: str
    database_dialect: str
    database_status: str  # ready | needs_setup | recovery_required | unconfigured | maintenance
    setup_completed: bool
    has_admin: bool
    schema_version: str | None = None
    db_path: str | None = None
    error_code: str | None = None
    message: str | None = None
    extra: dict[str, object] = field(default_factory=dict)


def _locate_alembic_paths() -> tuple[Path, Path]:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        base = Path(getattr(sys, "_MEIPASS")).resolve()
        if (base / "alembic.ini").exists():
            return base / "alembic.ini", base / "alembic"
        exe_parent = Path(sys.executable).resolve().parent
        return exe_parent / "alembic.ini", exe_parent / "alembic"
    backend_dir = Path(__file__).resolve().parents[2]
    return backend_dir / "alembic.ini", backend_dir / "alembic"


def _run_alembic_upgrade_sqlite(db_path: Path, target_revision: str = "head") -> None:
    ini_path, script_dir = _locate_alembic_paths()
    if not ini_path.exists() or not script_dir.exists():
        raise FileNotFoundError(f"Alembic scripts missing at {script_dir}")
    cfg = Config(str(ini_path))
    cfg.set_main_option("script_location", str(script_dir))
    # Escape % cleanly for configparser safety
    url = f"sqlite+pysqlite:///{db_path.as_posix()}".replace("%", "%%")
    cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(cfg, target_revision)


def _read_sqlite_schema_version(db_path: Path) -> str | None:
    conn = sqlite3.connect(str(db_path), timeout=5.0)
    try:
        has_table = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='alembic_version'"
        ).fetchone()
        if not has_table:
            return None
        row = conn.execute("SELECT version_num FROM alembic_version LIMIT 1").fetchone()
        return str(row[0]) if row and row[0] else None
    finally:
        conn.close()


def _create_online_snapshot(src_db: Path, dst_db: Path) -> str:
    """Create an atomic snapshot using SQLite Online Backup API and verify checksum + integrity."""
    dst_db.parent.mkdir(parents=True, exist_ok=True)
    tmp_dst = dst_db.with_suffix(".db.tmp")
    if tmp_dst.exists():
        tmp_dst.unlink()

    src_conn = sqlite3.connect(str(src_db), timeout=10.0)
    dst_conn = sqlite3.connect(str(tmp_dst), timeout=10.0)
    try:
        src_conn.backup(dst_conn)
        dst_conn.commit()
    finally:
        dst_conn.close()
        src_conn.close()

    ok, errs = check_sqlite_integrity(tmp_dst)
    if not ok:
        tmp_dst.unlink(missing_ok=True)
        raise RuntimeError(f"Snapshot integrity check failed: {'; '.join(errs)}")

    os.replace(tmp_dst, dst_db)
    hasher = hashlib.sha256()
    with dst_db.open("rb") as fh:
        while True:
            chunk = fh.read(65536)
            if not chunk:
                break
            hasher.update(chunk)
    return hasher.hexdigest()


def _reconcile_interrupted_restore(paths: AppDataPaths) -> None:
    """Recover safely if a previous restore crashed mid-swap while restore-pending.json existed."""
    marker = paths.config / "restore-pending.json"
    if not marker.exists():
        return

    logger.warning("Detected incomplete restore marker at %s; attempting recovery.", marker)
    bak_db = paths.db_file.with_suffix(".db.bak")
    staged_new = paths.db_file.with_suffix(".db.restoring")

    if staged_new.exists():
        ok, _ = check_sqlite_integrity(staged_new)
        if ok:
            os.replace(staged_new, paths.db_file)
            marker.unlink(missing_ok=True)
            bak_db.unlink(missing_ok=True)
            return
        staged_new.unlink(missing_ok=True)

    if bak_db.exists() and not paths.db_file.exists():
        os.replace(bak_db, paths.db_file)

    marker.unlink(missing_ok=True)


def initialize_desktop_sqlite_if_needed(paths: AppDataPaths | None = None) -> BootstrapStatus:
    """Initialize or validate desktop SQLite database safely on startup without destroying data."""
    settings = get_settings()
    if paths is None:
        paths = resolve_app_data_paths(
            app_env=settings.app_env,
            desktop_mode=settings.desktop_mode,
            explicit_root=settings.desktop_data_dir,
            active_env=settings.active_env,
        )

    try:
        verify_sqlite_runtime_version()
    except DatabaseCompatibilityError as exc:
        return BootstrapStatus(
            mode="desktop",
            active_environment=settings.active_env,
            database_dialect="sqlite",
            database_status="recovery_required",
            setup_completed=False,
            has_admin=False,
            db_path=str(paths.db_file),
            error_code="SQLITE_VERSION_UNSUPPORTED",
            message=str(exc),
        )

    has_space, free_bytes = check_disk_space_bytes(paths.data, required_bytes=20 * 1024 * 1024)
    if not has_space and not paths.db_file.exists():
        return BootstrapStatus(
            mode="desktop",
            active_environment=settings.active_env,
            database_dialect="sqlite",
            database_status="recovery_required",
            setup_completed=False,
            has_admin=False,
            db_path=str(paths.db_file),
            error_code="INSUFFICIENT_DISK_SPACE",
            message=f"Insufficient disk space ({free_bytes // (1024 * 1024)} MB free; requires >= 20 MB).",
        )

    try:
        probe = paths.data / ".write_probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
    except OSError as exc:
        return BootstrapStatus(
            mode="desktop",
            active_environment=settings.active_env,
            database_dialect="sqlite",
            database_status="recovery_required",
            setup_completed=False,
            has_admin=False,
            db_path=str(paths.db_file),
            error_code="DATA_DIR_NOT_WRITABLE",
            message=f"Application data folder is not writable: {exc}",
        )

    _reconcile_interrupted_restore(paths)
    try_restrict_windows_acl(paths.config)

    sentinel = read_db_state(paths)
    sentinel_initialized = bool(sentinel.get("initialized"))

    # CRITICAL SAFETY RULE: Never silently recreate an empty production DB if an initialized DB disappeared
    if not paths.db_file.exists():
        if sentinel_initialized and settings.active_env == "production":
            return BootstrapStatus(
                mode="desktop",
                active_environment="production",
                database_dialect="sqlite",
                database_status="recovery_required",
                setup_completed=True,
                has_admin=True,
                db_path=str(paths.db_file),
                error_code="MISSING_INITIALIZED_DATABASE",
                message=(
                    f"Existing production database is missing at {paths.db_file}. "
                    "SmartRetail will not overwrite or reset business records. Restore from a verified backup."
                ),
            )

        # True first launch: initialize SQLite schema via Alembic up to HEAD
        _run_alembic_upgrade_sqlite(paths.db_file, "head")
        ok, errs = check_sqlite_integrity(paths.db_file)
        if not ok:
            return BootstrapStatus(
                mode="desktop",
                active_environment=settings.active_env,
                database_dialect="sqlite",
                database_status="recovery_required",
                setup_completed=False,
                has_admin=False,
                db_path=str(paths.db_file),
                error_code="INIT_INTEGRITY_FAILED",
                message="; ".join(errs),
            )

        # In Demo mode, populate isolated fictional retail data automatically on first init
        if settings.active_env == "demo":
            reset_engine()
            engine = get_engine()
            from sqlalchemy.orm import sessionmaker
            from app.services.demo_seeder import seed_isolated_demo_database

            SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
            with SessionLocal() as db:
                seed_isolated_demo_database(db, paths=paths)

    else:
        # Existing DB file: validate integrity FIRST before attempting migrations
        try:
            ok, errs = check_sqlite_integrity(paths.db_file)
        except Exception as exc:
            ok, errs = False, [str(exc)]

        if not ok:
            return BootstrapStatus(
                mode="desktop",
                active_environment=settings.active_env,
                database_dialect="sqlite",
                database_status="recovery_required",
                setup_completed=sentinel_initialized,
                has_admin=sentinel_initialized,
                db_path=str(paths.db_file),
                error_code="CORRUPT_DATABASE",
                message=f"SQLite integrity verification failed: {'; '.join(errs)}",
            )

        current_rev = _read_sqlite_schema_version(paths.db_file)
        if current_rev != EXPECTED_HEAD_REVISION:
            # Take verified pre-migration snapshot first so failed migrations preserve original DB!
            ts = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
            pre_bak = paths.backups / f"pre-migration-{current_rev or 'unknown'}-{ts}.db"
            sha = _create_online_snapshot(paths.db_file, pre_bak)
            meta_file = pre_bak.with_suffix(".db.meta.json")
            meta_file.write_text(
                json.dumps(
                    {
                        "backupId": uuid.uuid4().hex,
                        "filename": pre_bak.name,
                        "filePath": str(pre_bak),
                        "createdAt": datetime.now(timezone.utc).isoformat(),
                        "triggerType": "PRE_MIGRATION",
                        "environment": settings.active_env,
                        "schemaVersion": current_rev,
                        "sha256": sha,
                        "sizeBytes": pre_bak.stat().st_size,
                    },
                    indent=2,
                ),
                encoding="utf-8",
            )
            try:
                _run_alembic_upgrade_sqlite(paths.db_file, "head")
                post_ok, post_errs = check_sqlite_integrity(paths.db_file)
                if not post_ok:
                    raise RuntimeError("; ".join(post_errs))
            except Exception as exc:
                logger.error("Migration failed cleanly; restoring pre-migration snapshot: %s", exc)
                shutil.copy2(pre_bak, paths.db_file)
                for sidecar in (paths.db_file.with_suffix(".db-wal"), paths.db_file.with_suffix(".db-shm")):
                    sidecar.unlink(missing_ok=True)
                return BootstrapStatus(
                    mode="desktop",
                    active_environment=settings.active_env,
                    database_dialect="sqlite",
                    database_status="recovery_required",
                    setup_completed=sentinel_initialized,
                    has_admin=sentinel_initialized,
                    schema_version=current_rev,
                    db_path=str(paths.db_file),
                    error_code="MIGRATION_FAILED_PRESERVED",
                    message=f"Schema migration failed and original database was preserved ({pre_bak.name}): {exc}",
                )

    reset_engine()
    engine = get_engine()
    with engine.connect() as conn:
        schema_ver = conn.execute(text("SELECT version_num FROM alembic_version LIMIT 1")).scalar()

    from app.database import open_tracked_session

    db = open_tracked_session()
    try:
        admin_count = int(
            db.scalar(select(func.count(User.id)).where(User.role == "admin", User.is_active.is_(True)))
            or 0
        )
        store = db.scalar(select(StoreSetting).where(StoreSetting.singleton_key == 1))
        db_setup_done = bool(store and store.setup_completed and admin_count > 0)
        db_instance_id = str(store.db_instance_id) if store else None

        # Reconcile sentinel safely if DB shows setup completed (e.g., crash before writing db-state.json)
        if db_setup_done and not sentinel_initialized:
            write_db_state(
                paths,
                initialized=True,
                schema_version=str(schema_ver),
                db_instance_id=db_instance_id,
                mode=settings.active_env,
            )

        status_label = "ready" if db_setup_done else "needs_setup"
        return BootstrapStatus(
            mode="desktop",
            active_environment=settings.active_env,
            database_dialect="sqlite",
            database_status=status_label,
            setup_completed=db_setup_done,
            has_admin=admin_count > 0,
            schema_version=str(schema_ver) if schema_ver else None,
            db_path=str(paths.db_file),
        )
    finally:
        db.close()


def inspect_runtime_bootstrap_status() -> BootstrapStatus:
    """Compute live database/setup/recovery status cleanly across web and desktop modes."""
    settings = get_settings()
    mode = "desktop" if settings.desktop_mode else "web"

    try:
        db_url = resolve_effective_database_url()
    except Exception as exc:
        return BootstrapStatus(
            mode=mode,
            active_environment=settings.active_env,
            database_dialect="none",
            database_status="unconfigured",
            setup_completed=False,
            has_admin=False,
            error_code="DATABASE_UNCONFIGURED",
            message=str(exc),
        )

    if db_url.startswith("sqlite") and settings.desktop_mode and not settings.database_url.strip():
        return initialize_desktop_sqlite_if_needed()

    dialect = "sqlite" if db_url.startswith("sqlite") else "postgresql"
    try:
        engine = get_engine()
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
            schema_ver = None
            try:
                schema_ver = conn.execute(text("SELECT version_num FROM alembic_version LIMIT 1")).scalar()
            except Exception:
                pass

        from app.database import open_tracked_session

        db = open_tracked_session()
        try:
            admin_count = int(
                db.scalar(
                    select(func.count(User.id)).where(User.role == "admin", User.is_active.is_(True))
                )
                or 0
            )
            store = db.scalar(select(StoreSetting).where(StoreSetting.singleton_key == 1))
            setup_done = bool(store and store.setup_completed) or admin_count > 0
            return BootstrapStatus(
                mode=mode,
                active_environment=settings.active_env,
                database_dialect=dialect,
                database_status="ready" if setup_done else "needs_setup",
                setup_completed=setup_done,
                has_admin=admin_count > 0,
                schema_version=str(schema_ver) if schema_ver else None,
                db_path=str(resolve_sqlite_db_path_from_url(db_url) or ""),
            )
        finally:
            db.close()
    except Exception as exc:
        return BootstrapStatus(
            mode=mode,
            active_environment=settings.active_env,
            database_dialect=dialect,
            database_status="recovery_required" if settings.desktop_mode else "unconfigured",
            setup_completed=False,
            has_admin=False,
            error_code="DATABASE_UNAVAILABLE",
            message=str(exc),
        )

"""Consistent SQLite Online Backup API snapshots, integrity/checksum verification & staged atomic restore."""

from datetime import datetime, timezone
import hashlib
import json
import logging
import os
from pathlib import Path
import shutil
import sqlite3
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import (
    check_sqlite_integrity,
    enter_maintenance_mode,
    exit_maintenance_mode,
    reset_engine,
    resolve_effective_database_url,
    resolve_sqlite_db_path_from_url,
    run_in_write_transaction,
)
from app.models import StoreSetting
from app.schemas.setup_backup import (
    BackupListResponse,
    BackupRecordRead,
    BackupRestoreResponse,
    BackupVerifyResponse,
    RecoverableBackupSummary,
)
from app.services.sqlite_bootstrap import (
    EXPECTED_HEAD_REVISION,
    _run_alembic_upgrade_sqlite,
)
from app.utils.app_paths import (
    AppDataPaths,
    check_disk_space_bytes,
    resolve_app_data_paths,
    try_restrict_windows_acl,
    write_db_state,
)
from app.utils.errors import ApiError

logger = logging.getLogger(__name__)

REQUIRED_TABLES = frozenset(
    {
        "alembic_version",
        "users",
        "categories",
        "products",
        "sales",
        "sale_items",
        "stock_movements",
        "store_settings",
        "document_counters",
        "suppliers",
        "purchases",
        "purchase_items",
        "sales_returns",
        "return_items",
    }
)


def compute_file_sha256(file_path: Path) -> str:
    hasher = hashlib.sha256()
    with file_path.open("rb") as fh:
        while True:
            chunk = fh.read(65536)
            if not chunk:
                break
            hasher.update(chunk)
    return hasher.hexdigest()


def _collect_sqlite_record_counts(conn: sqlite3.Connection) -> dict[str, int]:
    counts: dict[str, int] = {}
    for tbl in (
        "users",
        "categories",
        "products",
        "sales",
        "sale_items",
        "purchases",
        "purchase_items",
        "sales_returns",
        "return_items",
        "stock_movements",
        "document_counters",
        "store_settings",
    ):
        counts[tbl] = int(conn.execute(f'SELECT COUNT(*) FROM "{tbl}"').fetchone()[0])
    return counts


def _resolve_active_paths_and_db(db: Session | None = None) -> tuple[AppDataPaths, Path]:
    settings = get_settings()
    paths = resolve_app_data_paths(
        app_env=settings.app_env,
        desktop_mode=settings.desktop_mode,
        explicit_root=settings.desktop_data_dir,
        active_env=settings.active_env,
    )
    if db is not None:
        bound_url = str(db.get_bind().url)
        db_file = resolve_sqlite_db_path_from_url(bound_url)
        if db_file is None:
            raise ApiError(
                400,
                "Local SQLite online backup/restore is supported only for file-backed SQLite databases.",
                "BACKUP_UNSUPPORTED_ENGINE",
            )
        return paths, db_file

    url = resolve_effective_database_url()
    db_file = resolve_sqlite_db_path_from_url(url)
    if db_file is None:
        raise ApiError(
            400,
            "Local SQLite online backup/restore is supported only for file-backed SQLite databases.",
            "BACKUP_UNSUPPORTED_ENGINE",
        )
    return paths, db_file


def _meta_path_for(backup_db_path: Path) -> Path:
    return Path(f"{backup_db_path}.meta.json")


def create_sqlite_backup_snapshot(
    *,
    source_db: Path,
    backups_dir: Path,
    environment: str,
    trigger_type: str,
    external_dir: str | None = None,
    retention_count: int = 14,
) -> BackupRecordRead:
    """Create a WAL-safe backup using sqlite3.Connection.backup(), verify integrity, & write SHA-256."""
    if not source_db.exists():
        raise ApiError(404, f"Database file not found at {source_db}", "DATABASE_MISSING")

    backups_dir.mkdir(parents=True, exist_ok=True)
    ok_space, free_bytes = check_disk_space_bytes(backups_dir, required_bytes=max(10 * 1024 * 1024, source_db.stat().st_size * 2))
    if not ok_space:
        raise ApiError(
            507,
            f"Insufficient disk space for backup ({free_bytes // (1024 * 1024)} MB available).",
            "INSUFFICIENT_DISK_SPACE",
        )

    now = datetime.now(timezone.utc)
    ts = now.strftime("%Y%m%d-%H%M%S")
    backup_id = uuid.uuid4().hex
    filename = f"smartretail-{environment}-{trigger_type.lower()}-{ts}-{backup_id[:6]}.db"
    dst_db = (backups_dir / filename).resolve()
    tmp_dst = (backups_dir / f".tmp-{filename}").resolve()

    src_conn = sqlite3.connect(str(source_db), timeout=15.0)
    dst_conn = sqlite3.connect(str(tmp_dst), timeout=15.0)
    try:
        src_conn.backup(dst_conn)
        dst_conn.commit()
    finally:
        dst_conn.close()
        src_conn.close()

    ok, errs = check_sqlite_integrity(tmp_dst)
    if not ok:
        tmp_dst.unlink(missing_ok=True)
        raise ApiError(
            500,
            f"Created backup failed SQLite integrity verification: {'; '.join(errs)}",
            "BACKUP_CORRUPT",
        )

    # Extract schema version, db_instance_id, setup_mode, and record counts directly from verified snapshot
    snap_conn = sqlite3.connect(str(tmp_dst), timeout=5.0)
    try:
        schema_row = snap_conn.execute("SELECT version_num FROM alembic_version LIMIT 1").fetchone()
        schema_ver = str(schema_row[0]) if schema_row else None
        store_row = snap_conn.execute(
            "SELECT db_instance_id, setup_mode FROM store_settings WHERE singleton_key = 1"
        ).fetchone()
        db_instance_id = str(store_row[0]) if store_row and store_row[0] else None
        record_counts = _collect_sqlite_record_counts(snap_conn)
    finally:
        snap_conn.close()

    os.replace(tmp_dst, dst_db)
    sha = compute_file_sha256(dst_db)
    size_bytes = dst_db.stat().st_size

    external_copy_path: str | None = None
    if external_dir and external_dir.strip():
        ext_root = Path(external_dir.strip()).expanduser().resolve()
        if not ext_root.exists() or not ext_root.is_dir():
            raise ApiError(
                400,
                f"External backup directory does not exist or is unreachable: {ext_root}",
                "EXTERNAL_BACKUP_UNAVAILABLE",
            )
        ext_ok, ext_free = check_disk_space_bytes(ext_root, required_bytes=size_bytes + 5 * 1024 * 1024)
        if not ext_ok:
            raise ApiError(
                507,
                f"Insufficient space on external backup target ({ext_free // (1024 * 1024)} MB available).",
                "EXTERNAL_DISK_FULL",
            )
        ext_file = ext_root / filename
        shutil.copy2(dst_db, ext_file)
        external_copy_path = str(ext_file)

    meta = {
        "backupId": backup_id,
        "filename": filename,
        "filePath": str(dst_db),
        "externalCopyPath": external_copy_path,
        "createdAt": now.isoformat(),
        "triggerType": trigger_type,
        "environment": environment,
        "schemaVersion": schema_ver,
        "dbInstanceId": db_instance_id,
        "sha256": sha,
        "sizeBytes": size_bytes,
        "recordCounts": record_counts,
    }
    meta_file = _meta_path_for(dst_db)
    meta_file.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    if external_copy_path:
        _meta_path_for(Path(external_copy_path)).write_text(json.dumps(meta, indent=2), encoding="utf-8")
    try_restrict_windows_acl(dst_db)

    if trigger_type in {"AUTO_DAILY", "CATCH_UP"}:
        _prune_automated_backups(backups_dir, retention_count=retention_count)

    return BackupRecordRead(
        backup_id=backup_id,
        filename=filename,
        file_path=str(dst_db),
        external_copy_path=external_copy_path,
        created_at=now.isoformat(),
        trigger_type=trigger_type,
        environment="demo" if environment == "demo" else "production",
        schema_version=schema_ver,
        db_instance_id=db_instance_id,
        sha256=sha,
        size_bytes=size_bytes,
        record_counts=record_counts,
        checksum_valid=True,
    )


def _prune_automated_backups(backups_dir: Path, *, retention_count: int) -> None:
    keep = max(3, int(retention_count))
    auto_records: list[tuple[str, Path, Path]] = []
    for meta_file in backups_dir.glob("*.meta.json"):
        try:
            meta = json.loads(meta_file.read_text(encoding="utf-8"))
            if meta.get("triggerType") in {"AUTO_DAILY", "CATCH_UP"}:
                db_path = Path(str(meta_file)[:-len(".meta.json")])
                auto_records.append((str(meta.get("createdAt", "")), db_path, meta_file))
        except Exception:
            continue
    auto_records.sort(key=lambda item: item[0], reverse=True)
    for _created, db_path, meta_file in auto_records[keep:]:
        db_path.unlink(missing_ok=True)
        meta_file.unlink(missing_ok=True)


def list_local_backups(paths: AppDataPaths) -> list[BackupRecordRead]:
    items: list[BackupRecordRead] = []
    for meta_file in paths.backups.glob("*.meta.json"):
        try:
            meta = json.loads(meta_file.read_text(encoding="utf-8"))
            db_path = Path(str(meta_file)[:-len(".meta.json")])
            if not db_path.exists():
                continue
            expected_sha = str(meta.get("sha256") or "")
            actual_sha = compute_file_sha256(db_path)
            items.append(
                BackupRecordRead(
                    backup_id=str(meta.get("backupId") or db_path.stem),
                    filename=db_path.name,
                    file_path=str(db_path),
                    external_copy_path=meta.get("externalCopyPath"),
                    created_at=str(meta.get("createdAt") or ""),
                    trigger_type=str(meta.get("triggerType") or "MANUAL"),
                    environment="demo" if meta.get("environment") == "demo" else "production",
                    schema_version=meta.get("schemaVersion"),
                    db_instance_id=meta.get("dbInstanceId"),
                    sha256=actual_sha,
                    size_bytes=db_path.stat().st_size,
                    record_counts=dict(meta.get("recordCounts") or {}),
                    checksum_valid=(not expected_sha or expected_sha == actual_sha),
                )
            )
        except Exception:
            continue
    items.sort(key=lambda r: r.created_at, reverse=True)
    return items


def list_recoverable_summaries(paths: AppDataPaths) -> list[RecoverableBackupSummary]:
    return [
        RecoverableBackupSummary(
            backup_id=item.backup_id,
            filename=item.filename,
            file_path=item.file_path,
            created_at=item.created_at,
            trigger_type=item.trigger_type,
            environment=item.environment,
            schema_version=item.schema_version,
            sha256=item.sha256,
            size_bytes=item.size_bytes,
            checksum_valid=item.checksum_valid,
        )
        for item in list_local_backups(paths)
        if item.checksum_valid
    ]


def verify_backup_candidate(
    *,
    backup_file: Path,
    staging_dir: Path,
    expected_environment: str,
    expected_db_instance_id: str | None = None,
) -> BackupVerifyResponse:
    """Copy backup into staging, validate header, checksum, SQLite integrity, schema, and environment."""
    errors: list[str] = []
    if not backup_file.exists() or not backup_file.is_file():
        return BackupVerifyResponse(
            valid=False,
            sha256="",
            errors=[f"Backup file not found: {backup_file}"],
        )

    sha = compute_file_sha256(backup_file)
    meta_file = _meta_path_for(backup_file)
    if meta_file.exists():
        try:
            meta = json.loads(meta_file.read_text(encoding="utf-8"))
            if meta.get("sha256") and meta["sha256"] != sha:
                errors.append("SHA-256 checksum mismatch against backup metadata; file may be corrupted or modified.")
            if meta.get("environment") and meta["environment"] != expected_environment:
                errors.append(
                    f"Environment mismatch: backup is '{meta['environment']}' but active workspace is '{expected_environment}'."
                )
        except Exception as exc:
            errors.append(f"Corrupt backup metadata file: {exc}")

    # Quick SQLite magic header check before staging
    with backup_file.open("rb") as fh:
        header = fh.read(16)
    if header != b"SQLite format 3\x00":
        return BackupVerifyResponse(
            valid=False,
            sha256=sha,
            errors=errors + ["Invalid file format: not a valid SQLite 3 database."],
        )

    staging_dir.mkdir(parents=True, exist_ok=True)
    staged = staging_dir / f"verify-{uuid.uuid4().hex}.db"
    try:
        shutil.copy2(backup_file, staged)
        ok_int, int_errs = check_sqlite_integrity(staged)
        if not ok_int:
            return BackupVerifyResponse(valid=False, sha256=sha, errors=errors + int_errs)

        conn = sqlite3.connect(str(staged), timeout=5.0)
        try:
            tables = {
                str(r[0])
                for r in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }
            missing = sorted(REQUIRED_TABLES - tables)
            if missing:
                errors.append(f"Incompatible database schema; missing tables: {', '.join(missing)}.")
                return BackupVerifyResponse(valid=False, sha256=sha, errors=errors)

            rev_row = conn.execute("SELECT version_num FROM alembic_version LIMIT 1").fetchone()
            schema_ver = str(rev_row[0]) if rev_row else None
            store_row = conn.execute(
                "SELECT setup_mode, db_instance_id, setup_completed FROM store_settings WHERE singleton_key = 1"
            ).fetchone()
            if not store_row:
                errors.append("Backup is missing store_settings record.")
                return BackupVerifyResponse(valid=False, sha256=sha, schema_version=schema_ver, errors=errors)

            setup_mode = str(store_row[0] or "PRODUCTION")
            backup_env = "demo" if setup_mode == "DEMO" else "production"
            backup_inst_id = str(store_row[1]) if store_row[1] else None

            if backup_env != expected_environment:
                errors.append(
                    f"Cross-environment restore blocked: backup belongs to {backup_env} mode."
                )

            counts = _collect_sqlite_record_counts(conn)
        finally:
            conn.close()

        same_instance = bool(
            expected_db_instance_id
            and backup_inst_id
            and expected_db_instance_id.replace("-", "").lower()
            == backup_inst_id.replace("-", "").lower()
        )
        return BackupVerifyResponse(
            valid=len(errors) == 0,
            environment=backup_env,
            schema_version=schema_ver,
            db_instance_id=backup_inst_id,
            same_database_instance=same_instance,
            sha256=sha,
            record_counts=counts,
            errors=errors,
        )
    finally:
        staged.unlink(missing_ok=True)


def execute_staged_atomic_restore(
    *,
    target_db: Path,
    backup_file: Path,
    paths: AppDataPaths,
    expected_environment: str,
    allow_different_instance: bool = False,
    expected_db_instance_id: str | None = None,
    invalidate_sessions: bool = True,
) -> BackupRestoreResponse:
    """Restore a validated backup atomically with maintenance lock, pre-restore snapshot & crash recovery."""
    verified = verify_backup_candidate(
        backup_file=backup_file,
        staging_dir=paths.staging,
        expected_environment=expected_environment,
        expected_db_instance_id=expected_db_instance_id,
    )
    if not verified.valid:
        raise ApiError(400, "; ".join(verified.errors), "BACKUP_VALIDATION_FAILED")

    if (
        expected_db_instance_id
        and not verified.same_database_instance
        and not allow_different_instance
    ):
        raise ApiError(
            409,
            "Backup originates from a different database instance/store ledger. Confirm cross-instance restore explicitly.",
            "DIFFERENT_DATABASE_INSTANCE",
        )

    # 1. Enter maintenance state & close active engine connections cleanly
    drained = enter_maintenance_mode(drain_timeout_seconds=5.0)
    if not drained:
        exit_maintenance_mode()
        raise ApiError(503, "Database operations are still draining; try restore again.", "DRAIN_TIMEOUT")

    safety_path = ""
    restore_marker = paths.config / "restore-pending.json"
    staged_new = target_db.with_suffix(".db.restoring")
    bak_existing = target_db.with_suffix(".db.bak")

    try:
        reset_engine()

        # 2. Take pre-restore safety backup of current DB if present and readable
        if target_db.exists():
            try:
                ok_cur, _ = check_sqlite_integrity(target_db)
                if ok_cur:
                    safety_rec = create_sqlite_backup_snapshot(
                        source_db=target_db,
                        backups_dir=paths.backups,
                        environment=expected_environment,
                        trigger_type="PRE_RESTORE",
                    )
                    safety_path = safety_rec.file_path
                else:
                    # Preserve corrupted file untouched as safety artifact
                    corrupt_copy = paths.backups / f"corrupt-pre-restore-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}.db"
                    shutil.copy2(target_db, corrupt_copy)
                    safety_path = str(corrupt_copy)
            except Exception as exc:
                raise ApiError(
                    500,
                    f"Failed to create mandatory pre-restore safety backup: {exc}",
                    "PRE_RESTORE_BACKUP_FAILED",
                ) from exc

        # 3. Copy validated backup into clean standalone staged file via Online Backup API (no WAL/SHM needed)
        if staged_new.exists():
            staged_new.unlink()
        src_conn = sqlite3.connect(str(backup_file), timeout=10.0)
        dst_conn = sqlite3.connect(str(staged_new), timeout=10.0)
        try:
            src_conn.backup(dst_conn)
            dst_conn.commit()
        finally:
            dst_conn.close()
            src_conn.close()

        # Upgrade schema cleanly on staged file if restoring an older compatible version
        _run_alembic_upgrade_sqlite(staged_new, "head")

        # Invalidate all restored JWT sessions immediately on restored DB
        if invalidate_sessions:
            inv_conn = sqlite3.connect(str(staged_new), timeout=5.0)
            try:
                inv_conn.execute("UPDATE users SET token_version = token_version + 1")
                inv_conn.commit()
            finally:
                inv_conn.close()

        ok_staged, errs_staged = check_sqlite_integrity(staged_new)
        if not ok_staged:
            raise ApiError(500, f"Staged restore validation failed: {'; '.join(errs_staged)}", "RESTORE_CORRUPT")

        # 4. Write crash-recovery marker BEFORE replacing active DB
        restore_marker.write_text(
            json.dumps(
                {
                    "startedAt": datetime.now(timezone.utc).isoformat(),
                    "targetDb": str(target_db),
                    "safetyBackupPath": safety_path,
                },
                indent=2,
            ),
            encoding="utf-8",
        )

        # Remove target's WAL/SHM sidecars ONLY while engine is disposed & maintenance lock active
        if target_db.exists():
            if bak_existing.exists():
                bak_existing.unlink()
            os.replace(target_db, bak_existing)
        for sidecar in (Path(f"{target_db}-wal"), Path(f"{target_db}-shm")):
            sidecar.unlink(missing_ok=True)

        os.replace(staged_new, target_db)
        restore_marker.unlink(missing_ok=True)
        bak_existing.unlink(missing_ok=True)

        # Reconcile db-state.json sentinel & extract final record counts
        final_conn = sqlite3.connect(str(target_db), timeout=5.0)
        try:
            rev = final_conn.execute("SELECT version_num FROM alembic_version LIMIT 1").fetchone()
            st = final_conn.execute(
                "SELECT db_instance_id, setup_completed FROM store_settings WHERE singleton_key = 1"
            ).fetchone()
            counts = _collect_sqlite_record_counts(final_conn)
        finally:
            final_conn.close()

        write_db_state(
            paths,
            initialized=bool(st and st[1]),
            schema_version=str(rev[0]) if rev else EXPECTED_HEAD_REVISION,
            db_instance_id=str(st[0]) if st and st[0] else None,
            mode=expected_environment,
        )

        return BackupRestoreResponse(
            restored=True,
            safety_backup_path=safety_path,
            restored_from=str(backup_file),
            schema_version=str(rev[0]) if rev else None,
            record_counts=counts,
            message="Database restored and verified successfully. Sign in with an account from the restored ledger.",
            requires_relogin=True,
        )
    except Exception:
        staged_new.unlink(missing_ok=True)
        # If target_db was moved to .bak right before failure, restore .bak immediately
        if bak_existing.exists() and not target_db.exists():
            os.replace(bak_existing, target_db)
        restore_marker.unlink(missing_ok=True)
        raise
    finally:
        reset_engine()
        exit_maintenance_mode()


def create_backup_and_update_store(
    db: Session,
    *,
    trigger_type: str = "MANUAL",
    external_dir: str | None = None,
) -> BackupRecordRead:
    settings = get_settings()
    paths, db_file = _resolve_active_paths_and_db(db)
    store = db.scalar(select(StoreSetting).where(StoreSetting.singleton_key == 1))
    effective_ext = external_dir if external_dir is not None else (store.custom_backup_dir if store else None)
    retention = store.backup_retention_count if store else 14

    record = create_sqlite_backup_snapshot(
        source_db=db_file,
        backups_dir=paths.backups,
        environment=settings.active_env,
        trigger_type=trigger_type,
        external_dir=effective_ext,
        retention_count=retention,
    )

    def _update_timestamp(tx_db: Session) -> None:
        st = tx_db.scalar(select(StoreSetting).where(StoreSetting.singleton_key == 1))
        if st is not None:
            st.last_backup_at = datetime.now(timezone.utc)
            tx_db.flush()

    run_in_write_transaction(db, _update_timestamp)
    return record


def get_backup_overview(db: Session) -> BackupListResponse:
    paths, _db_file = _resolve_active_paths_and_db(db)
    store = db.scalar(select(StoreSetting).where(StoreSetting.singleton_key == 1))
    items = list_local_backups(paths)
    return BackupListResponse(
        items=items,
        last_backup_at=store.last_backup_at if store else None,
        auto_backup_enabled=bool(store.auto_backup_enabled) if store else True,
        backup_retention_count=store.backup_retention_count if store else 14,
        custom_backup_dir=store.custom_backup_dir if store else None,
    )


def maybe_run_catchup_backup(db: Session, paths: AppDataPaths, db_file: Path) -> BackupRecordRead | None:
    """Perform safe catch-up backup on launch if scheduled daily backup was missed."""
    store = db.scalar(select(StoreSetting).where(StoreSetting.singleton_key == 1))
    if store is None or not store.setup_completed or not store.auto_backup_enabled:
        return None
    now = datetime.now(timezone.utc)
    if store.last_backup_at is not None and store.last_backup_at.date() >= now.date():
        return None
    settings = get_settings()
    try:
        return create_backup_and_update_store(db, trigger_type="CATCH_UP")
    except Exception as exc:
        logger.warning("Automatic catch-up backup skipped (%s mode): %s", settings.active_env, exc)
        return None

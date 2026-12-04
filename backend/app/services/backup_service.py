"""Consistent SQLite Online Backup API snapshots and detached backup verification."""

from contextlib import contextmanager

from datetime import datetime, timezone
import hashlib
import json
import logging
import os
from pathlib import Path
import shutil
import sqlite3
import tempfile
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import (
    check_sqlite_integrity,
    resolve_effective_database_url,
    resolve_sqlite_db_path_from_url,
    run_in_write_transaction,
)
from app.models import StoreSetting
from app.schemas.setup_backup import (
    BackupListResponse,
    BackupRecordRead,
    BackupVerifyResponse,
    RecoverableBackupSummary,
)
from app.services.sqlite_ledger import (
    IncompatibleLedger,
    collect_record_counts,
    inspect_ledger,
    sqlite_sidecars,
)
from app.utils.app_paths import (
    AppDataPaths,
    check_disk_space_bytes,
    resolve_app_data_paths,
    try_restrict_windows_acl,
)
from app.utils.errors import ApiError

logger = logging.getLogger(__name__)

def compute_file_sha256(file_path: Path) -> str:
    hasher = hashlib.sha256()
    with file_path.open("rb") as fh:
        while True:
            chunk = fh.read(65536)
            if not chunk:
                break
            hasher.update(chunk)
    return hasher.hexdigest()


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
        record_counts = collect_record_counts(snap_conn)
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


@contextmanager
def stage_backup(backup_file: Path, staging_dir: Path, expected_environment: str):
    """Copy once and validate the same detached bytes that a restore may install."""
    if not backup_file.is_file():
        raise ApiError(400, "Backup file was not found.", "BACKUP_VALIDATION_FAILED")
    if sqlite_sidecars(backup_file):
        raise ApiError(400, "Select a standalone SmartRetail snapshot.", "BACKUP_VALIDATION_FAILED")
    if not check_disk_space_bytes(staging_dir, required_bytes=backup_file.stat().st_size * 2)[0]:
        raise ApiError(507, "Insufficient space to stage this backup.", "INSUFFICIENT_DISK_SPACE")
    with tempfile.TemporaryDirectory(dir=staging_dir, prefix="verify-") as staging:
        staged = Path(staging) / "candidate.db"
        try:
            with backup_file.open("rb") as source, staged.open("xb") as destination:
                shutil.copyfileobj(source, destination)
                destination.flush()
                os.fsync(destination.fileno())
            if sqlite_sidecars(backup_file):
                raise IncompatibleLedger("Backup source is in use. Select a standalone snapshot.")
            digest = compute_file_sha256(staged)
            metadata = {}
            sidecar = _meta_path_for(backup_file)
            if sidecar.exists():
                with sidecar.open("rb") as contents:
                    metadata = json.loads(contents.read(256 * 1024 + 1))
                if not isinstance(metadata, dict) or metadata.get("sha256") != digest:
                    raise IncompatibleLedger("SHA-256 checksum mismatch against backup metadata.")
                if metadata.get("environment") != expected_environment:
                    raise IncompatibleLedger("Environment mismatch between workspace and backup metadata.")
            ledger = inspect_ledger(staged, immutable=True)
            if metadata.get("schemaVersion") and metadata["schemaVersion"] != ledger.schema_version:
                raise IncompatibleLedger("Backup schema version differs from its metadata.")
            if ledger.environment != expected_environment:
                raise IncompatibleLedger(f"Backup belongs to the {ledger.environment} environment.")
            if not ledger.initialized or not ledger.has_admin:
                raise IncompatibleLedger("Backup must contain an initialized store with an active administrator.")
            if metadata.get("dbInstanceId"):
                if uuid.UUID(str(metadata["dbInstanceId"])) != uuid.UUID(ledger.instance_id):
                    raise IncompatibleLedger("Backup database identity differs from its metadata.")
        except (OSError, sqlite3.DatabaseError, ValueError) as exc:
            detail = str(exc) if isinstance(exc, IncompatibleLedger) else "Backup could not be read as a valid SmartRetail ledger."
            raise ApiError(400, detail, "BACKUP_VALIDATION_FAILED") from exc
        yield staged, digest, ledger


def verify_backup_candidate(
    *,
    backup_file: Path,
    staging_dir: Path,
    expected_environment: str,
    expected_db_instance_id: str | None = None,
) -> BackupVerifyResponse:
    try:
        with stage_backup(backup_file, staging_dir, expected_environment) as (_, digest, ledger):
            return BackupVerifyResponse(
                valid=True, sha256=digest, environment=ledger.environment,
                schema_version=ledger.schema_version, db_instance_id=ledger.instance_id,
                same_database_instance=bool(
                    expected_db_instance_id
                    and expected_db_instance_id.replace("-", "").lower() == ledger.instance_id.replace("-", "")
                ),
                record_counts=ledger.counts,
            )
    except ApiError as exc:
        return BackupVerifyResponse(valid=False, sha256="", errors=[exc.detail])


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

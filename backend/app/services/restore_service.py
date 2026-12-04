"""Managed-ledger restore with a durable prepared record and deterministic restart recovery."""

from contextlib import nullcontext
import os
from pathlib import Path
import secrets
import shutil
import sqlite3
import time
from typing import Annotated
import uuid

from pydantic import BaseModel, Field, ValidationError

from app.database import DrainTimeoutError, exclusive_database_maintenance, reset_engine
from app.schemas.setup_backup import BackupRestoreResponse
from app.services.backup_service import compute_file_sha256, create_sqlite_backup_snapshot, stage_backup
from app.services.sqlite_ledger import (
    BUSINESS_TABLES,
    EXPECTED_HEAD_REVISION,
    IncompatibleLedger,
    LedgerInfo,
    inspect_ledger,
    open_sqlite_file,
    sqlite_sidecars,
)
from app.utils.app_paths import AppDataPaths, read_db_state, write_db_state
from app.utils.errors import ApiError
from app.utils.ledger_files import LedgerOwnership, own_ledger, replace_durably, require_managed_paths, write_durable_json
from app.utils.security import TokenClaims, read_ledger_epoch

Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class RestoreProgress(BaseModel):
    environment: str
    original_sha256: Digest | None
    original_valid: bool
    replacement_sha256: Digest
    replacement_id: uuid.UUID
    epoch: Digest
    safety_filename: str | None = None
    safety_sha256: Digest | None = None


def _marker(paths: AppDataPaths) -> Path:
    return paths.config / "restore-pending.json"


def _replacement(paths: AppDataPaths) -> Path:
    return paths.data / ".restore-candidate.db"


def _require_no_sidecars(database: Path) -> None:
    if sqlite_sidecars(database):
        raise ApiError(409, "SQLite sidecars remain. Close all connections and preserve these files.", "LEDGER_IN_USE")


def _copy_durably(source: Path, destination: Path) -> None:
    with source.open("rb") as incoming, destination.open("xb") as outgoing:
        shutil.copyfileobj(incoming, outgoing)
        outgoing.flush()
        os.fsync(outgoing.fileno())


def _retire_marker(paths: AppDataPaths) -> None:
    completed = paths.config / "restore-complete.json"
    replace_durably(_marker(paths), completed)
    completed.unlink(missing_ok=True)


def _finish_restore(paths: AppDataPaths, progress: RestoreProgress, *, installed: bool) -> LedgerInfo:
    _require_no_sidecars(paths.db_file)
    ledger = inspect_ledger(paths.db_file, immutable=True)
    if ledger.environment != progress.environment:
        raise IncompatibleLedger("Restore target environment changed.")
    if installed:
        if compute_file_sha256(paths.db_file) != progress.replacement_sha256:
            raise IncompatibleLedger("Installed ledger checksum changed.")
        if ledger.instance_id != str(progress.replacement_id) or not ledger.initialized or not ledger.has_admin:
            raise IncompatibleLedger("Installed ledger identity or setup state changed.")
        if read_ledger_epoch(paths) != progress.epoch:
            write_durable_json(paths.config / "session-epoch.json", progress.epoch)
    write_db_state(
        paths, initialized=ledger.initialized, schema_version=ledger.schema_version,
        db_instance_id=ledger.instance_id, mode=progress.environment,
    )
    _retire_marker(paths)
    _replacement(paths).unlink(missing_ok=True)
    return ledger


def reconcile_interrupted_restore(paths: AppDataPaths, environment: str) -> None:
    """Keep the verified original if the swap did not happen, or finalize the verified replacement."""
    if not _marker(paths).exists():
        return
    try:
        require_managed_paths(paths, environment)
        progress = RestoreProgress.model_validate_json(_marker(paths).read_bytes())
        if progress.environment != environment:
            raise IncompatibleLedger("Interrupted restore belongs to a different environment.")
        _require_no_sidecars(paths.db_file)
        candidate = _replacement(paths)
        if candidate.resolve() != candidate:
            raise IncompatibleLedger("Managed restore candidate path is invalid.")
        live_digest = compute_file_sha256(paths.db_file) if paths.db_file.exists() else None
        if live_digest == progress.replacement_sha256:
            _finish_restore(paths, progress, installed=True)
            return
        if live_digest is not None and live_digest == progress.safety_sha256:
            _finish_restore(paths, progress, installed=False)
            return
        if live_digest is not None and live_digest != progress.original_sha256:
            raise IncompatibleLedger("The active ledger changed after restore preparation.")
        if live_digest is not None and progress.original_valid:
            _finish_restore(paths, progress, installed=False)
            return
        _require_no_sidecars(candidate)
        if candidate.exists() and compute_file_sha256(candidate) == progress.replacement_sha256:
            ledger = inspect_ledger(candidate, immutable=True)
            if ledger.environment != environment or ledger.instance_id != str(progress.replacement_id):
                raise IncompatibleLedger("Staged restore identity changed.")
            write_durable_json(paths.config / "session-epoch.json", progress.epoch)
            replace_durably(candidate, paths.db_file)
            _finish_restore(paths, progress, installed=True)
            return
        if live_digest is None and progress.safety_filename and progress.safety_sha256:
            safety = paths.backups / progress.safety_filename
            if safety.parent != paths.backups or safety.resolve() != safety:
                raise IncompatibleLedger("Restore safety snapshot path is invalid.")
            _require_no_sidecars(safety)
            safety_ledger = inspect_ledger(safety, immutable=True)
            if compute_file_sha256(safety) != progress.safety_sha256 or safety_ledger.environment != environment:
                raise IncompatibleLedger("Restore safety snapshot changed.")
            candidate.unlink(missing_ok=True)
            _copy_durably(safety, candidate)
            replace_durably(candidate, paths.db_file)
            _finish_restore(paths, progress, installed=False)
            return
        raise IncompatibleLedger("Neither an original ledger nor a validated restore candidate is available.")
    except (ApiError, ValidationError, ValueError, sqlite3.DatabaseError, OSError) as exc:
        raise ApiError(
            503, "Interrupted restore needs recovery. SmartRetail preserved the ledger and restore files.",
            "RESTORE_RECOVERY_REQUIRED",
        ) from exc


def _current_ledger(paths: AppDataPaths) -> LedgerInfo | None:
    if not paths.db_file.exists():
        return None
    try:
        return inspect_ledger(paths.db_file, immutable=False)
    except sqlite3.OperationalError as exc:
        raise ApiError(409, "The current ledger could not be opened exclusively.", "LEDGER_IN_USE") from exc
    except (IncompatibleLedger, sqlite3.DatabaseError):
        return None


def require_current_restore_admin(paths: AppDataPaths, actor: TokenClaims, environment: str) -> None:
    if actor.env != environment or actor.ledger_epoch != read_ledger_epoch(paths):
        raise ApiError(401, "The restore session is no longer valid.", "SESSION_REVOKED")
    if actor.expires_at <= time.time():
        raise ApiError(401, "Session expired. Please sign in again.", "TOKEN_EXPIRED")
    with open_sqlite_file(paths.db_file) as connection:
        user = connection.execute(
            "SELECT role, is_active, token_version FROM users WHERE id = ?", (actor.user_id.hex,)
        ).fetchone()
    if not user or not user[1] or user[2] != actor.token_version:
        raise ApiError(401, "The restore session is no longer valid.", "SESSION_REVOKED")
    if actor.role != "admin" or user[0] != "admin":
        raise ApiError(403, "Administrator permission is required to restore.", "FORBIDDEN")


def _authorize_target(
    paths: AppDataPaths,
    environment: str,
    current: LedgerInfo | None,
    candidate: LedgerInfo,
    *,
    actor: TokenClaims | None,
    recovery: bool,
    confirm_migration: bool,
) -> None:
    sentinel = read_db_state(paths)
    prior_setup = bool(sentinel.get("initialized") or sentinel.get("corruptStateFile"))
    recorded_instance = sentinel.get("dbInstanceId") if prior_setup else None
    if recorded_instance:
        try:
            recorded_instance = str(uuid.UUID(str(recorded_instance)))
        except ValueError as exc:
            raise ApiError(409, "The prior ledger identity is invalid.", "LEDGER_IDENTITY_CONFLICT") from exc
    has_business_rows = current and any(current.counts.get(table, 0) for table in BUSINESS_TABLES)
    initialized = bool(prior_setup or has_business_rows or (current and current.initialized))
    if current and current.environment != environment:
        raise ApiError(409, "The target ledger belongs to another environment.", "LEDGER_IDENTITY_CONFLICT")
    if current and initialized and recorded_instance and current.instance_id != recorded_instance:
        raise ApiError(409, "The live ledger and initialization record disagree.", "LEDGER_IDENTITY_CONFLICT")

    if actor is not None and current and (current.initialized or has_business_rows):
        require_current_restore_admin(paths, actor, environment)
    elif not recovery or (current and current.initialized and current.has_admin):
        raise ApiError(401, "Sign in as an administrator to restore this ledger.", "UNAUTHORIZED")

    if initialized or (paths.db_file.exists() and current is None):
        expected = current.instance_id if current and (current.initialized or has_business_rows) else recorded_instance
        if expected != candidate.instance_id:
            raise ApiError(409, "Backup belongs to a different or unverified store ledger.", "DIFFERENT_DATABASE_INSTANCE")
    elif not recovery or not confirm_migration:
        raise ApiError(409, "Confirm importing this backup into the new workspace.", "MIGRATION_CONFIRMATION_REQUIRED")


def _checkpoint_ledger(database: Path) -> None:
    try:
        with open_sqlite_file(database, mode="rw") as connection:
            if connection.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()[0] != 0:
                raise sqlite3.OperationalError("Unable to checkpoint active WAL.")
            if connection.execute("PRAGMA journal_mode = DELETE").fetchone()[0].lower() != "delete":
                raise sqlite3.OperationalError("Unable to exit WAL mode.")
            connection.execute("BEGIN EXCLUSIVE")
            connection.rollback()
    except sqlite3.Error as exc:
        raise ApiError(409, "Close all SQLite connections before restoring.", "LEDGER_IN_USE") from exc
    _require_no_sidecars(database)


def _upgrade_detached_candidate(candidate: Path, original: LedgerInfo) -> str:
    from app.services.sqlite_bootstrap import _run_alembic_upgrade_sqlite

    try:
        _run_alembic_upgrade_sqlite(candidate, EXPECTED_HEAD_REVISION)
        _checkpoint_ledger(candidate)
        migrated = inspect_ledger(candidate, immutable=True)
        if (
            migrated.schema_version != EXPECTED_HEAD_REVISION
            or migrated.instance_id != original.instance_id
            or migrated.environment != original.environment
            or migrated.initialized != original.initialized
            or migrated.has_admin != original.has_admin
            or any(migrated.counts.get(table) != count for table, count in original.counts.items())
        ):
            raise IncompatibleLedger("Staged migration changed the identity or record counts of the backup.")
        return compute_file_sha256(candidate)
    except Exception as exc:
        raise ApiError(400, "The backup could not be migrated safely.", "BACKUP_MIGRATION_FAILED") from exc


def _save_original(paths: AppDataPaths, current: LedgerInfo | None, environment: str) -> tuple[Path | None, str | None]:
    if not paths.db_file.exists():
        _require_no_sidecars(paths.db_file)
        return None, None
    if current is None:
        _require_no_sidecars(paths.db_file)
        original = paths.backups / f"damaged-pre-restore-{uuid.uuid4().hex}.db"
        _copy_durably(paths.db_file, original)
        return original, None
    _checkpoint_ledger(paths.db_file)
    safety = create_sqlite_backup_snapshot(
        source_db=paths.db_file, backups_dir=paths.backups, environment=environment, trigger_type="PRE_RESTORE",
    )
    saved = Path(safety.file_path)
    if inspect_ledger(saved, immutable=True) != current or compute_file_sha256(saved) != safety.sha256:
        raise ApiError(500, "The pre-restore safety snapshot could not be verified.", "PRE_RESTORE_BACKUP_FAILED")
    return saved, safety.sha256


def execute_staged_atomic_restore(
    *,
    paths: AppDataPaths,
    backup_file: Path,
    environment: str,
    actor: TokenClaims | None = None,
    recovery: bool = False,
    confirm_migration: bool = False,
    expected_sha256: str | None = None,
    ownership: LedgerOwnership | None = None,
    drain_timeout_seconds: float = 5.0,
) -> BackupRestoreResponse:
    require_managed_paths(paths, environment)
    backup_file = backup_file.resolve()
    candidate = _replacement(paths)
    if backup_file in {paths.db_file, candidate} or candidate.resolve() != candidate:
        raise ApiError(400, "Select a standalone backup file.", "INVALID_LEDGER_PATH")
    ledger_lease = nullcontext(ownership) if ownership else own_ledger(paths, environment)
    try:
        with ledger_lease as owner, exclusive_database_maintenance(drain_timeout_seconds=drain_timeout_seconds):
            assert owner is not None
            owner.verify(paths.db_file)
            reset_engine()
            reconcile_interrupted_restore(paths, environment)
            with stage_backup(backup_file, paths.staging, environment) as (staged, digest, restored):
                if expected_sha256 and not secrets.compare_digest(expected_sha256, digest):
                    raise ApiError(409, "Backup changed after verification. Select it again.", "BACKUP_CHANGED")
                current = _current_ledger(paths)
                _authorize_target(
                    paths, environment, current, restored,
                    actor=actor, recovery=recovery, confirm_migration=confirm_migration,
                )
                replacement_digest = digest
                if restored.schema_version != EXPECTED_HEAD_REVISION:
                    replacement_digest = _upgrade_detached_candidate(staged, restored)
                _require_no_sidecars(candidate)
                candidate.unlink(missing_ok=True)
                _copy_durably(staged, candidate)
                safety, safety_digest = _save_original(paths, current, environment)
                # A login that expired while snapshotting cannot authorize the final swap.
                if actor is not None:
                    require_current_restore_admin(paths, actor, environment)
                _require_no_sidecars(paths.db_file)
                progress = RestoreProgress(
                    environment=environment, replacement_sha256=replacement_digest,
                    original_sha256=compute_file_sha256(paths.db_file) if paths.db_file.exists() else None,
                    original_valid=current is not None, replacement_id=uuid.UUID(restored.instance_id),
                    epoch=secrets.token_hex(32), safety_filename=safety.name if safety_digest and safety else None,
                    safety_sha256=safety_digest,
                )
                write_durable_json(_marker(paths), progress.model_dump(mode="json"))
                try:
                    write_durable_json(paths.config / "session-epoch.json", progress.epoch)
                    replace_durably(candidate, paths.db_file)
                    confirmed = _finish_restore(paths, progress, installed=True)
                except (ValueError, sqlite3.DatabaseError, OSError, ApiError):
                    reconcile_interrupted_restore(paths, environment)
                    raise
            return BackupRestoreResponse(
                restored=True, safety_backup_path=str(safety or ""), restored_from=str(backup_file),
                schema_version=confirmed.schema_version, record_counts=confirmed.counts,
                message="Database restored and verified. Sign in with an account from the restored ledger.",
                requires_relogin=True,
            )
    except DrainTimeoutError as exc:
        raise ApiError(503, str(exc), "DRAIN_TIMEOUT") from exc
    except (sqlite3.DatabaseError, OSError, IncompatibleLedger) as exc:
        raise ApiError(503, "The restore could not be completed safely.", "RESTORE_FAILED") from exc

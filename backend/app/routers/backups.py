from pathlib import Path
import re
from typing import Literal

from fastapi import APIRouter, Depends, Request, Response
from pydantic import Field, SecretStr
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db, request_db_session, resolve_desktop_app_paths
from app.dependencies.auth import get_current_claims, require_admin, revalidate_actor
from app.models import StoreSetting, User
from app.schemas.setup_backup import (
    BackupCreateRequest,
    BackupListResponse,
    BackupRecordRead,
    BackupRestoreRequest,
    BackupRestoreResponse,
    BackupVerifyRequest,
    BackupVerifyResponse,
)
from app.schemas.common import CamelModel
from app.services import backup_service
from app.services.restore_authorization import issue_native_restore_permit, verify_recovery_credentials
from app.services.restore_service import Digest, execute_staged_atomic_restore
from app.utils.app_paths import resolve_app_data_paths
from app.utils.errors import ApiError
from app.utils.ledger_files import require_managed_paths
from app.utils.security import TokenClaims

router = APIRouter(prefix="/api/backups", tags=["Backups"])
internal_router = APIRouter(prefix="/_internal", include_in_schema=False)

SAFE_BACKUP_NAME_RE = re.compile(r"^[A-Za-z0-9._-]+\.db$")


def _resolve_safe_managed_backup(backups_dir: Path, raw_name: str) -> Path:
    """Strictly scope API backup inspection/restore to managed AppData backup filenames (no traversal)."""
    candidate_name = Path(raw_name.strip()).name
    if candidate_name != raw_name.strip() or not SAFE_BACKUP_NAME_RE.match(candidate_name):
        raise ApiError(
            400,
            "Specify a managed backup filename within the backups folder (arbitrary paths are disallowed over HTTP).",
            "INVALID_BACKUP_FILENAME",
        )
    resolved = (backups_dir / candidate_name).resolve()
    if resolved.parent != backups_dir.resolve():
        raise ApiError(403, "Path outside managed backup directory is forbidden.", "FORBIDDEN_PATH")
    return resolved


@router.get("", response_model=BackupListResponse)
def list_backups(
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> BackupListResponse:
    return backup_service.get_backup_overview(db)


@router.post("", response_model=BackupRecordRead, status_code=201)
def create_backup(
    payload: BackupCreateRequest,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> BackupRecordRead:
    # Enforce external_dir from verified StoreSetting unless local desktop admin configured it
    return backup_service.create_backup_and_update_store(
        db,
        trigger_type=payload.trigger_type,
        external_dir=payload.external_dir,
    )


@router.post("/verify", response_model=BackupVerifyResponse)
def verify_backup(
    payload: BackupVerifyRequest,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> BackupVerifyResponse:
    settings = get_settings()
    paths = resolve_app_data_paths(
        app_env=settings.app_env,
        desktop_mode=settings.desktop_mode,
        explicit_root=settings.desktop_data_dir,
        active_env=settings.active_env,
    )
    target_file = _resolve_safe_managed_backup(paths.backups, payload.file_path)
    store = db.scalar(select(StoreSetting).where(StoreSetting.singleton_key == 1))
    return backup_service.verify_backup_candidate(
        backup_file=target_file,
        staging_dir=paths.staging,
        expected_environment=settings.active_env,
        expected_db_instance_id=str(store.db_instance_id) if store else None,
    )


class RecoveryCredentials(CamelModel):
    email: str = Field(min_length=1, max_length=254)
    password: SecretStr = Field(min_length=1, max_length=200)


class NativeRestoreAuthorization(CamelModel):
    backup_path: str = Field(min_length=1, max_length=4096)
    backup_sha256: Digest | None = None
    confirmation_text: Literal["RESTORE"]
    confirm_migration: bool = False
    recovery_credentials: RecoveryCredentials | None = None


@internal_router.post("/authorize-restore")
def authorize_native_restore(
    request: Request, payload: NativeRestoreAuthorization,
) -> dict[str, str]:
    settings = get_settings()
    if not settings.uses_managed_desktop_database:
        raise ApiError(404, "Desktop SQLite restore is unavailable.", "BACKUP_UNSUPPORTED_ENGINE")
    boot = getattr(request.app.state, "bootstrap_status", None)
    if boot is None or boot.database_status not in {"ready", "needs_setup", "recovery_required"}:
        raise ApiError(409, "Wait for the desktop ledger status before restoring.", "RESTORE_UNAVAILABLE")
    paths = resolve_desktop_app_paths()
    require_managed_paths(paths, settings.active_env)
    source = Path(payload.backup_path)
    if not source.is_absolute() or source.suffix.lower() not in {".db", ".sqlite", ".sqlite3"}:
        raise ApiError(400, "Select a standalone SQLite backup.", "BACKUP_VALIDATION_FAILED")
    source = source.resolve()
    if source == paths.db_file:
        raise ApiError(400, "Select a standalone SQLite backup.", "BACKUP_VALIDATION_FAILED")
    if boot.database_status == "ready":
        actor = get_current_claims(request, credentials=None)
        with request_db_session() as db:
            revalidate_actor(db, claims=actor, require_admin=True)
            with backup_service.stage_backup(source, paths.staging, settings.active_env) as (_, digest, __):
                if payload.backup_sha256 and payload.backup_sha256 != digest:
                    raise ApiError(409, "Backup changed after verification. Select it again.", "BACKUP_CHANGED")
                grant = issue_native_restore_permit(paths, source, digest, actor, confirm_migration=False)
    else:
        recovery = payload.recovery_credentials
        digest = verify_recovery_credentials(
            paths, settings.active_env, source, recovery.email if recovery else "",
            recovery.password.get_secret_value() if recovery else "",
        )
        if payload.backup_sha256 and payload.backup_sha256 != digest:
            raise ApiError(409, "Backup changed after verification. Select it again.", "BACKUP_CHANGED")
        grant = issue_native_restore_permit(
            paths, source, digest, actor=None, confirm_migration=payload.confirm_migration,
        )
    return {"grant": grant}


@router.post("/restore", response_model=BackupRestoreResponse)
def restore_backup(
    payload: BackupRestoreRequest,
    request: Request,
    response: Response,
    actor: TokenClaims = Depends(get_current_claims),
) -> BackupRestoreResponse:
    if payload.confirmation_text.strip().upper() != "RESTORE":
        raise ApiError(
            400,
            'Type "RESTORE" to confirm replacing the active database with a validated snapshot.',
            "CONFIRMATION_REQUIRED",
        )

    settings = get_settings()
    if not settings.uses_managed_desktop_database:
        raise ApiError(400, "Restore is supported only for managed desktop SQLite.", "BACKUP_UNSUPPORTED_ENGINE")
    with request_db_session() as db:
        revalidate_actor(db, claims=actor, require_admin=True)
        paths, db_file = backup_service._resolve_active_paths_and_db(db)
    if db_file != paths.db_file:
        raise ApiError(409, "Restore destination is outside the managed ledger.", "INVALID_LEDGER_PATH")
    source_file = _resolve_safe_managed_backup(paths.backups, payload.file_path)
    res = execute_staged_atomic_restore(
        backup_file=source_file, paths=paths, environment=settings.active_env, actor=actor,
        ownership=getattr(request.app.state, "ledger_ownership", None),
    )
    response.delete_cookie(
        key=settings.cookie_name,
        path="/",
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
    )
    return res

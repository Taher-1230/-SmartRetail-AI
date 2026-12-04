from pathlib import Path
import re

from fastapi import APIRouter, Depends, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.dependencies.auth import require_admin, require_admin_claims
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
from app.services import backup_service
from app.utils.app_paths import resolve_app_data_paths
from app.utils.errors import ApiError
from app.utils.security import TokenClaims

router = APIRouter(prefix="/api/backups", tags=["Backups"])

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
    _claims: TokenClaims = Depends(require_admin_claims),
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


@router.post("/restore", response_model=BackupRestoreResponse)
def restore_backup(
    payload: BackupRestoreRequest,
    response: Response,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> BackupRestoreResponse:
    if payload.confirmation_text.strip().upper() != "RESTORE":
        raise ApiError(
            400,
            'Type "RESTORE" to confirm replacing the active database with a validated snapshot.',
            "CONFIRMATION_REQUIRED",
        )

    settings = get_settings()
    paths, db_file = backup_service._resolve_active_paths_and_db(db)  # noqa: SLF001
    store = db.scalar(select(StoreSetting).where(StoreSetting.singleton_key == 1))
    expected_inst = str(store.db_instance_id) if store else None
    source_file = _resolve_safe_managed_backup(paths.backups, payload.file_path)
    db.close()

    res = backup_service.execute_staged_atomic_restore(
        target_db=db_file,
        backup_file=source_file,
        paths=paths,
        expected_environment=settings.active_env,
        allow_different_instance=payload.allow_different_instance,
        expected_db_instance_id=expected_inst,
        invalidate_sessions=True,
    )
    response.delete_cookie(
        key=settings.cookie_name,
        path="/",
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
    )
    return res

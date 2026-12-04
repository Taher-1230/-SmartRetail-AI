from fastapi import APIRouter, Request

from app.config import get_settings
from app.database import is_maintenance_mode
from app.schemas.setup_backup import SystemStatusRead
from app.services import backup_service, sqlite_bootstrap
from app.utils.app_paths import resolve_app_data_paths

router = APIRouter(prefix="/api/system", tags=["System"])


@router.get("/status", response_model=SystemStatusRead)
def get_system_status(request: Request) -> SystemStatusRead:
    """Report current runtime environment, SQLite/PostgreSQL status, onboarding state, and recovery options."""
    settings = get_settings()
    if is_maintenance_mode():
        return SystemStatusRead(
            mode="desktop" if settings.desktop_mode else "web",
            active_environment=settings.active_env,
            database_dialect="sqlite" if settings.desktop_mode else "postgresql",
            database_status="maintenance",
            setup_completed=True,
            has_admin=True,
            error_code="MAINTENANCE_MODE",
            message="Database maintenance or backup restoration is currently in progress.",
            recovery_enabled=settings.local_recovery_enabled,
        )

    boot = None
    if settings.uses_managed_desktop_database:
        boot = getattr(request.app.state, "bootstrap_status", None)
    if boot is None:
        boot = sqlite_bootstrap.inspect_runtime_bootstrap_status()

    recoverable = []
    if boot.database_dialect == "sqlite" and (settings.desktop_mode or boot.database_status == "recovery_required"):
        paths = resolve_app_data_paths(
            app_env=settings.app_env,
            desktop_mode=settings.desktop_mode,
            explicit_root=settings.desktop_data_dir,
            active_env=settings.active_env,
        )
        recoverable = backup_service.list_recoverable_summaries(paths)

    return SystemStatusRead(
        mode="desktop" if boot.mode == "desktop" else "web",
        active_environment="demo" if boot.active_environment == "demo" else "production",
        database_dialect=boot.database_dialect,
        database_status=boot.database_status,  # type: ignore[arg-type]
        setup_completed=boot.setup_completed,
        has_admin=boot.has_admin,
        schema_version=boot.schema_version,
        db_path=boot.db_path,
        error_code=boot.error_code,
        message=boot.message,
        recovery_enabled=settings.local_recovery_enabled,
        recoverable_backups=recoverable,
    )

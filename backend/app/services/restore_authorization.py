"""Short-lived, single-use authorization for the separate desktop restore process."""

from pathlib import Path
import hashlib
import secrets
import time

from pydantic import BaseModel, ValidationError

from app.config import get_settings
from app.services.backup_service import stage_backup
from app.services.restore_service import Digest
from app.services.sqlite_ledger import open_sqlite_file
from app.utils.app_paths import AppDataPaths
from app.utils.errors import ApiError
from app.utils.ledger_files import LedgerOwnership, write_durable_json
from app.utils.rate_limit import auth_rate_limiter
from app.utils.security import TokenClaims, verify_password


class NativeRestorePermit(BaseModel):
    grant_hash: Digest
    launch_hash: Digest
    environment: str
    backup_path: str
    backup_sha256: Digest | None
    actor: TokenClaims | None
    confirm_migration: bool
    expires_at: float


def _permit_file(paths: AppDataPaths) -> Path:
    file = paths.config / "restore-authorization.json"
    if file.resolve() != file:
        raise ApiError(409, "Restore authorization path is invalid.", "INVALID_LEDGER_PATH")
    return file


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def verify_recovery_credentials(
    paths: AppDataPaths, environment: str, backup: Path, email: str, password: str,
) -> str:
    """Authenticate an active administrator from the verified backup when the live ledger is unavailable."""
    if not email or not password:
        raise ApiError(401, "Enter administrator credentials from the selected backup.", "RECOVERY_AUTH_REQUIRED")
    key = f"restore-recovery:{environment}"
    with stage_backup(backup, paths.staging, environment) as (staged, digest, _):
        allowed, _ = auth_rate_limiter.check_and_record_failure(key, max_attempts=5, window_seconds=900)
        if not allowed:
            raise ApiError(429, "Too many recovery attempts. Wait 15 minutes and try again.", "RECOVERY_RATE_LIMITED")
        with open_sqlite_file(staged, immutable=True) as connection:
            row = connection.execute(
                "SELECT password_hash FROM users WHERE lower(email) = ? AND role = 'admin' AND is_active = 1",
                (email.strip().lower(),),
            ).fetchone()
        if not row or not verify_password(password, row[0]):
            raise ApiError(401, "Backup administrator credentials did not match.", "RECOVERY_AUTH_REQUIRED")
        auth_rate_limiter.reset_key(key)
        return digest


def issue_native_restore_permit(
    paths: AppDataPaths, backup: Path, digest: str | None, actor: TokenClaims | None, *,
    confirm_migration: bool,
) -> str:
    settings = get_settings()
    grant = secrets.token_hex(32)
    expires_at = min(time.time() + 90, actor.expires_at) if actor else time.time() + 90
    permit = NativeRestorePermit(
        grant_hash=_hash(grant), launch_hash=_hash(settings.desktop_token),
        environment=settings.active_env, backup_path=str(backup), backup_sha256=digest, actor=actor,
        confirm_migration=confirm_migration, expires_at=expires_at,
    )
    write_durable_json(_permit_file(paths), permit.model_dump(mode="json"))
    return grant


def consume_native_restore_permit(
    paths: AppDataPaths, ownership: LedgerOwnership, backup: Path, grant: str,
) -> NativeRestorePermit:
    ownership.verify(paths.db_file)
    settings = get_settings()
    file = _permit_file(paths)
    try:
        permit = NativeRestorePermit.model_validate_json(file.read_bytes())
    except (OSError, ValidationError) as exc:
        raise ApiError(401, "A fresh desktop restore authorization is required.", "RESTORE_AUTH_REQUIRED") from exc
    if (
        len(grant) != 64 or len(settings.desktop_token) < 32
        or not secrets.compare_digest(permit.grant_hash, _hash(grant))
        or not secrets.compare_digest(permit.launch_hash, _hash(settings.desktop_token))
        or permit.environment != settings.active_env
        or Path(permit.backup_path) != backup
        or permit.expires_at <= time.time()
    ):
        raise ApiError(401, "A fresh desktop restore authorization is required.", "RESTORE_AUTH_REQUIRED")
    used = file.with_name("restore-authorization.used.json")
    from app.utils.ledger_files import replace_durably

    replace_durably(file, used)
    used.unlink(missing_ok=True)
    return permit


def clear_native_restore_permit(paths: AppDataPaths) -> None:
    _permit_file(paths).unlink(missing_ok=True)

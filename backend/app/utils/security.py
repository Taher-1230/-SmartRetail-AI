from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import json
import secrets
from typing import Any
import uuid

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from app.config import get_settings
from app.utils.app_paths import AppDataPaths, resolve_app_data_paths

_password_hasher = PasswordHasher()
RECOVERY_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


class SecurityConfigurationError(RuntimeError):
    """Raised when JWT_SECRET_KEY is missing or insecure."""


@dataclass(frozen=True)
class TokenClaims:
    user_id: uuid.UUID
    role: str
    token_version: int
    env: str
    expires_at: int
    ledger_epoch: str | None


def read_ledger_epoch(paths: AppDataPaths) -> str | None:
    epoch_file = paths.config / "session-epoch.json"
    try:
        value = json.loads(epoch_file.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as exc:
        raise SecurityConfigurationError("The ledger session state cannot be read.") from exc
    if not isinstance(value, str) or len(value) != 64 or any(ch not in "0123456789abcdef" for ch in value):
        raise SecurityConfigurationError("The ledger session state is invalid.")
    return value


def get_active_ledger_epoch() -> str | None:
    settings = get_settings()
    if not settings.uses_managed_desktop_database:
        return None
    paths = resolve_app_data_paths(
        app_env=settings.app_env, desktop_mode=True,
        explicit_root=settings.desktop_data_dir, active_env=settings.active_env,
    )
    return read_ledger_epoch(paths)


def hash_password(plain_password: str) -> str:
    return _password_hasher.hash(plain_password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    try:
        return _password_hasher.verify(password_hash, plain_password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def generate_recovery_code() -> str:
    """Generate a CSPRNG high-entropy 16-character recovery code formatted for offline display."""
    raw = "".join(secrets.choice(RECOVERY_ALPHABET) for _ in range(16))
    return f"SR-{raw[0:4]}-{raw[4:8]}-{raw[8:12]}-{raw[12:16]}"


def normalize_recovery_code(raw_code: str) -> str:
    """Normalize user-entered recovery codes safely (case-insensitive, preserves optional SR-)."""
    cleaned = "".join(ch for ch in raw_code.strip().upper() if ch.isalnum())
    if cleaned.startswith("SR") and len(cleaned) == 18:
        cleaned = cleaned[2:]
    if len(cleaned) != 16:
        return ""
    return f"SR-{cleaned[0:4]}-{cleaned[4:8]}-{cleaned[8:12]}-{cleaned[12:16]}"


def hash_recovery_code(raw_code: str) -> str:
    normalized = normalize_recovery_code(raw_code)
    if not normalized:
        raise ValueError("Invalid recovery code format.")
    return _password_hasher.hash(normalized)


def verify_recovery_code(raw_code: str, stored_hash: str | None) -> bool:
    if not stored_hash:
        return False
    normalized = normalize_recovery_code(raw_code)
    if not normalized:
        return False
    return verify_password(normalized, stored_hash)


def _get_jwt_secret() -> str:
    settings = get_settings()
    secret = settings.jwt_secret_key.strip()
    if not secret or secret.startswith("replace-with-"):
        raise SecurityConfigurationError(
            "JWT_SECRET_KEY is not configured. Set a strong random secret in backend/.env or desktop runtime."
        )
    return secret


def create_access_token(
    subject: str,
    role: str,
    expires_minutes: int | None = None,
    *,
    token_version: int = 1,
    env: str | None = None,
) -> str:
    settings = get_settings()
    ttl = expires_minutes or settings.jwt_access_token_expire_minutes
    now = datetime.now(timezone.utc)
    active_env = env or settings.active_env
    payload: dict[str, Any] = {
        "sub": subject,
        "role": role,
        "tv": int(token_version),
        "env": active_env,
        "ledger_epoch": get_active_ledger_epoch(),
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=ttl)).timestamp()),
    }
    return jwt.encode(payload, _get_jwt_secret(), algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict[str, Any]:
    settings = get_settings()
    payload = jwt.decode(
        token,
        _get_jwt_secret(),
        algorithms=[settings.jwt_algorithm],
        options={"require": ["sub", "exp", "role"]},
    )
    if payload.get("ledger_epoch") != get_active_ledger_epoch():
        raise jwt.InvalidTokenError("Session belongs to an earlier ledger restore generation.")
    return payload

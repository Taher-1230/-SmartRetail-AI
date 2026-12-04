import uuid

import jwt
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models.user import User
from app.utils.errors import ApiError
from app.utils.security import (
    SecurityConfigurationError,
    TokenClaims,
    decode_access_token,
    get_active_ledger_epoch,
)

_bearer_scheme = HTTPBearer(auto_error=False)


def get_current_claims(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
) -> TokenClaims:
    """Validate JWT signature, expiration, and environment purely in memory without opening a DB tx."""
    settings = get_settings()
    token: str | None = request.cookies.get(settings.cookie_name)
    if not token and credentials is not None:
        token = credentials.credentials

    if not token:
        raise ApiError(401, "Authentication required.", "UNAUTHORIZED")

    return read_token_claims(token)


def read_token_claims(token: str) -> TokenClaims:
    settings = get_settings()
    try:
        payload = decode_access_token(token)
        user_id = uuid.UUID(str(payload["sub"]))
        role = str(payload["role"])
        token_version = int(payload.get("tv", 1))
        token_env = str(payload.get("env", settings.active_env))
    except SecurityConfigurationError as exc:
        raise ApiError(500, str(exc), "SERVER_MISCONFIGURED") from exc
    except jwt.ExpiredSignatureError as exc:
        raise ApiError(401, "Session expired. Please sign in again.", "TOKEN_EXPIRED") from exc
    except (jwt.InvalidTokenError, ValueError, TypeError) as exc:
        raise ApiError(401, "Invalid authentication token.", "UNAUTHORIZED") from exc

    if token_env != settings.active_env:
        raise ApiError(
            401,
            "Session belongs to a different environment. Please sign in again.",
            "ENVIRONMENT_MISMATCH",
        )

    return TokenClaims(
        user_id=user_id,
        role=role,
        token_version=token_version,
        env=token_env,
        expires_at=int(payload["exp"]),
        ledger_epoch=payload.get("ledger_epoch"),
    )


def require_admin_claims(claims: TokenClaims = Depends(get_current_claims)) -> TokenClaims:
    """Validate admin role from signed JWT prior to acquiring write locks."""
    if claims.role != "admin":
        raise ApiError(
            403,
            "Administrator permission is required for this operation.",
            "FORBIDDEN",
        )
    return claims


def revalidate_actor(
    db: Session,
    *,
    claims: TokenClaims | None = None,
    actor: User | None = None,
    require_admin: bool = False,
) -> User:
    """Revalidate user existence, active status, role, and token_version inside active transaction."""
    if claims is not None:
        if claims.ledger_epoch != get_active_ledger_epoch():
            raise ApiError(401, "Session was invalidated by a ledger restore.", "SESSION_REVOKED")
        target_id = claims.user_id
        expected_tv: int | None = claims.token_version
    elif actor is not None:
        target_id = actor.id
        expected_tv = None
    else:
        raise ApiError(401, "Authentication required.", "UNAUTHORIZED")

    user = db.get(User, target_id, populate_existing=True)
    if user is None or not user.is_active:
        raise ApiError(401, "User account is inactive or no longer exists.", "UNAUTHORIZED")

    if expected_tv is not None and user.token_version != expected_tv:
        raise ApiError(
            401,
            "Session has been invalidated after password or recovery change. Please sign in again.",
            "SESSION_REVOKED",
        )

    if require_admin and user.role != "admin":
        raise ApiError(
            403,
            "Administrator permission is required for this operation.",
            "FORBIDDEN",
        )
    return user


def get_current_user(
    db: Session = Depends(get_db),
    claims: TokenClaims = Depends(get_current_claims),
) -> User:
    """Resolve and verify active user from DB for read endpoints."""
    return revalidate_actor(db, claims=claims, require_admin=False)


def require_admin(current_user: User = Depends(get_current_user)) -> User:
    """Restrict access to users with the 'admin' role."""
    if current_user.role != "admin":
        raise ApiError(
            403,
            "Administrator permission is required for this operation.",
            "FORBIDDEN",
        )
    return current_user

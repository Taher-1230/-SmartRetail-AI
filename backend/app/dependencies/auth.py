import uuid

import jwt
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models.user import User
from app.utils.errors import ApiError
from app.utils.security import SecurityConfigurationError, decode_access_token

_bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Resolve authenticated user from HttpOnly cookie or Authorization Bearer header."""
    settings = get_settings()
    token: str | None = request.cookies.get(settings.cookie_name)
    if not token and credentials is not None:
        token = credentials.credentials

    if not token:
        raise ApiError(401, "Authentication required.", "UNAUTHORIZED")

    try:
        payload = decode_access_token(token)
        user_id = uuid.UUID(str(payload["sub"]))
    except SecurityConfigurationError as exc:
        raise ApiError(500, str(exc), "SERVER_MISCONFIGURED") from exc
    except jwt.ExpiredSignatureError as exc:
        raise ApiError(401, "Session expired. Please sign in again.", "TOKEN_EXPIRED") from exc
    except (jwt.InvalidTokenError, ValueError) as exc:
        raise ApiError(401, "Invalid authentication token.", "UNAUTHORIZED") from exc

    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise ApiError(401, "User account is inactive or no longer exists.", "UNAUTHORIZED")

    return user


def require_admin(current_user: User = Depends(get_current_user)) -> User:
    """Restrict access to users with the 'admin' role."""
    if current_user.role != "admin":
        raise ApiError(
            403,
            "Administrator permission is required for this operation.",
            "FORBIDDEN",
        )
    return current_user

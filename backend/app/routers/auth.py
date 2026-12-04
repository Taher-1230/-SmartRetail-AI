from datetime import datetime, timezone
import uuid

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db, run_in_write_transaction
from app.dependencies.auth import get_current_claims, get_current_user, revalidate_actor
from app.models.user import User
from app.schemas.auth import LoginRequest, LoginResponse, UserRead
from app.schemas.setup_backup import (
    ChangePasswordRequest,
    RecoverPasswordRequest,
    RecoveryCodeResponse,
)
from app.utils.errors import ApiError
from app.utils.rate_limit import auth_rate_limiter
from app.utils.security import (
    SecurityConfigurationError,
    TokenClaims,
    create_access_token,
    generate_recovery_code,
    hash_password,
    hash_recovery_code,
    verify_password,
    verify_recovery_code,
)

router = APIRouter(prefix="/api/auth", tags=["Authentication"])

MAX_LOGIN_FAILURES = 10
LOGIN_WINDOW_SECONDS = 300
MAX_RECOVERY_FAILURES = 5
RECOVERY_WINDOW_SECONDS = 900


def _client_key(request: Request, prefix: str, email: str) -> str:
    host = request.client.host if request.client else "local"
    return f"{prefix}:{host}:{email}"


def _set_session_cookie(response: Response, user: User) -> None:
    settings = get_settings()
    try:
        token = create_access_token(
            subject=str(user.id),
            role=user.role,
            token_version=user.token_version,
            env=settings.active_env,
        )
    except SecurityConfigurationError as exc:
        raise ApiError(500, str(exc), "SERVER_MISCONFIGURED") from exc

    response.set_cookie(
        key=settings.cookie_name,
        value=token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        max_age=settings.jwt_access_token_expire_minutes * 60,
        path="/",
    )


@router.post("/login", response_model=LoginResponse)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> LoginResponse:
    email_normalized = payload.email.strip().lower()
    rate_key = _client_key(request, "login", email_normalized)
    blocked, retry_after = auth_rate_limiter.is_blocked(
        rate_key, max_attempts=MAX_LOGIN_FAILURES, window_seconds=LOGIN_WINDOW_SECONDS
    )
    if blocked:
        raise ApiError(
            429,
            f"Too many failed login attempts. Try again in {retry_after} seconds.",
            "RATE_LIMITED",
        )

    user = db.scalar(select(User).where(func.lower(User.email) == email_normalized))

    if user is None or not user.is_active or not verify_password(payload.password, user.password_hash):
        auth_rate_limiter.check_and_record_failure(
            rate_key, max_attempts=MAX_LOGIN_FAILURES, window_seconds=LOGIN_WINDOW_SECONDS
        )
        raise ApiError(401, "Invalid email or password.", "INVALID_CREDENTIALS")

    auth_rate_limiter.reset_key(rate_key)
    _set_session_cookie(response, user)
    return LoginResponse(user=UserRead.model_validate(user), token_type="bearer")


@router.get("/me", response_model=UserRead)
def get_me(current_user: User = Depends(get_current_user)) -> UserRead:
    return UserRead.model_validate(current_user)


@router.post("/logout", status_code=204)
def logout(response: Response) -> None:
    settings = get_settings()
    response.delete_cookie(
        key=settings.cookie_name,
        path="/",
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
    )


@router.post("/change-password", status_code=200)
def change_password(
    payload: ChangePasswordRequest,
    response: Response,
    db: Session = Depends(get_db),
    claims: TokenClaims = Depends(get_current_claims),
) -> dict[str, str]:
    new_hash = hash_password(payload.new_password)

    def _op(tx_db: Session) -> uuid.UUID:
        user = revalidate_actor(tx_db, claims=claims, require_admin=False)
        if not verify_password(payload.current_password, user.password_hash):
            raise ApiError(401, "Current password is incorrect.", "INVALID_CURRENT_PASSWORD")
        user.password_hash = new_hash
        user.token_version += 1
        tx_db.flush()
        return user.id

    user_id = run_in_write_transaction(db, _op)
    updated_user = db.get(User, user_id, populate_existing=True)
    assert updated_user is not None
    _set_session_cookie(response, updated_user)
    return {"message": "Password updated successfully. All older sessions have been invalidated."}


@router.post("/recover-password", response_model=RecoveryCodeResponse)
def recover_password_with_code(
    payload: RecoverPasswordRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> RecoveryCodeResponse:
    """Offline recovery using single-use high-entropy recovery code (desktop/local runtime only)."""
    settings = get_settings()
    if not settings.local_recovery_enabled:
        raise ApiError(
            404,
            "Local recovery code reset is disabled on web deployments.",
            "RECOVERY_DISABLED",
        )

    email_norm = payload.email.strip().lower()
    rate_key = _client_key(request, "recover", email_norm)
    blocked, retry_after = auth_rate_limiter.is_blocked(
        rate_key, max_attempts=MAX_RECOVERY_FAILURES, window_seconds=RECOVERY_WINDOW_SECONDS
    )
    if blocked:
        raise ApiError(
            429,
            f"Too many failed recovery attempts. Wait {retry_after} seconds before retrying.",
            "RECOVERY_RATE_LIMITED",
        )

    new_password_hash = hash_password(payload.new_password)
    next_code = generate_recovery_code()
    next_recovery_hash = hash_recovery_code(next_code)
    now = datetime.now(timezone.utc)

    def _op(tx_db: Session) -> uuid.UUID | None:
        stmt = select(User).where(func.lower(User.email) == email_norm).execution_options(
            populate_existing=True
        )
        if tx_db.get_bind().dialect.name == "postgresql":
            stmt = stmt.with_for_update()
        user = tx_db.scalar(stmt)

        # Constant error shape prevents account enumeration across active/inactive/nonexistent emails
        if user is None or not user.is_active or not verify_recovery_code(
            payload.recovery_code, user.recovery_code_hash
        ):
            return None

        user.password_hash = new_password_hash
        user.token_version += 1
        user.recovery_code_hash = next_recovery_hash
        user.recovery_code_generated_at = now
        tx_db.flush()
        return user.id

    recovered_user_id = run_in_write_transaction(db, _op)
    if recovered_user_id is None:
        auth_rate_limiter.check_and_record_failure(
            rate_key, max_attempts=MAX_RECOVERY_FAILURES, window_seconds=RECOVERY_WINDOW_SECONDS
        )
        raise ApiError(401, "Invalid email or recovery code.", "RECOVERY_FAILED")

    auth_rate_limiter.reset_key(rate_key)
    settings_current = get_settings()
    response.delete_cookie(
        key=settings_current.cookie_name,
        path="/",
        httponly=True,
        secure=settings_current.cookie_secure,
        samesite=settings_current.cookie_samesite,
    )
    return RecoveryCodeResponse(
        message="Password reset completed and prior sessions invalidated. Save your newly rotated recovery code.",
        recovery_code=next_code,
        warning="Your previous recovery code is now retired. Record this new code securely.",
    )


@router.post("/regenerate-recovery-code", response_model=RecoveryCodeResponse)
def regenerate_recovery_code(
    payload: LoginRequest,
    db: Session = Depends(get_db),
    claims: TokenClaims = Depends(get_current_claims),
) -> RecoveryCodeResponse:
    """Allow an authenticated administrator to rotate their recovery code after verifying password."""
    next_code = generate_recovery_code()
    next_hash = hash_recovery_code(next_code)
    now = datetime.now(timezone.utc)

    def _op(tx_db: Session) -> None:
        user = revalidate_actor(tx_db, claims=claims, require_admin=True)
        if user.email.lower() != payload.email.strip().lower() or not verify_password(
            payload.password, user.password_hash
        ):
            raise ApiError(401, "Invalid administrator credentials.", "INVALID_CREDENTIALS")
        user.recovery_code_hash = next_hash
        user.recovery_code_generated_at = now
        tx_db.flush()

    run_in_write_transaction(db, _op)
    return RecoveryCodeResponse(
        message="New single-use recovery code generated.",
        recovery_code=next_code,
        warning="Store this recovery code securely outside the computer. It is shown only once.",
    )

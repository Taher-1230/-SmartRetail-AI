from fastapi import APIRouter, Depends, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.dependencies.auth import get_current_user
from app.models.user import User
from app.schemas.auth import LoginRequest, LoginResponse, UserRead
from app.utils.errors import ApiError
from app.utils.security import SecurityConfigurationError, create_access_token, verify_password

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


@router.post("/login", response_model=LoginResponse)
def login(payload: LoginRequest, response: Response, db: Session = Depends(get_db)) -> LoginResponse:
    email_normalized = payload.email.strip().lower()
    user = db.scalar(select(User).where(func.lower(User.email) == email_normalized))

    if user is None or not user.is_active or not verify_password(payload.password, user.password_hash):
        raise ApiError(401, "Invalid email or password.", "INVALID_CREDENTIALS")

    settings = get_settings()
    try:
        token = create_access_token(subject=str(user.id), role=user.role)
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

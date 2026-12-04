import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db, run_in_write_transaction
from app.dependencies.auth import require_admin, require_admin_claims, revalidate_actor
from app.models.user import User
from app.schemas.auth import UserRead
from app.schemas.user import UserCreateRequest
from app.utils.errors import ApiError
from app.utils.security import TokenClaims, hash_password

router = APIRouter(prefix="/api/users", tags=["Users"])


@router.get("", response_model=list[UserRead])
def list_users(
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[UserRead]:
    users = db.scalars(select(User).order_by(User.created_at.desc())).all()
    return [UserRead.model_validate(u) for u in users]


@router.post("", response_model=UserRead, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: UserCreateRequest,
    claims: TokenClaims = Depends(require_admin_claims),
    db: Session = Depends(get_db),
) -> UserRead:
    email_normalized = payload.email.strip().lower()

    def _op(tx_db: Session) -> uuid.UUID:
        revalidate_actor(tx_db, claims=claims, require_admin=True)
        existing = tx_db.scalar(select(User.id).where(func.lower(User.email) == email_normalized))
        if existing is not None:
            raise ApiError(
                409,
                f'An account with email "{email_normalized}" already exists.',
                "DUPLICATE_EMAIL",
                [{"field": "email", "message": "Email already registered."}],
            )

        user = User(
            name=payload.name,
            email=email_normalized,
            password_hash=hash_password(payload.password),
            role=payload.role,
            is_active=True,
            is_demo=False,
            token_version=1,
        )
        tx_db.add(user)
        tx_db.flush()
        return user.id

    user_id = run_in_write_transaction(db, _op)
    created = db.get(User, user_id, populate_existing=True)
    assert created is not None
    return UserRead.model_validate(created)

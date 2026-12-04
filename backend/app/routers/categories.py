import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db, run_in_write_transaction
from app.dependencies.auth import get_current_user, require_admin_claims, revalidate_actor
from app.models.category import Category
from app.models.user import User
from app.schemas.category import CategoryCreateRequest, CategoryRead
from app.utils.errors import ApiError
from app.utils.security import TokenClaims

router = APIRouter(prefix="/api/categories", tags=["Categories"])


@router.get("", response_model=list[CategoryRead])
def list_categories(
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[CategoryRead]:
    categories = db.scalars(select(Category).order_by(Category.name.asc())).all()
    return [CategoryRead.model_validate(cat) for cat in categories]


@router.post("", response_model=CategoryRead, status_code=status.HTTP_201_CREATED)
def create_category(
    payload: CategoryCreateRequest,
    claims: TokenClaims = Depends(require_admin_claims),
    db: Session = Depends(get_db),
) -> CategoryRead:
    def _op(tx_db: Session) -> uuid.UUID:
        revalidate_actor(tx_db, claims=claims, require_admin=True)
        existing = tx_db.scalar(
            select(Category.id).where(func.lower(Category.name) == payload.name.lower())
        )
        if existing is not None:
            raise ApiError(
                409,
                f'Category "{payload.name}" already exists.',
                "DUPLICATE_CATEGORY",
                [{"field": "name", "message": "Category already exists."}],
            )

        category = Category(name=payload.name, description=payload.description)
        tx_db.add(category)
        tx_db.flush()
        return category.id

    cat_id = run_in_write_transaction(db, _op)
    created = db.get(Category, cat_id, populate_existing=True)
    assert created is not None
    return CategoryRead.model_validate(created)

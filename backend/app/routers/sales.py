import uuid

from fastapi import APIRouter, Depends, Header, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.auth import get_current_claims, get_current_user
from app.models.user import User
from app.schemas.pricing import PricingPreview
from app.schemas.sale import SaleCreateRequest, SaleListResponse, SaleRead
from app.services import sale_service
from app.utils.security import TokenClaims

router = APIRouter(prefix="/api/sales", tags=["Sales"])


@router.post("", response_model=SaleRead, status_code=status.HTTP_201_CREATED)
def create_sale(
    payload: SaleCreateRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    claims: TokenClaims = Depends(get_current_claims),
    db: Session = Depends(get_db),
) -> SaleRead:
    return sale_service.create_sale_checkout(
        db,
        payload,
        claims=claims,
        header_idempotency_key=idempotency_key,
    )


@router.post("/pricing-preview", response_model=PricingPreview)
def pricing_preview(
    payload: SaleCreateRequest, actor: User = Depends(get_current_user), db: Session = Depends(get_db),
) -> PricingPreview:
    return sale_service.preview_sale(db, payload, actor)


@router.get("", response_model=SaleListResponse)
def list_sales(
    q: str | None = Query(default=None),
    payment_method: str | None = Query(default=None, alias="paymentMethod"),
    range_key: str = Query(default="90d", alias="range"),
    exclude_demo: bool = Query(default=False, alias="excludeDemo"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SaleListResponse:
    items = sale_service.list_sales(
        db,
        q=q,
        payment_method=payment_method,
        range_key=range_key,
        exclude_demo=exclude_demo,
        include_profit=current_user.role == "admin",
    )
    return SaleListResponse(items=items, total=len(items))


@router.get("/{sale_id}", response_model=SaleRead)
def get_sale(
    sale_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SaleRead:
    return sale_service.get_sale_or_404(db, sale_id, include_profit=current_user.role == "admin")

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.auth import get_current_claims, get_current_user, require_admin_claims
from app.models.user import User
from app.schemas.product import (
    BarcodeGenerateResponse,
    ProductCreateRequest,
    ProductListResponse,
    ProductRead,
    ProductUpdateRequest,
)
from app.schemas.pricing import ProductPricing
from app.services import pricing_service, product_service
from app.services.order_service import reserved_quantities
from app.utils.security import TokenClaims

router = APIRouter(prefix="/api/products", tags=["Products"])


@router.get("", response_model=ProductListResponse)
def list_products(
    q: str | None = Query(default=None),
    category_id: uuid.UUID | None = Query(default=None, alias="categoryId"),
    category: str | None = Query(default=None),
    stock_status: str | None = Query(default=None, alias="stockStatus"),
    include_inactive: bool = Query(default=False, alias="includeInactive"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProductListResponse:
    items = product_service.list_products(
        db,
        q=q,
        category_id=category_id,
        category_name=category,
        stock_status=stock_status,
        include_inactive=include_inactive,
        include_cost=current_user.role == "admin",
    )
    return ProductListResponse(items=items, total=len(items))


@router.post("/generate-barcode", response_model=BarcodeGenerateResponse)
def generate_barcode(
    claims: TokenClaims = Depends(require_admin_claims),
    db: Session = Depends(get_db),
) -> BarcodeGenerateResponse:
    code = product_service.generate_unique_internal_barcode(db, claims=claims)
    return BarcodeGenerateResponse(barcode=code, barcode_source="INTERNAL")


@router.get("/{product_id}/pricing", response_model=ProductPricing)
def get_pricing(
    product_id: uuid.UUID, _actor: User = Depends(get_current_user), db: Session = Depends(get_db),
) -> ProductPricing:
    return pricing_service.get_pricing(db, product_id)


@router.put("/{product_id}/pricing", response_model=ProductPricing)
def update_pricing(
    product_id: uuid.UUID, payload: ProductPricing,
    claims: TokenClaims = Depends(require_admin_claims), db: Session = Depends(get_db),
) -> ProductPricing:
    return pricing_service.save_pricing(db, product_id, payload, claims=claims)


@router.get("/barcode/{barcode}", response_model=ProductRead)
def get_by_barcode(
    barcode: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProductRead:
    product = product_service.get_product_by_barcode_or_404(db, barcode)
    return product_service.to_product_read(
        product, include_cost=current_user.role == "admin",
        available=product.stock_quantity - reserved_quantities(db, [product.id]).get(product.id, 0),
    )


@router.get("/{product_id}", response_model=ProductRead)
def get_product(
    product_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProductRead:
    product = product_service.get_product_or_404(db, product_id)
    return product_service.to_product_read(
        product, include_cost=current_user.role == "admin",
        available=product.stock_quantity - reserved_quantities(db, [product.id]).get(product.id, 0),
    )


@router.post("", response_model=ProductRead, status_code=status.HTTP_201_CREATED)
def create_product(
    payload: ProductCreateRequest,
    claims: TokenClaims = Depends(require_admin_claims),
    db: Session = Depends(get_db),
) -> ProductRead:
    return product_service.create_product(db, payload, claims=claims)


@router.patch("/{product_id}", response_model=ProductRead)
def update_product(
    product_id: uuid.UUID,
    payload: ProductUpdateRequest,
    claims: TokenClaims = Depends(get_current_claims),
    db: Session = Depends(get_db),
) -> ProductRead:
    return product_service.update_product(
        db,
        product_id,
        payload,
        claims=claims,
    )


@router.delete("/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_product(
    product_id: uuid.UUID,
    claims: TokenClaims = Depends(require_admin_claims),
    db: Session = Depends(get_db),
) -> None:
    product_service.deactivate_product(db, product_id, claims=claims)

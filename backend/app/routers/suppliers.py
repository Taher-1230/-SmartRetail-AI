import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.auth import get_current_user, require_admin, require_admin_claims
from app.models.user import User
from app.schemas.purchase import PurchaseRead
from app.schemas.supplier import SupplierCreateRequest, SupplierRead, SupplierUpdateRequest
from app.services import purchase_service, supplier_service
from app.utils.security import TokenClaims

router = APIRouter(prefix="/api/suppliers", tags=["Suppliers"])


@router.get("", response_model=list[SupplierRead])
def list_suppliers(
    include_inactive: bool = Query(default=False, alias="includeInactive"),
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[SupplierRead]:
    return supplier_service.list_suppliers(db, include_inactive=include_inactive)


@router.post("", response_model=SupplierRead, status_code=status.HTTP_201_CREATED)
def create_supplier(
    payload: SupplierCreateRequest,
    claims: TokenClaims = Depends(require_admin_claims),
    db: Session = Depends(get_db),
) -> SupplierRead:
    return supplier_service.create_supplier(db, payload, claims=claims)


@router.patch("/{supplier_id}", response_model=SupplierRead)
def update_supplier(
    supplier_id: uuid.UUID,
    payload: SupplierUpdateRequest,
    claims: TokenClaims = Depends(require_admin_claims),
    db: Session = Depends(get_db),
) -> SupplierRead:
    return supplier_service.update_supplier(db, supplier_id, payload, claims=claims)


@router.get("/{supplier_id}/purchases", response_model=list[PurchaseRead])
def get_supplier_purchases(
    supplier_id: uuid.UUID,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[PurchaseRead]:
    return purchase_service.list_purchases(db, supplier_id=supplier_id)

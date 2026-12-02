import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.auth import require_admin
from app.models.user import User
from app.schemas.purchase import PurchaseCreateRequest, PurchaseRead
from app.services import purchase_service

router = APIRouter(prefix="/api/purchases", tags=["Purchases"])


@router.get("", response_model=list[PurchaseRead])
def list_purchases(
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[PurchaseRead]:
    return purchase_service.list_purchases(db)


@router.post("", response_model=PurchaseRead, status_code=status.HTTP_201_CREATED)
def create_purchase(
    payload: PurchaseCreateRequest,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> PurchaseRead:
    return purchase_service.create_purchase(db, payload, admin)


@router.post("/{purchase_id}/confirm", response_model=PurchaseRead)
def confirm_purchase(
    purchase_id: uuid.UUID,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> PurchaseRead:
    return purchase_service.confirm_purchase(db, purchase_id, admin)

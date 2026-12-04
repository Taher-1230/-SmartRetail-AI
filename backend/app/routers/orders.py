from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.auth import get_current_claims, get_current_user, require_admin_claims
from app.models.user import User
from app.routers.finance import RequestKey
from app.schemas.order import OrderAdvanceInput, OrderCancel, OrderCompletion, OrderCreate, OrderRead, OrderStatus
from app.schemas.sale import SaleRead
from app.services import order_service, sale_service
from app.utils.security import TokenClaims

router = APIRouter(prefix="/api/orders", tags=["Quotations and orders"])


@router.get("", response_model=list[OrderRead])
def list_orders(
    status: OrderStatus | None = None, q: str = Query(default="", max_length=150),
    _actor: User = Depends(get_current_user), db: Session = Depends(get_db),
) -> list[OrderRead]:
    return order_service.list_orders(db, status, q.strip())


@router.get("/{order_id}", response_model=OrderRead)
def read_order(
    order_id: UUID, _actor: User = Depends(get_current_user), db: Session = Depends(get_db),
) -> OrderRead:
    return order_service.to_order_read(db, order_service.get_order(db, order_id))


@router.post("", response_model=OrderRead, status_code=201)
def create_quote(
    payload: OrderCreate, key: RequestKey, claims: TokenClaims = Depends(get_current_claims),
    db: Session = Depends(get_db),
) -> OrderRead:
    return order_service.create_quote(db, payload, key, claims=claims)


@router.post("/{order_id}/confirm", response_model=OrderRead)
def confirm_order(
    order_id: UUID, key: RequestKey, claims: TokenClaims = Depends(require_admin_claims), db: Session = Depends(get_db),
) -> OrderRead:
    return order_service.transition_order(db, order_id, "CONFIRMED", key, claims=claims)


@router.post("/{order_id}/ready", response_model=OrderRead)
def mark_ready(
    order_id: UUID, key: RequestKey, claims: TokenClaims = Depends(require_admin_claims), db: Session = Depends(get_db),
) -> OrderRead:
    return order_service.transition_order(db, order_id, "READY", key, claims=claims)


@router.post("/{order_id}/advances", response_model=OrderRead, status_code=201)
def record_advance(
    order_id: UUID, payload: OrderAdvanceInput, key: RequestKey,
    claims: TokenClaims = Depends(require_admin_claims), db: Session = Depends(get_db),
) -> OrderRead:
    return order_service.record_advance(db, order_id, payload, key, claims=claims)


@router.post("/{order_id}/cancel", response_model=OrderRead)
def cancel_order(
    order_id: UUID, payload: OrderCancel, key: RequestKey,
    claims: TokenClaims = Depends(require_admin_claims), db: Session = Depends(get_db),
) -> OrderRead:
    return order_service.cancel_order(db, order_id, payload, key, claims=claims)


@router.post("/{order_id}/invoice", response_model=SaleRead, status_code=201)
def complete_order(
    order_id: UUID, payload: OrderCompletion, key: RequestKey,
    claims: TokenClaims = Depends(require_admin_claims), db: Session = Depends(get_db),
) -> SaleRead:
    return sale_service.create_sale_checkout(
        db, payload.model_copy(update={"order_id": order_id}), claims=claims, header_idempotency_key=key,
    )

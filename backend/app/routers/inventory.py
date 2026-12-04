from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.auth import get_current_claims, get_current_user
from app.models.user import User
from app.schemas.inventory import (
    InventoryAdjustRequest,
    InventoryAdjustResponse,
    InventoryOverviewResponse,
    StockMovementRead,
)
from app.schemas.product import ProductRead
from app.services import inventory_service
from app.utils.security import TokenClaims

router = APIRouter(prefix="/api/inventory", tags=["Inventory"])


@router.get("", response_model=InventoryOverviewResponse)
def get_inventory(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> InventoryOverviewResponse:
    return inventory_service.get_inventory_overview(db, include_cost=current_user.role == "admin")


@router.get("/low-stock", response_model=list[ProductRead])
def get_low_stock(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ProductRead]:
    return inventory_service.get_low_stock_products(db, include_cost=current_user.role == "admin")


@router.post("/adjust", response_model=InventoryAdjustResponse, status_code=status.HTTP_201_CREATED)
def adjust_inventory(
    payload: InventoryAdjustRequest,
    claims: TokenClaims = Depends(get_current_claims),
    db: Session = Depends(get_db),
) -> InventoryAdjustResponse:
    return inventory_service.adjust_stock(db, payload, claims=claims)


@router.get("/movements", response_model=list[StockMovementRead])
def get_movements(
    limit: int = Query(default=100, ge=1, le=500),
    movement_type: str | None = Query(default=None, alias="movementType"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[StockMovementRead]:
    return inventory_service.list_movements(
        db,
        limit=limit,
        include_cost=current_user.role == "admin",
        movement_type=movement_type,
    )

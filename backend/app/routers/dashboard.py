from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.auth import get_current_user
from app.models.user import User
from app.schemas.dashboard import (
    CategorySalesPointRead,
    DashboardSummaryRead,
    RevenueTrendPointRead,
    TopProductPointRead,
)
from app.services import dashboard_service

router = APIRouter(prefix="/api/dashboard", tags=["Dashboard"])


@router.get("/summary", response_model=DashboardSummaryRead)
def get_summary(
    range_key: str = Query(default="30d", alias="range"),
    start_date: str | None = Query(default=None, alias="startDate"),
    end_date: str | None = Query(default=None, alias="endDate"),
    exclude_demo: bool = Query(default=False, alias="excludeDemo"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DashboardSummaryRead:
    return dashboard_service.get_dashboard_summary(
        db,
        range_key=range_key,
        start_date=start_date,
        end_date=end_date,
        exclude_demo=exclude_demo,
        include_profit=current_user.role == "admin",
    )


@router.get("/revenue", response_model=list[RevenueTrendPointRead])
def get_revenue(
    range_key: str = Query(default="30d", alias="range"),
    start_date: str | None = Query(default=None, alias="startDate"),
    end_date: str | None = Query(default=None, alias="endDate"),
    exclude_demo: bool = Query(default=False, alias="excludeDemo"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[RevenueTrendPointRead]:
    return dashboard_service.get_revenue_trend(
        db,
        range_key=range_key,
        start_date=start_date,
        end_date=end_date,
        exclude_demo=exclude_demo,
        include_profit=current_user.role == "admin",
    )


@router.get("/categories", response_model=list[CategorySalesPointRead])
def get_categories(
    range_key: str = Query(default="30d", alias="range"),
    start_date: str | None = Query(default=None, alias="startDate"),
    end_date: str | None = Query(default=None, alias="endDate"),
    exclude_demo: bool = Query(default=False, alias="excludeDemo"),
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[CategorySalesPointRead]:
    return dashboard_service.get_category_sales(
        db,
        range_key=range_key,
        start_date=start_date,
        end_date=end_date,
        exclude_demo=exclude_demo,
    )


@router.get("/top-products", response_model=list[TopProductPointRead])
def get_top_products(
    range_key: str = Query(default="30d", alias="range"),
    limit: int = Query(default=5, ge=1, le=20),
    start_date: str | None = Query(default=None, alias="startDate"),
    end_date: str | None = Query(default=None, alias="endDate"),
    exclude_demo: bool = Query(default=False, alias="excludeDemo"),
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[TopProductPointRead]:
    return dashboard_service.get_top_products(
        db,
        range_key=range_key,
        limit=limit,
        start_date=start_date,
        end_date=end_date,
        exclude_demo=exclude_demo,
    )

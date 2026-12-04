from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.auth import get_current_user
from app.models.user import User
from app.schemas.insights import BusinessInsightsRead
from app.services import insights_service

router = APIRouter(prefix="/api/insights", tags=["Business Insights"])


@router.get("", response_model=BusinessInsightsRead)
def get_insights(
    range_key: str = Query(default="30d", alias="range"),
    exclude_demo: bool = Query(default=True, alias="excludeDemo"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BusinessInsightsRead:
    return insights_service.get_business_insights(
        db,
        range_key=range_key,
        exclude_demo=exclude_demo,
        include_profit=current_user.role == "admin",
    )

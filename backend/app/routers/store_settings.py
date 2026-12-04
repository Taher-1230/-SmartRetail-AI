from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.auth import get_current_user, require_admin_claims
from app.models.user import User
from app.schemas.store_setting import StoreSettingRead, StoreSettingUpdateRequest
from app.services import store_setting_service
from app.utils.security import TokenClaims

router = APIRouter(prefix="/api/store-settings", tags=["Store Settings"])


@router.get("", response_model=StoreSettingRead)
def get_store_settings(
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StoreSettingRead:
    row = store_setting_service.get_or_create_store_setting(db)
    return store_setting_service.to_store_setting_read(row)


@router.put("", response_model=StoreSettingRead)
def update_store_settings(
    payload: StoreSettingUpdateRequest,
    claims: TokenClaims = Depends(require_admin_claims),
    db: Session = Depends(get_db),
) -> StoreSettingRead:
    return store_setting_service.update_store_setting(db, payload, claims=claims)

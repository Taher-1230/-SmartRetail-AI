from dataclasses import replace

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.routers.auth import _set_session_cookie
from app.schemas.setup_backup import SetupCompleteRequest, SetupCompleteResponse
from app.services import setup_service
from app.utils.errors import ApiError

router = APIRouter(prefix="/api/setup", tags=["Setup"])


def _require_offline_store_setup() -> None:
    settings = get_settings()
    if not settings.uses_managed_desktop_database or settings.active_env != "production":
        raise ApiError(
            404,
            "First-time setup is available in the offline Real Store workspace.",
            "SETUP_UNAVAILABLE",
        )


@router.post(
    "/complete",
    response_model=SetupCompleteResponse,
    status_code=201,
    dependencies=[Depends(_require_offline_store_setup)],
)
def complete_setup(
    payload: SetupCompleteRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> SetupCompleteResponse:
    """Atomically initialize shop configuration and first admin account (desktop launch-token gated)."""
    result, admin_user = setup_service.complete_first_time_setup(db, payload)
    boot = getattr(request.app.state, "bootstrap_status", None)
    if boot is not None:
        request.app.state.bootstrap_status = replace(
            boot, database_status="ready", setup_completed=True, has_admin=True
        )
    _set_session_cookie(response, admin_user)
    return result

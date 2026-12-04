from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.database import get_db
from app.routers.auth import _set_session_cookie
from app.schemas.setup_backup import SetupCompleteRequest, SetupCompleteResponse
from app.services import setup_service

router = APIRouter(prefix="/api/setup", tags=["Setup"])


@router.post("/complete", response_model=SetupCompleteResponse, status_code=201)
def complete_setup(
    payload: SetupCompleteRequest,
    response: Response,
    db: Session = Depends(get_db),
) -> SetupCompleteResponse:
    """Atomically initialize shop configuration and first admin account (desktop launch-token gated)."""
    result, admin_user = setup_service.complete_first_time_setup(db, payload)
    _set_session_cookie(response, admin_user)
    return result

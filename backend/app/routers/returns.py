from fastapi import APIRouter, Depends, Header, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.auth import get_current_user, require_admin_claims
from app.models.user import User
from app.schemas.sales_return import (
    ReturnableSaleLookupRead,
    SalesReturnCreateRequest,
    SalesReturnRead,
)
from app.services import return_service
from app.utils.security import TokenClaims

router = APIRouter(prefix="/api/returns", tags=["Sales Returns"])


@router.get("", response_model=list[SalesReturnRead])
def list_returns(
    exclude_demo: bool = Query(default=False, alias="excludeDemo"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[SalesReturnRead]:
    return return_service.list_returns(
        db,
        exclude_demo=exclude_demo,
        include_profit=current_user.role == "admin",
    )


@router.get("/by-invoice/{invoice_number}", response_model=ReturnableSaleLookupRead)
def lookup_sale_by_invoice(
    invoice_number: str,
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReturnableSaleLookupRead:
    return return_service.lookup_sale_for_return(db, invoice_number)


@router.post("", response_model=SalesReturnRead, status_code=status.HTTP_201_CREATED)
def create_return(
    payload: SalesReturnCreateRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    claims: TokenClaims = Depends(require_admin_claims),
    db: Session = Depends(get_db),
) -> SalesReturnRead:
    return return_service.create_sales_return(
        db,
        payload,
        claims=claims,
        header_idempotency_key=idempotency_key,
    )

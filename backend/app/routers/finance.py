from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db, run_in_write_transaction
from app.dependencies.auth import get_current_claims, get_current_user, require_admin, require_admin_claims, revalidate_actor
from app.models.operations import CashSession
from app.models.user import User
from app.schemas.finance import (
    CollectionInput, CustomerCreate, CustomerRead, CustomerStatement, CustomerUpdate, FinancialSettingsWrite, PaymentRead, RefundInput,
    LegacyReconciliationRead, LegacyReconciliationWrite,
)
from app.schemas.purchase import SupplierPaymentRequest, SupplierStatement
from app.services import customer_service, customer_statement_service, journal_service, legacy_finance_service
from app.services import payable_service, purchase_service, receivable_service
from app.utils.errors import ApiError
from app.utils.security import TokenClaims

router = APIRouter(prefix="/api", tags=["Business"])
RequestKey = Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=128)]


@router.get("/customers", response_model=list[CustomerRead])
def search_customers(
    q: Annotated[str, Query(max_length=150)] = "",
    include_inactive: Annotated[bool, Query(alias="includeInactive")] = False,
    limit: Annotated[int, Query(ge=1, le=100)] = 40,
    offset: Annotated[int, Query(ge=0)] = 0,
    actor: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[CustomerRead]:
    return customer_service.search_customers(db, actor, query=q, include_inactive=include_inactive, limit=limit, offset=offset)


@router.get("/customers/{customer_id}", response_model=CustomerRead)
def get_customer(
    customer_id: UUID, actor: User = Depends(get_current_user), db: Session = Depends(get_db),
) -> CustomerRead:
    customer = customer_service.get_customer(db, customer_id, active_only=actor.role != "admin")
    return customer_service.customer_read(customer, actor, journal_service.get_financial_settings(db))


@router.post("/customers", response_model=CustomerRead, status_code=201)
def create_customer(
    payload: CustomerCreate, claims: TokenClaims = Depends(get_current_claims), db: Session = Depends(get_db),
) -> CustomerRead:
    return customer_service.create_customer(db, payload, claims=claims)


@router.put("/customers/{customer_id}", response_model=CustomerRead)
def update_customer(
    customer_id: UUID, payload: CustomerUpdate,
    claims: TokenClaims = Depends(require_admin_claims), db: Session = Depends(get_db),
) -> CustomerRead:
    return customer_service.update_customer(db, customer_id, payload, claims=claims)


@router.get("/finance/settings", response_model=FinancialSettingsWrite)
def get_settings(_actor: User = Depends(require_admin), db: Session = Depends(get_db)) -> FinancialSettingsWrite:
    return FinancialSettingsWrite.model_validate(journal_service.get_financial_settings(db))


@router.put("/finance/settings", response_model=FinancialSettingsWrite)
def update_settings(
    payload: FinancialSettingsWrite,
    claims: TokenClaims = Depends(require_admin_claims), db: Session = Depends(get_db),
) -> FinancialSettingsWrite:
    def update(tx: Session) -> FinancialSettingsWrite:
        settings = journal_service.get_financial_settings(tx, lock=True)
        actor = revalidate_actor(tx, claims=claims, require_admin=True)
        changes = payload.model_dump(exclude_unset=True)
        if changes.get("cash_tracking_enabled") is False and tx.scalar(select(CashSession.id).where(CashSession.open_key == 1)):
            raise ApiError(409, "Close the current register before disabling cash tracking.", "REGISTER_ALREADY_OPEN")
        for field, value in changes.items():
            setattr(settings, field, value)
        if "default_credit_policy" in changes and changes["default_credit_policy"] != "FIXED_LIMIT":
            settings.default_credit_limit = None
        settings.updated_by_id = actor.id
        return FinancialSettingsWrite.model_validate(settings)

    return run_in_write_transaction(db, update)


@router.get("/finance/reconciliation", response_model=list[LegacyReconciliationRead])
def reconciliation_history(
    customer_id: Annotated[UUID | None, Query(alias="customerId")] = None,
    purchase_id: Annotated[UUID | None, Query(alias="purchaseId")] = None,
    _actor: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[LegacyReconciliationRead]:
    return legacy_finance_service.history(db, customer_id, purchase_id)


@router.post("/finance/reconciliation", response_model=LegacyReconciliationRead, status_code=201)
def record_reconciliation(
    payload: LegacyReconciliationWrite, request_key: RequestKey,
    claims: TokenClaims = Depends(require_admin_claims), db: Session = Depends(get_db),
) -> LegacyReconciliationRead:
    return legacy_finance_service.record_reconciliation(db, payload, request_key, claims=claims)


@router.get("/customers/{customer_id}/statement", response_model=CustomerStatement)
def get_customer_statement(
    customer_id: UUID, start: date | None = None, end: date | None = None,
    actor: User = Depends(get_current_user), db: Session = Depends(get_db),
) -> CustomerStatement:
    return customer_statement_service.customer_statement(db, actor, customer_id, start=start, end=end)


@router.post("/customers/{customer_id}/collections", response_model=PaymentRead, status_code=201)
def record_collection(
    customer_id: UUID, payload: CollectionInput, request_key: RequestKey,
    claims: TokenClaims = Depends(get_current_claims), db: Session = Depends(get_db),
) -> PaymentRead:
    return receivable_service.record_collection(db, customer_id, payload, request_key, claims=claims)


@router.post("/returns/{return_id}/refunds", response_model=PaymentRead, status_code=201)
def record_refund(
    return_id: UUID, payload: RefundInput, request_key: RequestKey,
    claims: TokenClaims = Depends(require_admin_claims), db: Session = Depends(get_db),
) -> PaymentRead:
    return receivable_service.record_refund(db, return_id, payload, request_key, claims=claims)


@router.get("/suppliers/{supplier_id}/statement", response_model=SupplierStatement)
def supplier_statement(
    supplier_id: UUID, _actor: User = Depends(require_admin), db: Session = Depends(get_db),
) -> SupplierStatement:
    return purchase_service.supplier_statement(db, supplier_id)


@router.post("/suppliers/{supplier_id}/payments", response_model=PaymentRead, status_code=201)
def record_supplier_payment(
    supplier_id: UUID, payload: SupplierPaymentRequest, request_key: RequestKey,
    claims: TokenClaims = Depends(require_admin_claims), db: Session = Depends(get_db),
) -> PaymentRead:
    return payable_service.record_supplier_payment(db, supplier_id, payload, request_key, claims=claims)

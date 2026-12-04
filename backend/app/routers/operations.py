from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.auth import get_current_claims, get_current_user, require_admin, require_admin_claims
from app.models.user import User
from app.routers.finance import RequestKey
from app.schemas.operations import (
    CashMovementInput, CashMovementRead, CashSessionRead, CloseRegister, ExpenseCategoryInput, ExpenseCategoryRead,
    ExpenseInput, ExpenseRead, FinancialReport, OpenRegister, RegisterOverview, ReverseExpense,
)
from app.services import cash_register_service, expense_service, financial_report_service
from app.utils.security import TokenClaims

router = APIRouter(prefix="/api", tags=["Financial operations"])


@router.get("/cash-register", response_model=RegisterOverview)
def cash_register(
    start: date | None = None, end: date | None = None,
    actor: User = Depends(get_current_user), db: Session = Depends(get_db),
) -> RegisterOverview:
    return cash_register_service.overview(db, actor, start, end)


@router.post("/cash-register/open", response_model=CashSessionRead, status_code=201)
def start_register(
    payload: OpenRegister, key: RequestKey,
    claims: TokenClaims = Depends(get_current_claims), db: Session = Depends(get_db),
) -> CashSessionRead:
    return cash_register_service.start_session(db, payload, key, claims=claims)


@router.post("/cash-register/close", response_model=CashSessionRead)
def close_register(
    payload: CloseRegister, key: RequestKey,
    claims: TokenClaims = Depends(get_current_claims), db: Session = Depends(get_db),
) -> CashSessionRead:
    return cash_register_service.close_session(db, payload, key, claims=claims)


@router.post("/cash-register/movements", response_model=CashMovementRead, status_code=201)
def record_cash_movement(
    payload: CashMovementInput, key: RequestKey,
    claims: TokenClaims = Depends(get_current_claims), db: Session = Depends(get_db),
) -> CashMovementRead:
    return cash_register_service.record_movement(db, payload, key, claims=claims)


@router.get("/expense-categories", response_model=list[ExpenseCategoryRead])
def list_expense_categories(
    actor: User = Depends(get_current_user), db: Session = Depends(get_db),
) -> list[ExpenseCategoryRead]:
    return expense_service.expense_categories(db, actor)


@router.post("/expense-categories", response_model=ExpenseCategoryRead, status_code=201)
def add_expense_category(
    payload: ExpenseCategoryInput, key: RequestKey,
    claims: TokenClaims = Depends(require_admin_claims), db: Session = Depends(get_db),
) -> ExpenseCategoryRead:
    return expense_service.add_category(db, payload, key, claims=claims)


@router.get("/expenses", response_model=list[ExpenseRead])
def get_expenses(
    start: date | None = None, end: date | None = None,
    category_id: Annotated[UUID | None, Query(alias="categoryId")] = None,
    actor: User = Depends(get_current_user), db: Session = Depends(get_db),
) -> list[ExpenseRead]:
    return expense_service.list_expenses(db, actor, start, end, category_id)


@router.post("/expenses", response_model=ExpenseRead, status_code=201)
def record_expense(
    payload: ExpenseInput, key: RequestKey,
    claims: TokenClaims = Depends(get_current_claims), db: Session = Depends(get_db),
) -> ExpenseRead:
    return expense_service.record_expense(db, payload, key, claims=claims)


@router.post("/expenses/{expense_id}/reversals", response_model=ExpenseRead, status_code=201)
def reverse_expense(
    expense_id: UUID, payload: ReverseExpense, key: RequestKey,
    claims: TokenClaims = Depends(require_admin_claims), db: Session = Depends(get_db),
) -> ExpenseRead:
    return expense_service.reverse_expense(db, expense_id, payload, key, claims=claims)


@router.get("/finance/report", response_model=FinancialReport)
def financial_report(
    start: date | None = None, end: date | None = None,
    _admin: User = Depends(require_admin), db: Session = Depends(get_db),
) -> FinancialReport:
    return financial_report_service.report(db, start, end)

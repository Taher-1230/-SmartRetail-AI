from datetime import date
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.finance import FinancialSettings, JournalEntry
from app.models.operations import Expense, ExpenseCategory
from app.models.user import User
from app.schemas.operations import ExpenseCategoryInput, ExpenseCategoryRead, ExpenseInput, ExpenseRead, ReverseExpense
from app.services.counter_service import next_dated_document_ref
from app.services.journal_service import Posting, TENDER_ACCOUNTS, get_financial_settings, post_journal, reverse_journal, run_financial_write
from app.utils.business_time import BUSINESS_ZONE, business_date, utc_now
from app.utils.errors import ApiError
from app.utils.security import TokenClaims


def authorize_expenses(actor: User, settings: FinancialSettings) -> None:
    if actor.role != "admin" and not settings.employee_expenses:
        raise ApiError(403, "Expense access is restricted.", "FORBIDDEN")


def expense_categories(db: Session, actor: User) -> list[ExpenseCategoryRead]:
    authorize_expenses(actor, get_financial_settings(db))
    return [ExpenseCategoryRead.model_validate(category) for category in db.scalars(
        select(ExpenseCategory).order_by(ExpenseCategory.name)
    )]


def add_category(db: Session, payload: ExpenseCategoryInput, key: str, *, claims: TokenClaims) -> ExpenseCategoryRead:
    def create(tx: Session, _actor: User, _settings: FinancialSettings) -> UUID:
        normalized = payload.name.casefold()
        if tx.scalar(select(ExpenseCategory.id).where(ExpenseCategory.normalized_name == normalized)):
            raise ApiError(409, "This expense category already exists.", "DUPLICATE_EXPENSE_CATEGORY")
        category = ExpenseCategory(id=uuid4(), name=payload.name, normalized_name=normalized)
        tx.add(category)
        return category.id

    category_id = run_financial_write(db, "EXPENSE_CATEGORY", key, payload, create, claims=claims, require_admin=True)
    return ExpenseCategoryRead.model_validate(db.get(ExpenseCategory, category_id))


def list_expenses(
    db: Session, actor: User, start: date | None, end: date | None, category_id: UUID | None,
) -> list[ExpenseRead]:
    authorize_expenses(actor, get_financial_settings(db))
    if start and end and start > end:
        raise ApiError(422, "The start date must be on or before the end date.", "INVALID_DATE_RANGE")
    stmt = select(Expense).join(JournalEntry, Expense.journal_entry_id == JournalEntry.id).where(
        JournalEntry.is_demo.is_(get_settings().active_env == "demo"),
    )
    if start:
        stmt = stmt.where(Expense.effective_date >= start)
    if end:
        stmt = stmt.where(Expense.effective_date <= end)
    if category_id:
        stmt = stmt.where(Expense.category_id == category_id)
    return [ExpenseRead.model_validate(row) for row in db.scalars(stmt.order_by(
        Expense.effective_date.desc(), Expense.recorded_at.desc(), Expense.reference,
    ))]


def _append_expense(
    db: Session, actor: User, expense_id: UUID, journal_id: UUID, data: dict, reverses_id: UUID | None = None,
) -> UUID:
    db.add(Expense(
        **data, id=expense_id, reference=next_dated_document_ref(
            db, prefix="EXP", column_attr=Expense.reference, model_cls=Expense, now=utc_now().astimezone(BUSINESS_ZONE),
        ), journal_entry_id=journal_id, recorded_by_id=actor.id, reverses_id=reverses_id,
    ))
    return expense_id


def record_expense(db: Session, payload: ExpenseInput, key: str, *, claims: TokenClaims) -> ExpenseRead:
    def record(tx: Session, actor: User, _settings: FinancialSettings) -> UUID:
        if payload.effective_date > business_date():
            raise ApiError(422, "An expense cannot be dated in the future.", "INVALID_EXPENSE_DATE")
        if tx.get(ExpenseCategory, payload.category_id) is None:
            raise ApiError(404, "Expense category not found.", "EXPENSE_CATEGORY_NOT_FOUND")
        expense_id = uuid4()
        account = "OPERATING_EXPENSE" if payload.kind == "OPERATING" else "CAPITAL_EXPENSE"
        entry = post_journal(
            tx, source_type="EXPENSE", source_id=expense_id, event_type="EXPENSE_RECORDED",
            actor=actor, effective_date=payload.effective_date, note=payload.description,
            postings=[Posting(account, TENDER_ACCOUNTS[payload.method], payload.amount)],
        )
        return _append_expense(tx, actor, expense_id, entry, payload.model_dump())

    expense_id = run_financial_write(db, "EXPENSE_RECORD", key, payload, record, claims=claims, authorize=authorize_expenses)
    return ExpenseRead.model_validate(db.get(Expense, expense_id))


def reverse_expense(db: Session, expense_id: UUID, payload: ReverseExpense, key: str, *, claims: TokenClaims) -> ExpenseRead:
    def reverse(tx: Session, actor: User, _settings: FinancialSettings) -> UUID:
        expense = tx.get(Expense, expense_id)
        if expense is None:
            raise ApiError(404, "Expense not found.", "EXPENSE_NOT_FOUND")
        if expense.reverses_id or tx.scalar(select(Expense.id).where(Expense.reverses_id == expense_id)):
            raise ApiError(409, "This expense already has a reversal.", "EXPENSE_ALREADY_REVERSED")
        original = tx.get(JournalEntry, expense.journal_entry_id)
        assert original is not None
        new_id, today = uuid4(), business_date()
        entry = reverse_journal(
            tx, original, actor=actor, source_id=new_id, event_type="EXPENSE_REVERSED",
            effective_date=today, note=payload.reason,
        )
        return _append_expense(tx, actor, new_id, entry, {
            "category_id": expense.category_id, "amount": expense.amount, "kind": expense.kind,
            "method": expense.method, "payee": expense.payee, "description": payload.reason,
            "effective_date": today,
        }, reverses_id=expense.id)

    result = run_financial_write(
        db, "EXPENSE_REVERSE", key, payload.model_copy(update={"expense_id": expense_id}),
        reverse, claims=claims, require_admin=True,
    )
    return ExpenseRead.model_validate(db.get(Expense, result))

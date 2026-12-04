from datetime import date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Integer, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.utils.business_time import utc_now
from app.utils.money import ExactMoney


class CashSession(Base):
    __tablename__ = "cash_sessions"
    __table_args__ = (
        CheckConstraint("opening_balance >= 0", name="ck_cash_opening_balance"),
        CheckConstraint(
            "(closed_at IS NULL AND open_key IS NOT NULL AND open_key = 1 AND closed_by_id IS NULL AND expected_cash IS NULL AND actual_cash IS NULL)"
            " OR (closed_at IS NOT NULL AND open_key IS NULL AND closed_by_id IS NOT NULL AND expected_cash IS NOT NULL"
            " AND actual_cash IS NOT NULL AND actual_cash >= 0)",
            name="ck_cash_session_lifecycle",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(), primary_key=True, default=uuid4)
    open_key: Mapped[int | None] = mapped_column(Integer, unique=True)
    business_date: Mapped[date] = mapped_column(Date, index=True)
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    opened_by_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    opening_balance: Mapped[Decimal] = mapped_column(ExactMoney())
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_by_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    expected_cash: Mapped[Decimal | None] = mapped_column(ExactMoney())
    actual_cash: Mapped[Decimal | None] = mapped_column(ExactMoney())
    closing_note: Mapped[str] = mapped_column(String(500), default="")


class ExpenseCategory(Base):
    __tablename__ = "expense_categories"

    id: Mapped[UUID] = mapped_column(Uuid(), primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(100))
    normalized_name: Mapped[str] = mapped_column(String(200), unique=True)


class Expense(Base):
    __tablename__ = "expenses"
    __table_args__ = (
        CheckConstraint("amount > 0 AND CAST(amount AS TEXT) <> 'NaN'", name="ck_expense_amount"),
        CheckConstraint("kind IN ('OPERATING', 'CAPITAL')", name="ck_expense_kind"),
        CheckConstraint("method IN ('Cash', 'UPI', 'Card', 'BankTransfer')", name="ck_expense_method"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(), primary_key=True)
    reference: Mapped[str] = mapped_column(String(40), unique=True)
    category_id: Mapped[UUID] = mapped_column(ForeignKey("expense_categories.id", ondelete="RESTRICT"), index=True)
    kind: Mapped[str] = mapped_column(String(12))
    amount: Mapped[Decimal] = mapped_column(ExactMoney())
    effective_date: Mapped[date] = mapped_column(Date, index=True)
    method: Mapped[str] = mapped_column(String(16))
    payee: Mapped[str] = mapped_column(String(150), default="")
    description: Mapped[str] = mapped_column(String(500))
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    recorded_by_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    journal_entry_id: Mapped[UUID] = mapped_column(ForeignKey("journal_entries.id", ondelete="RESTRICT"), unique=True)
    reverses_id: Mapped[UUID | None] = mapped_column(ForeignKey("expenses.id", ondelete="RESTRICT"), unique=True)

    category = relationship("ExpenseCategory", lazy="joined")

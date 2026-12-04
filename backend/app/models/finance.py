"""Source-linked, append-only operational finance records."""

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import Boolean, CheckConstraint, Date, DateTime, ForeignKey, Index, Integer, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.utils.business_time import utc_now
from app.utils.money import ExactMoney

CREDIT_POLICIES = ("DISABLED", "UNLIMITED", "FIXED_LIMIT", "ADMIN_APPROVAL")
TENDERS = ("Cash", "UPI", "Card", "BankTransfer")
ACCOUNTS = (
    "CASH", "UPI", "CARD", "BANK", "RECEIVABLE", "PAYABLE", "REVENUE", "SALES_TAX",
    "INVENTORY", "PURCHASE_TAX", "COGS", "REFUND_DUE", "ADVANCES",
    "OPERATING_EXPENSE", "CAPITAL_EXPENSE", "OWNER_EQUITY", "OPENING_BALANCE",
    "CASH_TRANSFER", "COST_ROUNDING",
)


def credit_policy_check(policy: str, limit: str) -> str:
    return (
        f"{policy} IN {CREDIT_POLICIES} AND "
        f"(({policy} = 'FIXED_LIMIT' AND {limit} IS NOT NULL AND {limit} > 0) OR "
        f"({policy} <> 'FIXED_LIMIT' AND {limit} IS NULL))"
    )


class FinancialSettings(Base):
    __tablename__ = "financial_settings"
    __table_args__ = (
        CheckConstraint("id = 1", name="ck_financial_settings_singleton"),
        CheckConstraint(credit_policy_check("default_credit_policy", "default_credit_limit"), name="ck_default_credit_policy"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    default_credit_policy: Mapped[str] = mapped_column(String(16), default="DISABLED", nullable=False)
    default_credit_limit: Mapped[Decimal | None] = mapped_column(ExactMoney())
    warn_duplicate_phone: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    employee_credit_sales: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    employee_collections: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    cash_tracking_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    employee_cash_register: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    employee_expenses: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    employee_discount_limit_percent: Mapped[Decimal] = mapped_column(ExactMoney(), default=Decimal('50.00'), nullable=False)
    updated_by_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))


class Customer(Base):
    __tablename__ = "customers"
    __table_args__ = (
        CheckConstraint("customer_type IN ('RETAIL', 'WHOLESALE')", name="ck_customer_type"),
        CheckConstraint(credit_policy_check("credit_policy", "credit_limit"), name="ck_customer_credit_policy"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(), primary_key=True, default=uuid4)
    reference: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(150), index=True, nullable=False)
    phone: Mapped[str] = mapped_column(String(20), index=True, nullable=False)
    alternate_phone: Mapped[str | None] = mapped_column(String(20), index=True)
    email: Mapped[str | None] = mapped_column(String(255))
    address: Mapped[str] = mapped_column(String(400), default="", nullable=False)
    gstin: Mapped[str | None] = mapped_column(String(15))
    notes: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    customer_type: Mapped[str] = mapped_column(String(12), default="RETAIL", nullable=False)
    credit_policy: Mapped[str] = mapped_column(String(16), default="DISABLED", nullable=False)
    credit_limit: Mapped[Decimal | None] = mapped_column(ExactMoney())
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class JournalEntry(Base):
    __tablename__ = "journal_entries"
    __table_args__ = (
        UniqueConstraint("source_type", "source_id", "event_type", name="uq_journal_source_event"),
        Index("ix_journal_date_event", "effective_date", "event_type"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(), primary_key=True)
    source_type: Mapped[str] = mapped_column(String(32), nullable=False)
    source_id: Mapped[UUID] = mapped_column(Uuid(), nullable=False)
    event_type: Mapped[str] = mapped_column(String(36), nullable=False)
    effective_date: Mapped[date] = mapped_column(Date, nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    customer_id: Mapped[UUID | None] = mapped_column(ForeignKey("customers.id", ondelete="RESTRICT"), index=True)
    supplier_id: Mapped[UUID | None] = mapped_column(ForeignKey("suppliers.id", ondelete="RESTRICT"), index=True)
    reverses_id: Mapped[UUID | None] = mapped_column(ForeignKey("journal_entries.id", ondelete="RESTRICT"), unique=True)
    cash_session_id: Mapped[UUID | None] = mapped_column(ForeignKey("cash_sessions.id", ondelete="RESTRICT"), index=True)
    adjusts_session_id: Mapped[UUID | None] = mapped_column(ForeignKey("cash_sessions.id", ondelete="RESTRICT"), index=True)
    note: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class JournalPosting(Base):
    """One amount belongs to both sides of each posting, so a row cannot be unbalanced."""

    __tablename__ = "journal_postings"
    __table_args__ = (
        CheckConstraint("position > 0 AND amount > 0 AND CAST(amount AS TEXT) <> 'NaN'", name="ck_journal_amount_position"),
        CheckConstraint(
            f"debit_account IN {ACCOUNTS} AND credit_account IN {ACCOUNTS} AND debit_account <> credit_account",
            name="ck_journal_accounts",
        ),
    )

    entry_id: Mapped[UUID] = mapped_column(
        ForeignKey("journal_entries.id", ondelete="RESTRICT", deferrable=True, initially="DEFERRED"),
        primary_key=True,
    )
    position: Mapped[int] = mapped_column(Integer, primary_key=True)
    debit_account: Mapped[str] = mapped_column(String(24), nullable=False)
    credit_account: Mapped[str] = mapped_column(String(24), nullable=False)
    amount: Mapped[Decimal] = mapped_column(ExactMoney(), nullable=False)


class FinancialRequest(Base):
    __tablename__ = "financial_requests"
    __table_args__ = (UniqueConstraint("environment", "operation", "request_key", name="uq_financial_request"),)

    id: Mapped[UUID] = mapped_column(Uuid(), default=uuid4, primary_key=True)
    environment: Mapped[str] = mapped_column(String(16), nullable=False)
    operation: Mapped[str] = mapped_column(String(40), nullable=False)
    request_key: Mapped[str] = mapped_column(String(128), nullable=False)
    digest: Mapped[str] = mapped_column(String(64), nullable=False)
    result_id: Mapped[UUID] = mapped_column(Uuid(), nullable=False)


class LegacyReconciliation(Base):
    __tablename__ = "legacy_reconciliations"
    __table_args__ = (
        CheckConstraint(
            "(customer_id IS NOT NULL AND purchase_id IS NULL) OR (customer_id IS NULL AND purchase_id IS NOT NULL)",
            name="ck_reconciliation_target",
        ),
        CheckConstraint("outstanding >= 0 AND status IN ('PAID', 'PARTIAL', 'UNPAID', 'OPENING', 'REVERSED')",
                        name="ck_reconciliation_status"),
        UniqueConstraint("target_key", "revision", name="uq_reconciliation_revision"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(), default=uuid4, primary_key=True)
    target_key: Mapped[str] = mapped_column(String(52), nullable=False)
    revision: Mapped[int] = mapped_column(Integer, nullable=False)
    customer_id: Mapped[UUID | None] = mapped_column(ForeignKey("customers.id", ondelete="RESTRICT"), index=True)
    purchase_id: Mapped[UUID | None] = mapped_column(ForeignKey("purchases.id", ondelete="RESTRICT"), index=True)
    source_reference: Mapped[str] = mapped_column(String(120), nullable=False)
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    effective_date: Mapped[date] = mapped_column(Date, nullable=False)
    outstanding: Mapped[Decimal] = mapped_column(ExactMoney(), nullable=False)
    status: Mapped[str] = mapped_column(String(12), nullable=False)
    recorded_by_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    supersedes_id: Mapped[UUID | None] = mapped_column(ForeignKey("legacy_reconciliations.id", ondelete="RESTRICT"), unique=True)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class Payment(Base):
    __tablename__ = "payments"
    __table_args__ = (
        CheckConstraint(f"method IN {TENDERS}", name="ck_payment_method"),
        CheckConstraint("amount > 0 AND direction IN ('IN', 'OUT')", name="ck_payment_direction_amount"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(), default=uuid4, primary_key=True)
    reference: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    method: Mapped[str] = mapped_column(String(16), nullable=False)
    direction: Mapped[str] = mapped_column(String(3), nullable=False)
    purpose: Mapped[str] = mapped_column(String(32), nullable=False)
    amount: Mapped[Decimal] = mapped_column(ExactMoney(), nullable=False)
    cash_tendered: Mapped[Decimal | None] = mapped_column(ExactMoney())
    change_returned: Mapped[Decimal | None] = mapped_column(ExactMoney())
    customer_id: Mapped[UUID | None] = mapped_column(ForeignKey("customers.id", ondelete="RESTRICT"), index=True)
    supplier_id: Mapped[UUID | None] = mapped_column(ForeignKey("suppliers.id", ondelete="RESTRICT"), index=True)
    recorded_by_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    journal_entry_id: Mapped[UUID] = mapped_column(ForeignKey("journal_entries.id", ondelete="RESTRICT"), unique=True, nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    note: Mapped[str] = mapped_column(String(500), default="", nullable=False)

    allocations = relationship("PaymentAllocation", lazy="selectin")


class PaymentAllocation(Base):
    __tablename__ = "payment_allocations"
    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_payment_allocation_amount"),
        CheckConstraint(
            "(CASE WHEN sale_id IS NULL THEN 0 ELSE 1 END + CASE WHEN purchase_id IS NULL THEN 0 ELSE 1 END + "
            "CASE WHEN return_id IS NULL THEN 0 ELSE 1 END + CASE WHEN reconciliation_id IS NULL THEN 0 ELSE 1 END) = 1",
            name="ck_payment_allocation_target",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(), default=uuid4, primary_key=True)
    payment_id: Mapped[UUID] = mapped_column(ForeignKey("payments.id", ondelete="RESTRICT"), index=True, nullable=False)
    sale_id: Mapped[UUID | None] = mapped_column(ForeignKey("sales.id", ondelete="RESTRICT"), index=True)
    purchase_id: Mapped[UUID | None] = mapped_column(ForeignKey("purchases.id", ondelete="RESTRICT"), index=True)
    return_id: Mapped[UUID | None] = mapped_column(ForeignKey("sales_returns.id", ondelete="RESTRICT"), index=True)
    reconciliation_id: Mapped[UUID | None] = mapped_column(ForeignKey("legacy_reconciliations.id", ondelete="RESTRICT"), index=True)
    amount: Mapped[Decimal] = mapped_column(ExactMoney(), nullable=False)

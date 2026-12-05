from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import StringConstraints

from app.schemas.common import CamelModel
from app.schemas.finance import Amount, Note, PositiveAmount, RequiredNote, TenderMethod

CashMovementKind = Literal["DEPOSIT", "WITHDRAWAL", "OWNER_CONTRIBUTION", "OWNER_WITHDRAWAL", "CORRECTION_IN", "CORRECTION_OUT"]


class OpenRegister(CamelModel):
    opening_balance: Amount


class CloseRegister(CamelModel):
    session_id: UUID
    actual_cash: Amount
    note: Note = ""


class CashMovementInput(CamelModel):
    kind: CashMovementKind
    amount: PositiveAmount
    note: RequiredNote
    adjusts_session_id: UUID | None = None


class CashMovementRead(CamelModel):
    id: UUID
    event_type: str
    effective_date: date
    recorded_at: datetime
    amount: Decimal
    direction: Literal["IN", "OUT"]
    actor_id: UUID
    note: str
    adjusts_session_id: UUID | None


class CashSessionRead(CamelModel):
    id: UUID
    business_date: date
    opened_at: datetime
    opened_by_id: UUID
    opened_by_name: str
    opening_balance: Decimal
    expected_cash: Decimal
    closed_at: datetime | None
    closed_by_id: UUID | None
    closed_by_name: str | None
    actual_cash: Decimal | None
    variance: Decimal | None
    closing_note: str
    movements: list[CashMovementRead]


class RegisterOverview(CamelModel):
    enabled: bool
    active: CashSessionRead | None
    history: list[CashSessionRead]


class ExpenseCategoryInput(CamelModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class ExpenseCategoryRead(ExpenseCategoryInput):
    id: UUID


class ExpenseInput(CamelModel):
    category_id: UUID
    kind: Literal["OPERATING", "CAPITAL"] = "OPERATING"
    amount: PositiveAmount
    method: TenderMethod
    effective_date: date
    payee: Annotated[str, StringConstraints(strip_whitespace=True, max_length=150)] = ""
    description: RequiredNote


class ExpenseRead(ExpenseInput):
    id: UUID
    reference: str
    category: ExpenseCategoryRead
    recorded_at: datetime
    recorded_by_id: UUID
    reverses_id: UUID | None


class ReverseExpense(CamelModel):
    expense_id: UUID | None = None
    reason: RequiredNote


class TenderFlow(CamelModel):
    method: TenderMethod
    received: Decimal
    paid: Decimal


class ExpenseCategoryTotal(ExpenseCategoryInput):
    amount: Decimal


class SalesSegment(CamelModel):
    customer_type: Literal["RETAIL", "WHOLESALE"]
    revenue: Decimal


class DeliveryReportRow(CamelModel):
    id: UUID
    reference: str
    delivery_date: date
    status: Literal["CONFIRMED", "READY"]
    customer: str


class FinancialReport(CamelModel):
    start: date
    end: date
    revenue: Decimal
    cost_of_goods_sold: Decimal
    gross_profit: Decimal
    operating_expenses: Decimal
    estimated_operating_profit: Decimal
    capital_expenses: Decimal
    sales_tax: Decimal
    purchase_tax: Decimal
    receivables: Decimal
    payables: Decimal
    refund_payable: Decimal
    customer_advances: Decimal
    inventory_units: int
    inventory_valuation: Decimal
    cash_tracking_enabled: bool
    expected_physical_cash: Decimal | None
    journal_debits: Decimal
    journal_credits: Decimal
    historical_sales_count: int
    unreconciled_purchases: int
    tenders: list[TenderFlow]
    expense_categories: list[ExpenseCategoryTotal]
    receivable_aging: dict[str, Decimal]
    payable_aging: dict[str, Decimal]
    sales_segments: list[SalesSegment]
    upcoming_deliveries: list[DeliveryReportRow]

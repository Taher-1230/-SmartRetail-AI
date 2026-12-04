from datetime import date, datetime
from decimal import Decimal
import re
from typing import Annotated, Literal
from uuid import UUID

from pydantic import EmailStr, Field, StringConstraints, field_validator, model_validator

from app.schemas.common import CamelModel
from app.schemas.supplier import GSTIN_PATTERN
from app.utils.money import MAX_MONEY_ABS

CreditPolicy = Literal["DISABLED", "UNLIMITED", "FIXED_LIMIT", "ADMIN_APPROVAL"]
CustomerType = Literal["RETAIL", "WHOLESALE"]
TenderMethod = Literal["Cash", "UPI", "Card", "BankTransfer"]
SaleTenderLabel = Literal["Cash", "UPI", "Card", "BankTransfer", "Split", "Credit"]
RefundTenderLabel = Literal["Cash", "UPI", "Card", "BankTransfer", "Split", "Pending", "Receivable"]
Amount = Annotated[Decimal, Field(ge=0, le=MAX_MONEY_ABS, decimal_places=2)]
PositiveAmount = Annotated[Decimal, Field(gt=0, le=MAX_MONEY_ABS, decimal_places=2)]
Note = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]
RequiredNote = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)]
Reference = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


def validate_credit_policy(policy: CreditPolicy, limit: Decimal | None) -> None:
    if (policy == "FIXED_LIMIT") != (limit is not None):
        raise ValueError("A positive credit limit is required only for the fixed limit policy.")


class TenderInput(CamelModel):
    method: TenderMethod
    amount: PositiveAmount
    cash_tendered: Amount | None = None

    @model_validator(mode="after")
    def validate_cash_tendered(self) -> "TenderInput":
        if self.cash_tendered is not None and (self.method != "Cash" or self.cash_tendered < self.amount):
            raise ValueError("Cash received must cover the cash payment.")
        return self


class FinancialSettingsWrite(CamelModel):
    default_credit_policy: CreditPolicy = "DISABLED"
    default_credit_limit: PositiveAmount | None = None
    warn_duplicate_phone: bool = True
    employee_credit_sales: bool = False
    employee_collections: bool = False
    cash_tracking_enabled: bool = False
    employee_cash_register: bool = False
    employee_expenses: bool = False
    employee_discount_limit_percent: Decimal = Field(default=Decimal('50.00'), ge=0, le=100, decimal_places=2)

    @model_validator(mode="after")
    def check_limit(self) -> "FinancialSettingsWrite":
        validate_credit_policy(self.default_credit_policy, self.default_credit_limit)
        return self


class CustomerProfile(CamelModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)]
    phone: str = Field(max_length=32)
    alternate_phone: str | None = Field(default=None, max_length=32)
    email: EmailStr | None = None
    address: Annotated[str, StringConstraints(strip_whitespace=True, max_length=400)] = ""
    gstin: str | None = Field(default=None, max_length=20)
    notes: Note = ""
    customer_type: CustomerType = "RETAIL"

    @field_validator("phone", "alternate_phone")
    @classmethod
    def validate_phone(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not re.fullmatch(r"\+?[0-9 ()-]+", value):
            raise ValueError("Enter a valid phone number.")
        digits = re.sub(r"[^0-9]", "", value)
        if len(digits) == 12 and digits.startswith("91"):
            return digits[2:]
        if not 7 <= len(digits) <= 15:
            raise ValueError("Phone numbers must contain between 7 and 15 digits.")
        return f"+{digits}" if value.startswith("+") else digits

    @field_validator("gstin")
    @classmethod
    def validate_gstin(cls, value: str | None) -> str | None:
        if not value or not value.strip():
            return None
        gstin = value.strip().upper()
        if not GSTIN_PATTERN.fullmatch(gstin):
            raise ValueError("Enter a valid 15-character GSTIN or leave it blank.")
        return gstin


class CustomerCreate(CustomerProfile):
    credit_policy: CreditPolicy | None = None
    credit_limit: PositiveAmount | None = None

    @model_validator(mode="after")
    def check_limit(self) -> "CustomerCreate":
        if self.credit_policy is None and self.credit_limit is None:
            return self
        validate_credit_policy(self.credit_policy or "DISABLED", self.credit_limit)
        return self


class CustomerUpdate(CustomerProfile):
    credit_policy: CreditPolicy
    credit_limit: PositiveAmount | None = None
    is_active: bool = True

    @model_validator(mode="after")
    def check_limit(self) -> "CustomerUpdate":
        validate_credit_policy(self.credit_policy, self.credit_limit)
        return self


class CustomerRead(CustomerProfile):
    id: UUID
    reference: str
    credit_policy: CreditPolicy | None = None
    credit_limit: PositiveAmount | None = None
    is_active: bool
    created_at: datetime
    updated_at: datetime
    duplicate_phone: bool = False


class LegacyReconciliationWrite(CamelModel):
    customer_id: UUID | None = None
    purchase_id: UUID | None = None
    source_reference: Reference
    reason: RequiredNote
    effective_date: date
    outstanding: Amount
    status: Literal["PAID", "PARTIAL", "UNPAID", "OPENING", "REVERSED"]

    @model_validator(mode="after")
    def validate_target(self) -> "LegacyReconciliationWrite":
        if (self.customer_id is None) == (self.purchase_id is None):
            raise ValueError("Select one customer or one historical purchase.")
        if self.status in ("PAID", "REVERSED") and self.outstanding != 0:
            raise ValueError("Enter zero outstanding for a settled or reversed balance.")
        if self.status in ("PARTIAL", "UNPAID") and self.outstanding == 0:
            raise ValueError("Enter the verified unpaid amount.")
        return self


class LegacyReconciliationRead(LegacyReconciliationWrite):
    id: UUID
    revision: int
    recorded_by_id: UUID
    recorded_at: datetime
    supersedes_id: UUID | None


class SaleSettlement(CamelModel):
    status: Literal["HISTORICAL", "PAID", "PARTIAL", "UNPAID"]
    received: Decimal | None = None
    outstanding: Decimal | None = None
    receivable_reduction: Decimal | None = None
    due_date: date | None = None


class PaymentAllocationRead(CamelModel):
    amount: Decimal
    sale_id: UUID | None
    purchase_id: UUID | None
    return_id: UUID | None
    reconciliation_id: UUID | None


class PaymentRead(CamelModel):
    id: UUID
    reference: str
    direction: Literal["IN", "OUT"]
    amount: Decimal
    method: TenderMethod
    purpose: str
    allocations: list[PaymentAllocationRead] = Field(default_factory=list)
    customer_id: UUID | None
    supplier_id: UUID | None
    recorded_at: datetime
    note: str


class CollectionInput(CamelModel):
    customer_id: UUID | None = None
    sale_id: UUID | None = None
    reconciliation_id: UUID | None = None
    tender: TenderInput
    note: Note = ""

    @model_validator(mode="after")
    def check_target(self) -> "CollectionInput":
        if (self.sale_id is None) == (self.reconciliation_id is None):
            raise ValueError("Select one invoice or verified opening balance.")
        return self


class RefundInput(CamelModel):
    return_id: UUID | None = None
    tender: TenderInput
    note: RequiredNote


class CustomerInvoice(CamelModel):
    id: UUID
    reference: str
    effective_date: date
    total: Decimal
    settlement: SaleSettlement
    overdue: bool
    customer_type: str | None


class CustomerReturn(CamelModel):
    id: UUID
    sale_id: UUID
    reference: str
    effective_date: date
    total: Decimal
    receivable_reduction: Decimal | None


class OpeningBalance(CamelModel):
    id: UUID
    reference: str
    effective_date: date
    original_amount: Decimal
    outstanding: Decimal


class CustomerStatement(CamelModel):
    customer: CustomerRead
    outstanding: Decimal
    overdue: Decimal
    sales_total: Decimal
    returns_total: Decimal
    invoices: list[CustomerInvoice]
    returns: list[CustomerReturn]
    payments: list[PaymentRead]
    opening_balances: list[OpeningBalance]

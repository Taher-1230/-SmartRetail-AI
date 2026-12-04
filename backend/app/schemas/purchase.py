import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import Field, field_validator, model_validator

from app.schemas.common import CamelModel, Money
from app.schemas.finance import Note, PaymentRead, PositiveAmount, TenderInput


class PurchaseItemInput(CamelModel):
    product_id: uuid.UUID
    quantity_received: int = Field(gt=0)
    unit_purchase_cost: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    tax_rate: Decimal = Field(default=Decimal("0.00"), ge=0, le=28, max_digits=5, decimal_places=2)


class PurchasePaymentTerms(CamelModel):
    payment_due_date: date | None = None
    payments: list[TenderInput] = Field(default_factory=list, max_length=4)


class PurchaseConfirmRequest(PurchasePaymentTerms):
    purchase_id: uuid.UUID | None = None


class PurchaseCreateRequest(PurchasePaymentTerms):
    supplier_id: uuid.UUID
    supplier_invoice_number: str = Field(default="", max_length=80)
    purchase_date: date
    notes: str = Field(default="", max_length=500)
    confirm_immediately: bool = False
    items: list[PurchaseItemInput] = Field(min_length=1)

    @field_validator("supplier_invoice_number", "notes")
    @classmethod
    def strip_strings(cls, value: str) -> str:
        return value.strip()


class PurchaseItemRead(CamelModel):
    id: uuid.UUID
    product_id: uuid.UUID
    product_name: str
    sku: str
    quantity_received: int
    unit_purchase_cost: Money
    tax_rate: Decimal
    tax_amount: Money
    line_total: Money


class PurchaseSettlement(CamelModel):
    status: Literal["DRAFT", "UNKNOWN", "PAID", "PARTIAL", "UNPAID"]
    paid: Decimal | None = None
    outstanding: Decimal | None = None
    historical_status: str | None = None
    due_date: date | None = None


class PurchaseRead(CamelModel):
    id: uuid.UUID
    purchase_ref: str
    supplier_id: uuid.UUID
    supplier_name: str
    supplier_invoice_number: str
    purchase_date: date
    status: Literal["DRAFT", "CONFIRMED"]
    settlement: PurchaseSettlement
    subtotal: Money
    tax_amount: Money
    total_amount: Money
    notes: str
    created_by_name: str
    confirmed_by_name: str | None = None
    confirmed_at: datetime | None = None
    created_at: datetime
    items: list[PurchaseItemRead]


class SupplierPaymentAllocation(CamelModel):
    purchase_id: uuid.UUID
    amount: PositiveAmount


class SupplierPaymentRequest(CamelModel):
    supplier_id: uuid.UUID | None = None
    tender: TenderInput
    allocations: list[SupplierPaymentAllocation] = Field(min_length=1, max_length=50)
    note: Note = ""

    @model_validator(mode="after")
    def validate_allocations(self) -> "SupplierPaymentRequest":
        if len({line.purchase_id for line in self.allocations}) != len(self.allocations):
            raise ValueError("Allocate to each purchase only once.")
        if sum(line.amount for line in self.allocations) != self.tender.amount:
            raise ValueError("Payment allocations must equal the tender amount.")
        return self


class SupplierStatement(CamelModel):
    supplier_id: uuid.UUID
    supplier_name: str
    outstanding: Decimal
    overdue: Decimal
    unreconciled: int
    purchases: list[PurchaseRead]
    payments: list[PaymentRead]

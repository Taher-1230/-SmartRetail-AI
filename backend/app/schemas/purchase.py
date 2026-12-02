import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import Field, field_validator

from app.schemas.common import CamelModel, Money


class PurchaseItemInput(CamelModel):
    product_id: uuid.UUID
    quantity_received: int = Field(gt=0)
    unit_purchase_cost: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    tax_rate: Decimal = Field(default=Decimal("0.00"), ge=0, le=28, max_digits=5, decimal_places=2)


class PurchaseCreateRequest(CamelModel):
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


class PurchaseRead(CamelModel):
    id: uuid.UUID
    purchase_ref: str
    supplier_id: uuid.UUID
    supplier_name: str
    supplier_invoice_number: str
    purchase_date: date
    status: Literal["DRAFT", "CONFIRMED"]
    subtotal: Money
    tax_amount: Money
    total_amount: Money
    notes: str
    created_by_name: str
    confirmed_by_name: str | None = None
    confirmed_at: datetime | None = None
    created_at: datetime
    items: list[PurchaseItemRead]

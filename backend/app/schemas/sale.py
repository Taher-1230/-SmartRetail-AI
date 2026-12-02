import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import Field, field_validator

from app.schemas.common import CamelModel, Money


class SaleItemInput(CamelModel):
    product_id: uuid.UUID
    quantity: int = Field(gt=0)
    discount_percent: Decimal = Field(default=Decimal("0"), ge=0, le=50)


class SaleCreateRequest(CamelModel):
    customer_name: str = Field(default="Walk-in Customer", max_length=150)
    customer_phone: str | None = Field(default=None, max_length=30)
    payment_method: Literal["Cash", "UPI", "Card"]
    extra_discount_amount: Decimal = Field(default=Decimal("0"), ge=0, max_digits=12, decimal_places=2)
    idempotency_key: str | None = Field(default=None, max_length=128)
    items: list[SaleItemInput] = Field(min_length=1)

    @field_validator("customer_name")
    @classmethod
    def normalize_customer(cls, value: str) -> str:
        cleaned = value.strip()
        return cleaned or "Walk-in Customer"


class SaleItemRead(CamelModel):
    id: uuid.UUID
    product_id: uuid.UUID
    product_name: str
    sku: str
    category: str
    quantity: int
    unit_cost: Money
    unit_price: Money
    discount_amount: Money
    line_total: Money


class SaleRead(CamelModel):
    id: uuid.UUID
    invoice_number: str
    created_at: datetime
    customer_name: str
    customer_phone: str | None
    payment_method: Literal["Cash", "UPI", "Card"]
    items: list[SaleItemRead]
    subtotal: Money
    discount_total: Money
    tax_amount: Money
    total_amount: Money
    gross_profit: Money
    cashier_name: str
    is_demo: bool


class SaleListResponse(CamelModel):
    items: list[SaleRead]
    total: int

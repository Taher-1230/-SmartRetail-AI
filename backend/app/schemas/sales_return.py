import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import Field, field_validator

from app.schemas.common import CamelModel, Money
from app.schemas.finance import RefundTenderLabel, SaleSettlement, SaleTenderLabel, TenderInput, TenderMethod


class ReturnItemInput(CamelModel):
    sale_item_id: uuid.UUID
    quantity: int = Field(gt=0)
    condition: Literal["RESELLABLE", "DAMAGED"] = "RESELLABLE"


class SalesReturnCreateRequest(CamelModel):
    sale_id: uuid.UUID
    refund_method: TenderMethod | None = None
    refund_payments: list[TenderInput] | None = Field(default=None, max_length=4)
    reason: str = Field(min_length=3, max_length=255)
    idempotency_key: str | None = Field(default=None, max_length=128)
    items: list[ReturnItemInput] = Field(min_length=1)

    @field_validator("reason")
    @classmethod
    def clean_reason(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 3:
            raise ValueError("Return reason must be at least 3 characters.")
        return cleaned


class ReturnItemRead(CamelModel):
    id: uuid.UUID
    sale_item_id: uuid.UUID
    product_id: uuid.UUID
    product_name: str
    sku: str
    quantity: int
    condition: Literal["RESELLABLE", "DAMAGED"]
    net_refund_amount: Money
    tax_refund_amount: Money
    line_refund_total: Money


class SalesReturnRead(CamelModel):
    id: uuid.UUID
    return_number: str
    sale_id: uuid.UUID
    invoice_number: str
    processed_by_name: str
    refund_method: RefundTenderLabel
    receivable_reduction: Decimal | None = None
    refunded_amount: Decimal | None = None
    refund_outstanding: Decimal | None = None
    reason: str
    subtotal_refund: Money
    tax_refund: Money
    total_refund: Money
    profit_reversal: Money | None = None
    created_at: datetime
    items: list[ReturnItemRead]


class ReturnableSaleItemRead(CamelModel):
    sale_item_id: uuid.UUID
    product_id: uuid.UUID
    product_name: str
    sku: str
    original_quantity: int
    already_returned_quantity: int
    remaining_returnable_quantity: int
    unit_price: Money
    line_total: Money


class ReturnableSaleLookupRead(CamelModel):
    sale_id: uuid.UUID
    invoice_number: str
    customer_name: str
    payment_method: SaleTenderLabel
    settlement: SaleSettlement | None = None
    total_amount: Money
    created_at: datetime
    items: list[ReturnableSaleItemRead]

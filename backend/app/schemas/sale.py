import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import Field, field_validator

from app.schemas.common import CamelModel, Money
from app.schemas.finance import Amount, PaymentRead, PositiveAmount, RequiredNote, SaleSettlement, SaleTenderLabel, TenderInput, TenderMethod


class SaleItemInput(CamelModel):
    product_id: uuid.UUID
    quantity: int = Field(gt=0)
    discount_percent: Decimal = Field(default=Decimal("0"), ge=0, le=50)
    unit_price_override: PositiveAmount | None = None


class SaleCreateRequest(CamelModel):
    customer_name: str = Field(default="Walk-in Customer", max_length=150)
    customer_phone: str | None = Field(default=None, max_length=30)
    payment_method: TenderMethod | None = None
    customer_id: uuid.UUID | None = None
    payments: list[TenderInput] | None = Field(default=None, max_length=4)
    payment_due_date: date | None = None
    credit_override_reason: RequiredNote | None = None
    pricing_approval_reason: RequiredNote | None = None
    expected_total: Amount | None = None
    discount_mode: Literal["AMOUNT", "PERCENT"] = "AMOUNT"
    extra_discount_amount: Decimal = Field(default=Decimal("0"), ge=0, max_digits=12, decimal_places=2)
    tax_supply_type: Literal["INTRA_STATE", "INTER_STATE"] = "INTRA_STATE"
    cash_received: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    idempotency_key: str | None = Field(default=None, max_length=128)
    is_demo: bool = False
    items: list[SaleItemInput] = Field(min_length=1)

    @field_validator("customer_name")
    @classmethod
    def normalize_customer(cls, value: str) -> str:
        cleaned = value.strip()
        return cleaned or "Walk-in Customer"

    @field_validator("customer_phone")
    @classmethod
    def normalize_phone(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class SaleItemRead(CamelModel):
    id: uuid.UUID
    product_id: uuid.UUID
    product_name: str
    sku: str
    barcode: str | None = None
    category: str
    hsn_code: str | None = None
    quantity: int
    unit_cost: Money | None = None
    unit_price: Money
    price_source_snapshot: str | None = None
    discount_amount: Money
    extra_discount_allocated: Money = Decimal("0.00")
    tax_rate: Decimal | None = None
    tax_mode: str | None = None
    taxable_value: Money | None = None
    tax_amount: Money = Decimal("0.00")
    cgst_amount: Money = Decimal("0.00")
    sgst_amount: Money = Decimal("0.00")
    igst_amount: Money = Decimal("0.00")
    line_total: Money


class SaleRead(CamelModel):
    id: uuid.UUID
    invoice_number: str
    created_at: datetime
    customer_name: str
    customer_phone: str | None
    customer_id: uuid.UUID | None = None
    customer_reference_snapshot: str | None = None
    customer_address_snapshot: str | None = None
    customer_gstin_snapshot: str | None = None
    customer_type_snapshot: str | None = None
    settlement: SaleSettlement | None = None
    initial_payments: list[PaymentRead] = Field(default_factory=list)
    advance_applied: Decimal | None = None
    payment_method: SaleTenderLabel
    bill_type: Literal["TAX_INVOICE", "RETAIL_BILL", "LEGACY_DEMO"]
    discount_mode: Literal["AMOUNT", "PERCENT"]
    extra_discount_input: Money
    items: list[SaleItemRead]
    subtotal: Money
    discount_total: Money
    taxable_amount: Money | None = None
    tax_amount: Money
    cgst_amount: Money
    sgst_amount: Money
    igst_amount: Money
    tax_supply_type: Literal["INTRA_STATE", "INTER_STATE"]
    tax_pricing_mode_snapshot: str
    total_amount: Money
    gross_profit: Money | None = None
    cash_received: Money | None = None
    change_returned: Money | None = None
    store_name_snapshot: str | None = None
    store_owner_snapshot: str | None = None
    store_address_snapshot: str | None = None
    store_city_snapshot: str | None = None
    store_phone_snapshot: str | None = None
    store_email_snapshot: str | None = None
    store_gstin_snapshot: str | None = None
    store_gst_registered_snapshot: bool | None = None
    invoice_footer_snapshot: str | None = None
    return_policy_snapshot: str | None = None
    store_logo_snapshot: str | None = None
    currency_symbol_snapshot: str | None = None
    cashier_name: str
    is_demo: bool


class SaleListResponse(CamelModel):
    items: list[SaleRead]
    total: int

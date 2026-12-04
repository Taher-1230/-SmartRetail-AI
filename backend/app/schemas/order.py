from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import Field

from app.schemas.common import CamelModel
from app.schemas.finance import Note, PaymentRead, RequiredNote, TenderInput, TenderMethod
from app.schemas.sale import SaleItemInput

OrderStatus = Literal["DRAFT", "CONFIRMED", "READY", "COMPLETED", "CANCELLED"]


class OrderCreate(CamelModel):
    customer_id: UUID
    valid_through: date
    delivery_date: date | None = None
    event_date: date | None = None
    notes: Note = ""
    tax_supply_type: Literal["INTRA_STATE", "INTER_STATE"] = "INTRA_STATE"
    discount_mode: Literal["AMOUNT", "PERCENT"] = "AMOUNT"
    extra_discount_amount: Decimal = Field(default=Decimal("0"), ge=0, max_digits=12, decimal_places=2)
    pricing_approval_reason: RequiredNote | None = None
    items: list[SaleItemInput] = Field(min_length=1, max_length=200)


class OrderAction(CamelModel):
    order_id: UUID | None = None


class OrderAdvanceInput(OrderAction):
    tender: TenderInput
    note: Note = ""


class OrderCancel(OrderAction):
    reason: RequiredNote
    refund_method: TenderMethod | None = None


class OrderCompletion(OrderAction):
    payments: list[TenderInput] = Field(default_factory=list, max_length=4)
    payment_due_date: date | None = None
    credit_override_reason: RequiredNote | None = None
    pricing_approval_reason: RequiredNote | None = None


class QuoteCustomer(CamelModel):
    name: str
    phone: str
    reference: str
    address: str
    gstin: str | None
    customer_type: Literal["RETAIL", "WHOLESALE"]


class OrderLineRead(CamelModel):
    product_id: UUID
    product_name: str
    sku: str
    quantity: int
    unit_price: Decimal
    discount: Decimal
    tax_amount: Decimal
    line_total: Decimal
    physical_stock: int
    available_to_sell: int


class OrderEventRead(CamelModel):
    id: UUID
    event: str
    actor_id: UUID
    note: str
    recorded_at: datetime


class OrderRead(CamelModel):
    id: UUID
    quotation_reference: str
    order_reference: str | None
    status: OrderStatus
    customer_id: UUID
    customer: QuoteCustomer
    total_amount: Decimal
    tax_amount: Decimal
    valid_through: date
    delivery_date: date | None
    event_date: date | None
    notes: str
    created_at: datetime
    completed_sale_id: UUID | None
    advance_balance: Decimal
    remaining_amount: Decimal
    items: list[OrderLineRead]
    payments: list[PaymentRead]
    history: list[OrderEventRead]

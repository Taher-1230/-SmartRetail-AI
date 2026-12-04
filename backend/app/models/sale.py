import uuid
from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Index,
    ForeignKey,
    Integer,
    String,
    Text,
    Uuid,
    false,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.utils.money import ExactMoney, ExactRate, ExactWacCost


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Sale(Base):
    __tablename__ = "sales"
    __table_args__ = (
        CheckConstraint("payment_method IN ('Cash', 'UPI', 'Card', 'BankTransfer', 'Split', 'Credit')", name="ck_sales_payment_method"),
        Index("ix_sales_due_customer", "payment_due_date", "customer_id"),
        CheckConstraint("subtotal >= 0", name="ck_sales_subtotal_non_negative"),
        CheckConstraint("discount_total >= 0", name="ck_sales_discount_non_negative"),
        CheckConstraint("tax_amount >= 0", name="ck_sales_tax_non_negative"),
        CheckConstraint("total_amount >= 0", name="ck_sales_total_non_negative"),
        CheckConstraint(
            "bill_type IN ('TAX_INVOICE', 'RETAIL_BILL', 'LEGACY_DEMO')",
            name="ck_sales_bill_type",
        ),
        CheckConstraint("discount_mode IN ('AMOUNT', 'PERCENT')", name="ck_sales_discount_mode"),
        CheckConstraint(
            "tax_supply_type IN ('INTRA_STATE', 'INTER_STATE')",
            name="ck_sales_tax_supply_type",
        ),
        CheckConstraint("cgst_amount >= 0", name="ck_sales_cgst_non_negative"),
        CheckConstraint("sgst_amount >= 0", name="ck_sales_sgst_non_negative"),
        CheckConstraint("igst_amount >= 0", name="ck_sales_igst_non_negative"),
        CheckConstraint(
            "cash_received IS NULL OR cash_received >= 0",
            name="ck_sales_cash_received_non_negative",
        ),
        CheckConstraint(
            "change_returned IS NULL OR change_returned >= 0",
            name="ck_sales_change_returned_non_negative",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    invoice_number: Mapped[str] = mapped_column(String(40), unique=True, index=True, nullable=False)
    idempotency_key: Mapped[str | None] = mapped_column(
        String(128), unique=True, index=True, nullable=True
    )
    cashier_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    customer_name: Mapped[str] = mapped_column(String(150), nullable=False, default="Walk-in Customer")
    customer_phone: Mapped[str | None] = mapped_column(String(30), nullable=True)
    customer_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("customers.id", ondelete="RESTRICT"), index=True)
    customer_reference_snapshot: Mapped[str | None] = mapped_column(String(40))
    customer_address_snapshot: Mapped[str | None] = mapped_column(String(400))
    customer_gstin_snapshot: Mapped[str | None] = mapped_column(String(15))
    customer_type_snapshot: Mapped[str | None] = mapped_column(String(12))
    payment_method: Mapped[str] = mapped_column(String(20), nullable=False)
    finance_recorded: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=false())
    payment_due_date: Mapped[date | None] = mapped_column(Date)
    advance_applied: Mapped[Decimal | None] = mapped_column(ExactMoney())
    credit_override_reason: Mapped[str | None] = mapped_column(String(500))
    pricing_approval_reason: Mapped[str | None] = mapped_column(String(500))
    credit_approved_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    bill_type: Mapped[str] = mapped_column(String(20), nullable=False, default="RETAIL_BILL")
    discount_mode: Mapped[str] = mapped_column(String(16), nullable=False, default="AMOUNT")
    extra_discount_input: Mapped[Decimal] = mapped_column(
        ExactMoney(), nullable=False, default=Decimal("0.00")
    )
    subtotal: Mapped[Decimal] = mapped_column(ExactMoney(), nullable=False)
    discount_total: Mapped[Decimal] = mapped_column(
        ExactMoney(), nullable=False, default=Decimal("0.00")
    )
    taxable_amount: Mapped[Decimal | None] = mapped_column(ExactMoney(), nullable=True)
    tax_amount: Mapped[Decimal] = mapped_column(
        ExactMoney(), nullable=False, default=Decimal("0.00")
    )
    cgst_amount: Mapped[Decimal] = mapped_column(
        ExactMoney(), nullable=False, default=Decimal("0.00")
    )
    sgst_amount: Mapped[Decimal] = mapped_column(
        ExactMoney(), nullable=False, default=Decimal("0.00")
    )
    igst_amount: Mapped[Decimal] = mapped_column(
        ExactMoney(), nullable=False, default=Decimal("0.00")
    )
    tax_supply_type: Mapped[str] = mapped_column(String(16), nullable=False, default="INTRA_STATE")
    tax_pricing_mode_snapshot: Mapped[str] = mapped_column(
        String(16), nullable=False, default="EXCLUSIVE"
    )
    total_amount: Mapped[Decimal] = mapped_column(ExactMoney(), nullable=False)
    gross_profit: Mapped[Decimal] = mapped_column(ExactMoney(), nullable=False)
    cash_received: Mapped[Decimal | None] = mapped_column(ExactMoney(), nullable=True)
    change_returned: Mapped[Decimal | None] = mapped_column(ExactMoney(), nullable=True)

    # Immutable store snapshot (left NULL on pre-Day 3 legacy/demo transactions)
    store_name_snapshot: Mapped[str | None] = mapped_column(String(150), nullable=True)
    store_owner_snapshot: Mapped[str | None] = mapped_column(String(120), nullable=True)
    store_address_snapshot: Mapped[str | None] = mapped_column(String(300), nullable=True)
    store_city_snapshot: Mapped[str | None] = mapped_column(String(150), nullable=True)
    store_phone_snapshot: Mapped[str | None] = mapped_column(String(40), nullable=True)
    store_email_snapshot: Mapped[str | None] = mapped_column(String(255), nullable=True)
    store_gstin_snapshot: Mapped[str | None] = mapped_column(String(20), nullable=True)
    store_gst_registered_snapshot: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    invoice_footer_snapshot: Mapped[str | None] = mapped_column(String(300), nullable=True)
    return_policy_snapshot: Mapped[str | None] = mapped_column(String(500), nullable=True)
    store_logo_snapshot: Mapped[str | None] = mapped_column(Text, nullable=True)
    currency_symbol_snapshot: Mapped[str | None] = mapped_column(String(8), nullable=True)

    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, index=True
    )

    cashier = relationship("User", foreign_keys=[cashier_id], back_populates="sales")
    items = relationship("SaleItem", back_populates="sale", cascade="all, delete-orphan")
    stock_movements = relationship("StockMovement", back_populates="sale")


class SaleItem(Base):
    __tablename__ = "sale_items"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_sale_items_quantity_positive"),
        CheckConstraint("unit_purchase_cost > 0", name="ck_sale_items_cost_positive"),
        CheckConstraint("unit_selling_price > 0", name="ck_sale_items_price_positive"),
        CheckConstraint("discount_amount >= 0", name="ck_sale_items_discount_non_negative"),
        CheckConstraint("line_total >= 0", name="ck_sale_items_line_total_non_negative"),
        CheckConstraint(
            "extra_discount_allocated >= 0", name="ck_sale_items_extra_disc_non_negative"
        ),
        CheckConstraint("tax_amount >= 0", name="ck_sale_items_tax_non_negative"),
        CheckConstraint("cgst_amount >= 0", name="ck_sale_items_cgst_non_negative"),
        CheckConstraint("sgst_amount >= 0", name="ck_sale_items_sgst_non_negative"),
        CheckConstraint("igst_amount >= 0", name="ck_sale_items_igst_non_negative"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    sale_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("sales.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("products.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    product_name_snapshot: Mapped[str] = mapped_column(String(200), nullable=False)
    sku_snapshot: Mapped[str] = mapped_column(String(64), nullable=False)
    barcode_snapshot: Mapped[str | None] = mapped_column(String(64), nullable=True)
    category_name_snapshot: Mapped[str] = mapped_column(String(100), nullable=False)
    hsn_code_snapshot: Mapped[str | None] = mapped_column(String(16), nullable=True)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_purchase_cost: Mapped[Decimal] = mapped_column(ExactMoney(), nullable=False)
    unit_purchase_cost_exact: Mapped[Decimal | None] = mapped_column(ExactWacCost())
    cost_total_snapshot: Mapped[Decimal | None] = mapped_column(ExactMoney())
    price_source_snapshot: Mapped[str | None] = mapped_column(String(16))
    unit_selling_price: Mapped[Decimal] = mapped_column(ExactMoney(), nullable=False)
    discount_amount: Mapped[Decimal] = mapped_column(
        ExactMoney(), nullable=False, default=Decimal("0.00")
    )
    extra_discount_allocated: Mapped[Decimal] = mapped_column(
        ExactMoney(), nullable=False, default=Decimal("0.00")
    )
    tax_rate_snapshot: Mapped[Decimal | None] = mapped_column(ExactRate(), nullable=True)
    tax_mode_snapshot: Mapped[str | None] = mapped_column(String(16), nullable=True)
    taxable_value: Mapped[Decimal | None] = mapped_column(ExactMoney(), nullable=True)
    tax_amount: Mapped[Decimal] = mapped_column(
        ExactMoney(), nullable=False, default=Decimal("0.00")
    )
    cgst_amount: Mapped[Decimal] = mapped_column(
        ExactMoney(), nullable=False, default=Decimal("0.00")
    )
    sgst_amount: Mapped[Decimal] = mapped_column(
        ExactMoney(), nullable=False, default=Decimal("0.00")
    )
    igst_amount: Mapped[Decimal] = mapped_column(
        ExactMoney(), nullable=False, default=Decimal("0.00")
    )
    line_total: Mapped[Decimal] = mapped_column(ExactMoney(), nullable=False)

    sale = relationship("Sale", back_populates="items")
    product = relationship("Product", back_populates="sale_items")

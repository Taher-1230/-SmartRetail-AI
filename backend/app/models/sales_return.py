import uuid
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.utils.money import ExactMoney


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class SalesReturn(Base):
    __tablename__ = "sales_returns"
    __table_args__ = (
        CheckConstraint(
            "refund_method IN ('Cash', 'UPI', 'Card', 'BankTransfer', 'Split', 'Pending', 'Receivable')",
            name="ck_sales_returns_refund_method",
        ),
        CheckConstraint("subtotal_refund >= 0", name="ck_sales_returns_subtotal_non_negative"),
        CheckConstraint("tax_refund >= 0", name="ck_sales_returns_tax_non_negative"),
        CheckConstraint("total_refund >= 0", name="ck_sales_returns_total_non_negative"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    return_number: Mapped[str] = mapped_column(String(40), unique=True, index=True, nullable=False)
    sale_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("sales.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    processed_by_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    idempotency_key: Mapped[str | None] = mapped_column(
        String(128), unique=True, index=True, nullable=True
    )
    refund_method: Mapped[str] = mapped_column(String(20), nullable=False)
    reason: Mapped[str] = mapped_column(String(255), nullable=False)
    subtotal_refund: Mapped[Decimal] = mapped_column(ExactMoney(), nullable=False)
    tax_refund: Mapped[Decimal] = mapped_column(
        ExactMoney(), nullable=False, default=Decimal("0.00")
    )
    total_refund: Mapped[Decimal] = mapped_column(ExactMoney(), nullable=False)
    profit_reversal: Mapped[Decimal] = mapped_column(ExactMoney(), nullable=False)
    receivable_reduction: Mapped[Decimal | None] = mapped_column(ExactMoney())
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, index=True
    )

    sale = relationship("Sale")
    processed_by = relationship("User")
    items = relationship("ReturnItem", back_populates="sales_return", cascade="all, delete-orphan")


class ReturnItem(Base):
    __tablename__ = "return_items"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_return_items_qty_positive"),
        CheckConstraint("condition IN ('RESELLABLE', 'DAMAGED')", name="ck_return_items_condition"),
        CheckConstraint("net_refund_amount >= 0", name="ck_return_items_net_non_negative"),
        CheckConstraint("tax_refund_amount >= 0", name="ck_return_items_tax_non_negative"),
        CheckConstraint("line_refund_total >= 0", name="ck_return_items_total_non_negative"),
        CheckConstraint("cost_reversal_total >= 0", name="ck_return_items_cost_non_negative"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    return_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("sales_returns.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    sale_item_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("sale_items.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("products.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    condition: Mapped[str] = mapped_column(String(16), nullable=False)
    net_refund_amount: Mapped[Decimal] = mapped_column(ExactMoney(), nullable=False)
    tax_refund_amount: Mapped[Decimal] = mapped_column(ExactMoney(), nullable=False)
    line_refund_total: Mapped[Decimal] = mapped_column(ExactMoney(), nullable=False)
    cost_reversal_total: Mapped[Decimal] = mapped_column(ExactMoney(), nullable=False)

    sales_return = relationship("SalesReturn", back_populates="items")
    sale_item = relationship("SaleItem")
    product = relationship("Product")
